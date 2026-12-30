# Observability: tracing, Grafana dashboard, SLO and alerts

Owner: Lama (Person 4, monitoring). Files:

| File | What it does |
|---|---|
| `src/app/observability.py` | Prometheus metrics, drift monitor, ASGI middleware, OpenTelemetry span wrappers |
| `src/app/observed_main.py` | Container entrypoint: team app + `/metrics` + tracing (team files are not modified) |
| `src/app/drift_reference.json` | Training-data mean/std per feature (from `data/heart.csv`) |
| `requirements-observability.txt` | `prometheus-client`, OpenTelemetry SDK + OTLP exporter |
| `tests/test_observability.py` | 8 tests: metrics, drift, spans, guardrail and LLM-failure cases |
| `k8s/monitoring/*` | Prometheus (+ SLO rules and alerts), Grafana (+ dashboard), Jaeger |
| `gitops/monitoring-application.yaml` | Argo CD application for `k8s/monitoring` |

## Architecture

```
user -> POST /agent (heart-api) --span: agent.run
          |-- guardrails.validate_input        (span)
          |-- llm.chat -> Ollama               (span: model, prompt/completion tokens)
          `-- tool.predict_heart_disease -> POST /predict (span: arguments, result)
heart-api /metrics  <-- scraped every 15s by Prometheus (each pod separately)
heart-api traces    --> OTLP/HTTP :4318 --> Jaeger
Prometheus rules    --> SLO recording rules + alerts --> Grafana dashboard
```

The agent has no retrieval step (it is a tool-calling agent, not RAG), so the
traced steps are guardrails, the LLM call and the tool call.

## Metrics

| Golden signal | Metric |
|---|---|
| Traffic | `heart_http_requests_total{route,method,status}` |
| Errors | same counter, `status=~"5.."` |
| Latency | `heart_http_request_duration_seconds` (histogram) |
| Saturation | `heart_http_requests_in_flight`, `process_cpu_seconds_total` |

LLM: `heart_llm_requests_total`, `heart_llm_request_duration_seconds`,
`heart_llm_tokens_total{type=prompt|completion}` (from Ollama `prompt_eval_count` / `eval_count`).
Agent: `heart_tool_calls_total`, `heart_guardrail_blocks_total`.
Drift: `heart_feature_drift_zscore{feature}` = |mean of last 200 `/predict` inputs − training mean| / training std;
`heart_predictions_total{prediction}` for the prediction mix.

## SLO

**99% of `/agent` and `/predict` requests succeed (not 5xx) over 7 days.**
4xx are not counted as failures (invalid input or a guardrail block is the correct answer).
Error budget = 1%.

Alerts (`k8s/monitoring/prometheus-config.yaml`):

| Alert | Condition |
|---|---|
| `HeartSLOErrorBudgetBurn` (critical) | error ratio > 14.4 × 1% over both 5m and 1h, for 2m |
| `HeartSLOErrorBudgetSlowBurn` | > 6 × 1% over 30m and 1h, for 15m |
| `HeartLLMErrors` | any failed Ollama call for 2m |
| `HeartPredictLatencyHigh` | p95 `/predict` > 500 ms for 5m |
| `HeartFeatureDrift` | any feature drift z > 1 (window ≥ 30) for 10m |
| `HeartAPIDown` | a heart-api pod cannot be scraped |

## Deploy and open the UIs

```bash
kubectl apply -f gitops/monitoring-application.yaml
kubectl -n monitoring get pods
kubectl -n monitoring port-forward svc/grafana 3000:3000      # http://localhost:3000
kubectl -n monitoring port-forward svc/prometheus 9090:9090   # http://localhost:9090/alerts
kubectl -n monitoring port-forward svc/jaeger 16686:16686     # http://localhost:16686
```

Traces are exported automatically inside Kubernetes (to
`jaeger.monitoring.svc.cluster.local:4318`). Override with `OTEL_EXPORTER_OTLP_ENDPOINT`.

## Fault injection runbook

1. Generate traffic: `kubectl port-forward svc/heart-api 8080:80` and send `/agent` requests in a loop.
2. Inject the fault: `kubectl scale deployment ollama --replicas=0`.
3. Grafana: errors panel jumps to ~100% for `/agent`, burn rate goes above 14.4,
   "LLM latency p95 and errors" shows errors.
4. Prometheus `/alerts`: `HeartLLMErrors` and `HeartSLOErrorBudgetBurn` go pending → firing.
5. Jaeger: service `heart-api`, the `llm.chat` span is red with `ConnectError` →
   root cause is Ollama, not the model or `/predict` (the tool span is absent / green).
6. Fix: `kubectl scale deployment ollama --replicas=1` (or let Argo CD self-heal), errors return to 0.

Verified locally (Prometheus 2.53 + Jaeger 1.58): with Ollama unreachable,
`heart:sli_error_ratio:rate5m` = 1 and the three alerts above became pending;
Jaeger showed the failed `llm.chat` span inside the `agent.run` trace.
