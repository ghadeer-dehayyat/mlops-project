"""Observability for the heart-disease API and LLM agent.

Adds, without editing the API or agent modules:
  * Prometheus metrics: golden signals (traffic, errors, latency, saturation),
    LLM tokens, tool calls, guardrail blocks and input drift -> GET /metrics
  * OpenTelemetry tracing: one trace per /agent request with child spans for
    guardrails, the LLM call (Ollama) and the /predict tool call.

Everything is wired in from src/app/observed_main.py (the container entrypoint).
"""

from __future__ import annotations

import functools
import json
import logging
import os
import time
from collections import deque
from pathlib import Path

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Prometheus metrics
# --------------------------------------------------------------------------
HTTP_REQUESTS = Counter(
    "heart_http_requests_total",
    "HTTP requests by route, method and status code",
    ["route", "method", "status"],
)
HTTP_LATENCY = Histogram(
    "heart_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["route", "method"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 30, 60, 120),
)
HTTP_IN_FLIGHT = Gauge(
    "heart_http_requests_in_flight",
    "Requests currently being processed (saturation)",
)

LLM_REQUESTS = Counter(
    "heart_llm_requests_total", "Calls to the LLM", ["model", "outcome"]
)
LLM_LATENCY = Histogram(
    "heart_llm_request_duration_seconds",
    "LLM call latency in seconds",
    ["model"],
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60, 120),
)
LLM_TOKENS = Counter(
    "heart_llm_tokens_total",
    "LLM tokens processed (type=prompt|completion)",
    ["model", "type"],
)

TOOL_CALLS = Counter(
    "heart_tool_calls_total", "Agent tool calls", ["tool", "outcome"]
)
TOOL_LATENCY = Histogram(
    "heart_tool_call_duration_seconds",
    "Agent tool call latency in seconds",
    ["tool"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)
GUARDRAIL_BLOCKS = Counter(
    "heart_guardrail_blocks_total", "Agent inputs rejected by guardrails"
)

PREDICTIONS = Counter(
    "heart_predictions_total", "Predictions returned by /predict", ["prediction"]
)
FEATURE_DRIFT = Gauge(
    "heart_feature_drift_zscore",
    "|rolling mean of live inputs - training mean| / training std",
    ["feature"],
)
DRIFT_WINDOW_SIZE = Gauge(
    "heart_drift_window_size", "Number of /predict inputs in the drift window"
)

ROUTES = {"/predict", "/agent", "/health", "/metrics"}


def metrics_response():
    """Return (body, content_type) for the /metrics endpoint."""
    return generate_latest(), CONTENT_TYPE_LATEST


# --------------------------------------------------------------------------
# Data drift: compare a rolling window of live inputs with the training data
# --------------------------------------------------------------------------
class DriftMonitor:
    def __init__(self, reference_path: Path, window: int = 200):
        data = json.loads(Path(reference_path).read_text(encoding="utf-8"))
        self.reference = data["features"]
        self.window = deque(maxlen=window)

    def observe(self, features: dict) -> None:
        if not all(name in features for name in self.reference):
            return
        try:
            row = {name: float(features[name]) for name in self.reference}
        except (TypeError, ValueError):
            return
        self.window.append(row)
        DRIFT_WINDOW_SIZE.set(len(self.window))
        for name, stats in self.reference.items():
            live_mean = sum(r[name] for r in self.window) / len(self.window)
            std = stats["std"] or 1.0
            FEATURE_DRIFT.labels(feature=name).set(abs(live_mean - stats["mean"]) / std)


DRIFT = DriftMonitor(
    Path(__file__).with_name("drift_reference.json"),
    window=int(os.getenv("DRIFT_WINDOW", "200")),
)


# --------------------------------------------------------------------------
# ASGI middleware: golden signals for every request + drift for /predict
# --------------------------------------------------------------------------
class MetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        route = path if path in ROUTES else "other"
        method = scope.get("method", "GET")
        status = {"code": 500}
        body = bytearray()
        capture = route == "/predict" and method == "POST"

        async def receive_wrapper():
            message = await receive()
            if capture and message["type"] == "http.request":
                body.extend(message.get("body", b""))
            return message

        response_body = bytearray()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            elif capture and message["type"] == "http.response.body":
                response_body.extend(message.get("body", b""))
            await send(message)

        if route in ("/metrics", "/health", "other"):
            span_cm = _NullSpan()
        else:
            span_cm = get_tracer().start_as_current_span(f"heart-api {method} {route}")

        HTTP_IN_FLIGHT.inc()
        start = time.perf_counter()
        with span_cm as span:
            try:
                await self.app(scope, receive_wrapper, send_wrapper)
            finally:
                HTTP_IN_FLIGHT.dec()
                HTTP_LATENCY.labels(route, method).observe(time.perf_counter() - start)
                HTTP_REQUESTS.labels(route, method, str(status["code"])).inc()
                if span is not None:
                    span.set_attribute("http.route", route)
                    span.set_attribute("http.status_code", status["code"])
                    if status["code"] >= 500:
                        from opentelemetry.trace import Status, StatusCode

                        span.set_status(Status(StatusCode.ERROR))
                if capture and status["code"] == 200:
                    _observe_prediction(bytes(body), bytes(response_body))


class _NullSpan:
    def __enter__(self):
        return None

    def __exit__(self, *exc):
        return False


def _observe_prediction(request_body: bytes, response_body: bytes) -> None:
    try:
        DRIFT.observe(json.loads(request_body or b"{}"))
        prediction = json.loads(response_body or b"{}").get("prediction")
    except (json.JSONDecodeError, AttributeError):
        return
    if prediction is not None:
        PREDICTIONS.labels(prediction=str(prediction)).inc()


# --------------------------------------------------------------------------
# Tracing (OpenTelemetry -> OTLP/HTTP -> Jaeger)
# --------------------------------------------------------------------------
_tracer = None


def setup_tracing(service_name: str = "heart-api"):
    """Configure OpenTelemetry. Export only when an endpoint is known.

    Inside Kubernetes the default endpoint is the Jaeger service in the
    "monitoring" namespace; locally/CI traces are created but not exported.
    """
    global _tracer
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", service_name)})
    )

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint and os.getenv("KUBERNETES_SERVICE_HOST"):
        endpoint = "http://jaeger.monitoring.svc.cluster.local:4318"

    if endpoint and os.getenv("OTEL_SDK_DISABLED", "false").lower() != "true":
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
        )
        logger.info("Tracing exported to %s", endpoint)

    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer("heart-api")
    return _tracer


