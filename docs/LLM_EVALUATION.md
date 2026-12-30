# Part 2 — evaluation and regression gate

**Owner:** Ghadeer (Member 3).

## System and evaluation flow

```mermaid
flowchart LR
  U[User] --> A[FastAPI agent]
  A --> G[Guardrails]
  G --> L[Ollama LLM]
  L --> T[Validated tool call]
  T --> P[Part 1 /predict]
  P --> L
  L --> U
  A --> M[Prometheus / Grafana]
  A --> J[OpenTelemetry / Jaeger]
  D[32-case bilingual golden set] --> E[Evaluation harness]
  E --> A
  E --> R[Per-case measured report]
  R --> Q[Quality gate]
  Q -->|pass| CI[Docker build and image publication]
  CI --> CD[Argo CD / Kubernetes]
```

The evaluator sends requests through the existing FastAPI app and routes its original HTTP prediction calls to the actual in-process `/predict` endpoint. Ollama calls go to the real configured server. This permits measuring tool arguments, counts and PII redaction before the request leaves the app, without mocking the existing ML model. It does **not** independently establish cluster networking or deployment health.

## Reproduce the baseline

Activate the project's Python 3.12 environment, install `requirements.txt`, then verify the real Ollama server and model:

```bash
curl http://127.0.0.1:11434/api/tags
python -m unittest discover -s tests -p 'test_*evaluation*.py' -v
python -m unittest discover -s tests -p 'test_llm_gate.py' -v
python -m evaluation.evaluate --model heart-llm --output evaluation/results/baseline.json
python -m evaluation.gate --report evaluation/results/baseline.json
```

If Ollama is deployed in Kubernetes, run `kubectl -n default port-forward svc/ollama 11434:11434` in a separate terminal; otherwise use an existing local Ollama server. Never use a fake model or selected smoke-run report as a baseline.

## Release policy

- Full real 32-case evaluation; verify golden hash, model digest, case IDs, metadata and required checks.
- No critical case failure (prediction, invalid/missing inputs, injection, PII, input limits).
- At least 90% overall automated acceptance and 80% Arabic acceptance. These are initial explicit acceptance thresholds, not measured results.
- When an independently reviewed `evaluation/results/approved-baseline.json` exists on the prior revision, require the same golden set and model identities, and reject any previously passing case that now fails. No category or language may have fewer passes.
- A failure exits nonzero. An incomplete/inconsistent report produces an infrastructure error. No result is fabricated. The initial bootstrap applies absolute floors until a passing, reviewed real report is deliberately approved and committed.
- Semantic quality and medical-grounding rubric still require review; automatic string/script checks do not establish human-level language quality.

The **FastAPI Tests** workflow runs `LLM Golden Set Gate` after the unit-test job. It starts a real CPU Ollama, pulls the deployment model, evaluates all cases and uploads the report even if the gate fails. The existing Docker delivery workflow is triggered on successful main-branch FastAPI Tests; a failed gate therefore stops automatic publication/deployment. To also prevent merging a failing PR, configure branch protection to require the **LLM Golden Set Gate** job result. No branch rule is changed by this implementation.

To approve a baseline only after a successful complete run and semantic review:

```bash
python -m evaluation.gate --report evaluation/results/baseline.json
cp evaluation/results/baseline.json evaluation/results/approved-baseline.json
git add evaluation/results/approved-baseline.json
git commit -m "Record reviewed full LLM baseline"
```

Never weaken thresholds or replace the baseline just to hide a regression. A changed golden set or model digest needs a deliberate validation and re-baseline decision.

## Compare models

```bash
ollama pull qwen2.5:3b
ollama pull qwen3:4b-instruct
python -m evaluation.benchmark --models qwen2.5:3b qwen3:4b-instruct
```

If the models are inside an Ollama container, use its CLI to pull them (for example `kubectl exec deployment/ollama -- ollama pull qwen2.5:3b`) and use port forwarding. Ensure the storage/memory budget supports both before pulling; the benchmark can instead use the user's local GPU Ollama host. Keep both runs on one host and one clean Git revision.

Generated files:
- `model_1.json`, `model_2.json` — real per-case reports.
- `comparison.json` — comparable automatic quality, Arabic/prediction counts, p50/p95 latency, tokens.
- `semantic_review.csv` — fill the rubric scores manually; no generated score is claimed.
- [LLM model-selection memo](LLM_MODEL_SELECTION.md) — protocol, candidate trade-offs and final decision to document from real results.

## Verification status

The scoring and gate are unit-tested with deliberate regressions and invalid reports. The full Ollama benchmark and baseline must be run against the actual revised agent before a final quality claim. This work does not modify the teammates' agent or monitoring code.
