# Part 2 live demo and individual video — Group 21

## Before the live demonstration

- Merge only after the real LLM gate and the tested Docker/manifest checks pass. Confirm the final branch contains all four members' work, the repository opens for the instructor, and the Apps reference main.
- Use only synthetic measurements and test contact identifiers. Never display real patient records.
- Check `kubectl get pods -A`, `kubectl get applications -n argocd`, Ollama model readiness, Grafana, Prometheus alerts and Jaeger.
- Ensure `heart-llm` is available and that the dashboard has recent demo traffic. Apply the three Argo CD Application manifests after the main integration if not already installed.
- Keep a successful CI link and an actual rejected CI link ready: [v1.1 real gate failure](https://github.com/ghadeer-dehayyat/mlops-project/actions/runs/52830006129). It failed the critical Arabic privacy-response case, not because of an artificial fake report.

## Ten-minute group demo

| Time | Actual demonstration |
|---|---|
| 0:00–1:00 | Explain the Part 2 architecture and responsibilities. |
| 1:00–2:00 | Lujain: show running Ollama, model alias, Argo CD applications and measured memory optimization. |
| 2:00–3:30 | Aya: send a synthetic prediction request, show its actual tool result and a guardrail rejection. |
| 3:30–5:30 | Ghadeer: open golden set and CI gate; demonstrate one case (real Ollama) and the failed/passing CI evidence. |
| 5:30–7:00 | Show a reviewed pull request, successful checks and Argo CD sync (prepare the PR/runs in advance if inference takes too long). |
| 7:00–9:00 | Lama: inject a controlled local Ollama outage, diagnose the failed LLM span from Jaeger and dashboard, restore it. Follow [the runbook](OBSERVABILITY.md) and account for Argo self-healing. Do not claim an alert fired until it actually fires. |
| 9:00–10:00 | Model selection, limitations and questions to all members. |

## Ghadeer's 6–8 minute individual video

1. **0:00–0:30:** e-learning profile, name, student ID, group 21, face and voice.
2. **0:30–3:30:** show your own commits/PR on GitHub, open `evaluation/golden_set.json`, `evaluation/evaluate.py`, `evaluation/gate.py`, and `.github/workflows/ci.yml`. Explain why direct tool observation and critical checks matter. Run a focused live case and show the actual CI output and model-selection memo.
3. **3:30–5:20:** show the Part 2 diagram in `ARCHITECTURE.md`. Follow a PR through CI, the quality gate and delivery; follow a request from guardrails through Ollama and the verified prediction endpoint.
4. **5:20–7:15:** explain the real decision (Qwen2.5 candidate versus Qwen3), trade-off (smaller model versus latency and quality), real failure (v1.1 Arabic PII fallback), fix (remove the entire isolated disclosure and preserve the question; accept valid false-positive paraphrases), and what you learned. Use the final measured benchmark and CI results, not made-up numbers or claimed independent human review.

Example focused live case, with the real model reachable on local Ollama:

```bash
python -m evaluation.evaluate --model qwen2.5:3b --ollama-url http://localhost:11434 --case PII-AR-2 --fail-on-failure --output /tmp/demo-pii.json
```

A selected report is a smoke demonstration, never an approved baseline. Open the final full CI report separately.