def get_tracer():
    if _tracer is None:
        return setup_tracing()
    return _tracer


def _record_error(span, exc):
    from opentelemetry.trace import Status, StatusCode

    span.record_exception(exc)
    span.set_status(Status(StatusCode.ERROR, str(exc)))


# ---- wrappers for the agent's functions (applied in observed_main.py) ----
def trace_agent(func):
    @functools.wraps(func)
    async def wrapper(user_message, *args, **kwargs):
        with get_tracer().start_as_current_span("agent.run") as span:
            span.set_attribute("agent.input_chars", len(user_message or ""))
            try:
                answer = await func(user_message, *args, **kwargs)
            except Exception as exc:
                _record_error(span, exc)
                raise
            span.set_attribute("agent.output_chars", len(answer or ""))
            return answer

    return wrapper


def trace_guardrails(func):
    @functools.wraps(func)
    def wrapper(message, *args, **kwargs):
        with get_tracer().start_as_current_span("guardrails.validate_input") as span:
            try:
                result = func(message, *args, **kwargs)
            except Exception as exc:
                GUARDRAIL_BLOCKS.inc()
                span.set_attribute("guardrails.blocked", True)
                span.set_attribute("guardrails.reason", str(exc))
                raise
            span.set_attribute("guardrails.blocked", False)
            span.set_attribute("guardrails.pii_redacted", result != message)
            return result

    return wrapper


def trace_llm(func, model_name: str):
    @functools.wraps(func)
    async def wrapper(messages, *args, **kwargs):
        tools = kwargs.get("tools") or (args[0] if args else None)
        with get_tracer().start_as_current_span("llm.chat") as span:
            span.set_attribute("llm.system", "ollama")
            span.set_attribute("llm.model", model_name)
            span.set_attribute("llm.messages", len(messages or []))
            span.set_attribute("llm.tools_offered", bool(tools))
            start = time.perf_counter()
            try:
                result = await func(messages, *args, **kwargs)
            except Exception as exc:
                LLM_REQUESTS.labels(model_name, "error").inc()
                _record_error(span, exc)
                raise
            finally:
                LLM_LATENCY.labels(model_name).observe(time.perf_counter() - start)

            LLM_REQUESTS.labels(model_name, "success").inc()
            prompt_tokens = int(result.get("prompt_eval_count") or 0)
            completion_tokens = int(result.get("eval_count") or 0)
            LLM_TOKENS.labels(model_name, "prompt").inc(prompt_tokens)
            LLM_TOKENS.labels(model_name, "completion").inc(completion_tokens)
            span.set_attribute("llm.usage.prompt_tokens", prompt_tokens)
            span.set_attribute("llm.usage.completion_tokens", completion_tokens)
            tool_calls = (result.get("message") or {}).get("tool_calls") or []
            span.set_attribute("llm.tool_calls_requested", len(tool_calls))
            return result

    return wrapper


def trace_tool(func, tool_name: str):
    @functools.wraps(func)
    async def wrapper(arguments, *args, **kwargs):
        with get_tracer().start_as_current_span(f"tool.{tool_name}") as span:
            span.set_attribute("tool.name", tool_name)
            span.set_attribute("tool.arguments", json.dumps(arguments, default=str))
            start = time.perf_counter()
            try:
                result = await func(arguments, *args, **kwargs)
            except Exception as exc:
                TOOL_CALLS.labels(tool_name, "error").inc()
                _record_error(span, exc)
                raise
            finally:
                TOOL_LATENCY.labels(tool_name).observe(time.perf_counter() - start)
            TOOL_CALLS.labels(tool_name, "success").inc()
            span.set_attribute("tool.result", json.dumps(result, default=str))
            return result

    return wrapper
