"""Container entrypoint: the team's FastAPI app + observability.

    uvicorn src.app.observed_main:app

The API (main.py), agent (agent.py) and guardrails (guardrails.py) are not
modified. This module wraps them at import time:
  * adds GET /metrics for Prometheus
  * adds the metrics/tracing ASGI middleware
  * wraps the agent's LLM call, tool call and guardrail check in trace spans
"""

import logging

from fastapi import Response

import src.app.agent as agent
import src.app.main as main
from src.app import observability as obs

logger = logging.getLogger(__name__)

obs.setup_tracing()

# Wrap the agent's building blocks. run_agent() looks these names up in the
# agent module at call time, so replacing them here is enough.
_model = getattr(agent, "OLLAMA_MODEL", "unknown")
if hasattr(agent, "call_ollama"):
    agent.call_ollama = obs.trace_llm(agent.call_ollama, _model)
if hasattr(agent, "call_prediction_tool"):
    agent.call_prediction_tool = obs.trace_tool(
        agent.call_prediction_tool, "predict_heart_disease"
    )
if hasattr(agent, "validate_agent_input"):
    agent.validate_agent_input = obs.trace_guardrails(agent.validate_agent_input)

# main.py imported run_agent by name, so wrap the name it uses.
if hasattr(main, "run_agent"):
    main.run_agent = obs.trace_agent(main.run_agent)

app = main.app


@app.get("/metrics", include_in_schema=False)
def metrics():
    body, content_type = obs.metrics_response()
    return Response(content=body, media_type=content_type)


app.add_middleware(obs.MetricsMiddleware)
logger.info("Observability enabled: /metrics and OpenTelemetry tracing")
