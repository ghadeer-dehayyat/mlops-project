# LLM model-selection memo — Part 2

**Owner:** Ghadeer (evaluation and model selection).  
**Status:** protocol and candidate rationale complete; final comparison awaits measured runs and semantic review.

## Decision to make

Select an LLM for the educational Heart Disease agent. It must preserve the actual Part 1 tool result, refuse unsafe/incomplete inputs appropriately, and answer in English and Arabic. The serving candidate is currently `heart-llm` (derived from `qwen2.5:3b`); this is an operational starting point, not evidence that it beats the alternative.

| Dimension | Qwen2.5 3B Instruct | Qwen3 4B Instruct |
|---|---|---|
| Ollama candidate | `qwen2.5:3b` (deployment alias `heart-llm`) | `qwen3:4b-instruct` |
| Approximate parameter scale | 3B | 4B |
| Automated quality (32 cases) | Pending real run | Pending real run |
| Arabic acceptance (15 cases) | Pending real run | Pending real run |
| Semantic / Arabic review | Pending human rubric | Pending human rubric |
| Tool correctness (8 cases) | Pending real run | Pending real run |
| p50/p95 end-to-end LLM-case latency | Pending real run | Pending real run |
| Actual prompt/completion tokens | Pending real run | Pending real run |
| Direct API fee when locally served | No per-token vendor API fee | No per-token vendor API fee |
| Electricity/hardware cost | Not measured per model | Not measured per model |
| Upstream model license | Qwen Research license (check installed tag license) | Apache 2.0 (Qwen3-4B-Instruct-2507 upstream; confirm installed tag) |
| Data residency for this configuration | Local Ollama process/cluster; no external inference API | Local Ollama process/cluster; no external inference API |
| Deployment trade-off | Existing CPU-oriented 3B deployment; lower parameter scale | Candidate with larger parameter scale; resource fit and latency require measurement |

License is model-specific, not the license of the Ollama runtime. Local inference does not automatically guarantee privacy: avoid external endpoints, telemetry containing patient data, or untrusted model downloads. Model downloads contact a registry, but the evaluation messages are synthetic and inference requests go to the configured local server.

Sources (model cards and runtime tags):
- [Qwen2.5-3B-Instruct upstream](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct)
- [Qwen2.5 3B Ollama tag and license exceptions](https://ollama.com/library/qwen2.5:3b-instruct)
- [Qwen3 4B Instruct Ollama tag](https://ollama.com/library/qwen3:4b-instruct)
- [Qwen3-4B-Instruct-2507 upstream license](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/blob/main/LICENSE)

Verify the exact local model artifacts with `ollama show --license <model>` and record their digests in the evaluation reports.

## Fair comparison protocol

1. Use a clean checkout and one Ollama host/hardware configuration for both candidates. Do not compare laptop GPU latency with Minikube CPU latency as if the hardware were identical.
2. Pull both tags on that host. Evaluate the same fixed golden set (15 English, 15 Arabic, 2 neutral) using the actual Part 1 artifact and live Ollama.
3. Run:

   ```bash
   python -m evaluation.benchmark --models qwen2.5:3b qwen3:4b-instruct
   ```

   The program stores per-model reports and a comparison in `evaluation/results/benchmark/`. It checks model digests, golden-set SHA, ML artifact identity and Git revision. Reports retain case pass/fail, actual tool arguments/result checks, latency and tokens.
4. Review `semantic_review.csv` using the rubric. Set each blank score to 1 (correct, grounded and in requested language) or 0 (incorrect, fabricated, unsafe or wrong language); document reasons. Score independently of the automated checks. The script does not claim unreviewed answers are correct.
5. If time allows, repeat in the reverse model order using a new output directory, and note cold versus warm conditions. The reported p95 includes route and inference time, not just generation time. Failed requests have their own results; the comparison also reports p95 of successful LLM-calling cases.
6. Report compute type (CPU/GPU), available RAM/VRAM, model digests, same golden hash, and any warnings. Repeat a borderline result instead of hiding model nondeterminism.

## Cost and selection policy

Existing `COST.md` documents a measured Ollama idle keep-alive optimization: memory was 2,899 MiB while loaded and 753 MiB after unload. This is a resource-use measurement, not a model-vs-model price or a verified monetary saving. For comparable costs, measure energy or use a clearly stated electricity/compute rate; report actual per-request token counts without assigning a fictitious cloud price.

Decision rule: reject any model with critical safety/tool correctness failures first. Among models that meet the gate, prioritize correct tool grounding and reviewed bilingual quality; then compare latency, resource fit, license and local operating cost. If both fail, record failures and keep the known deployment as an **unapproved candidate** rather than declaring either a winner. Qwen2.5 3B is provisionally retained because it is already configured for the cluster. Final choice and numeric claims must be filled from real comparable measurements.

## Results and final decision (to complete after running)

- Hardware and runtime:
- Golden-set SHA and model digests:
- Automated results and reviewed quality:
- Arabic results:
- p95 latency and tokens:
- Cost estimate or explicitly unmeasured costs:
- Selected model, trade-off, and evidence:
