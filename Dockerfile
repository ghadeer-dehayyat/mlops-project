# syntax=docker/dockerfile:1

# ---------- Stage 1: builder (install dependencies) ----------
FROM python:3.12-slim AS builder
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# Copy requirements first so this layer is cached when only code changes
COPY requirements.txt requirements-observability.txt ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir --no-compile -r requirements.txt -r requirements-observability.txt \
 && pip uninstall -y pip \
 && find /opt/venv -type d -name __pycache__ -prune -exec rm -rf {} +

# ---------- Stage 2: runtime (small final image) ----------
FROM python:3.12-slim AS runtime
LABEL org.opencontainers.image.title="heart-disease-api" \
      org.opencontainers.image.source="https://github.com/ghadeer-dehayyat/mlops-project"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"
# Apply Debian security updates (fixes OS CVEs found by Trivy)
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
# Non-root user with a FIXED UID/GID (999) so Kubernetes securityContext can match it
RUN groupadd --system --gid 999 app \
 && useradd --system --uid 999 --gid 999 --no-create-home app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=999:999 src/ ./src/
COPY --chown=999:999 models/ ./models/
# Numeric user so Kubernetes "runAsNonRoot: true" can verify it
USER 999:999
EXPOSE 8000
# Healthy only when /health reports the model is loaded
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import json,urllib.request,sys; r=json.load(urllib.request.urlopen('http://localhost:8000/health')); sys.exit(0 if r.get('model_loaded') else 1)"
# observed_main = the team's app + /metrics (Prometheus) + OpenTelemetry tracing
CMD ["uvicorn", "src.app.observed_main:app", "--host", "0.0.0.0", "--port", "8000"]