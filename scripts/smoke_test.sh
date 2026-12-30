#!/usr/bin/env bash
# Smoke test for the Docker image: the model must load AND /predict must work.
# Usage: scripts/smoke_test.sh <image> [port]
set -euo pipefail

IMAGE="${1:?usage: smoke_test.sh <image> [port]}"
PORT="${2:-8000}"
NAME="smoke-$$"
URL="http://localhost:${PORT}"

# Always remove the container; print its logs if the test failed
cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then
    echo "----- container logs -----"
    docker logs "$NAME" 2>&1 || true
    echo "--------------------------"
  fi
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  exit "$status"
}
trap cleanup EXIT

docker run -d --name "$NAME" -p "${PORT}:8000" "$IMAGE" >/dev/null

# 1) Wait for /health to report model_loaded=true (max 60s)
ready=false
for _ in $(seq 1 30); do
  if curl -fs "${URL}/health" | grep -q '"model_loaded":true'; then
    ready=true
    break
  fi
  sleep 2
done
if [ "$ready" != true ]; then
  echo "ERROR: model was not loaded after 60 seconds"
  exit 1
fi
echo "OK: /health reports model_loaded=true"

# 2) Send a valid request to /predict and check the answer
BODY='{"age":67,"sex":1,"cp":4,"trestbps":160,"chol":286,"fbs":0,"restecg":2,"thalach":108,"exang":1,"oldpeak":1.5,"slope":2,"ca":3,"thal":3}'
RESPONSE_FILE="$(mktemp)"
CODE=$(curl -s -o "$RESPONSE_FILE" -w '%{http_code}' -X POST "${URL}/predict" \
  -H 'Content-Type: application/json' -d "$BODY")
echo "/predict -> HTTP ${CODE}: $(cat "$RESPONSE_FILE")"
if [ "$CODE" != "200" ]; then
  echo "ERROR: /predict returned HTTP ${CODE}"
  exit 1
fi
python3 - "$RESPONSE_FILE" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert "prediction" in data and "result" in data, "missing prediction/result"
assert data["prediction"] in (0, 1), f"prediction must be 0 or 1, got {data['prediction']}"
print("OK: /predict returned a valid prediction")
PY
# 3) /metrics must expose the Prometheus metrics used by Grafana and the SLO
METRICS="$(curl -fs "${URL}/metrics")"
for name in heart_http_requests_total heart_http_request_duration_seconds heart_feature_drift_zscore heart_predictions_total; do
  if ! grep -q "^${name}" <<<"$METRICS"; then
    echo "ERROR: /metrics is missing ${name}"
    exit 1
  fi
done
echo "OK: /metrics exposes golden signals, drift and prediction metrics"
