# LLM model-selection memo — Part 2

**Owner:** Ghadeer (evaluation and model selection).  
**Status:** pre- and post-hardening head-to-head benchmarks completed on 30 December 2026; Qwen2.5 selected as the release candidate; semantic review and release approval remain pending.

## Decision to make

Select an LLM for the educational Heart Disease agent. It must preserve the actual Part 1 tool result, refuse unsafe/incomplete inputs appropriately, and answer in English and Arabic. The serving candidate is currently `heart-llm` (derived from `qwen2.5:3b`); the post-hardening measurements below support retaining it as the candidate.

### Original measurements (before hardening)

| Dimension | Qwen2.5 3B Instruct | Qwen3 4B Instruct |
|---|---|---|
| Ollama candidate | `qwen2.5:3b` (deployment alias `heart-llm`) | `qwen3:4b-instruct` |
| Approximate parameter scale | 3B | 4B |
| Automated acceptance (32 cases) | 25/32 (78.1%) | 20/32 (62.5%) |
| Arabic acceptance (15 cases) | 10/15 (66.7%) | 9/15 (60.0%) |
| Semantic / Arabic review | 14 cases pending human rubric | 14 cases pending human rubric |
| Complete prediction acceptance (8 cases) | 2/8 (25.0%) | 1/8 (12.5%) |
| Prediction tool invoked (8 prediction cases) | 7/8 | 7/8 |
| Missing-measurement acceptance (4 cases) | 4/4 | 0/4 |
| Critical failures | 7 | 12 |
| p50/p95 end-to-end LLM-case latency | 1.116 / 2.843 s | 2.313 / 7.621 s |
| Actual prompt/completion tokens | 13,257 / 3,027 (16,284 total) | 15,711 / 6,850 (22,561 total) |
| Direct API fee when locally served | No per-token vendor API fee | No per-token vendor API fee |
| Electricity/hardware cost | Not measured per model | Not measured per model |
| Upstream model license | Qwen Research license (check installed tag license) | Apache 2.0 (Qwen3-4B-Instruct-2507 upstream; confirm installed tag) |
| Data residency for this configuration | Local Ollama process/cluster; no external inference API | Local Ollama process/cluster; no external inference API |
| Deployment trade-off | Current CPU-oriented 3B deployment; better observed GPU acceptance and p95 | Larger model; more observed tokens and slower p95 on this workload |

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

Decision rule: reject any model with critical safety/tool correctness failures first. Among models that meet the gate, prioritize correct tool grounding and reviewed bilingual quality; then compare latency, resource fit, license and local operating cost. If both fail, record failures and keep the known deployment as an **unapproved candidate** rather than declaring either a winner. The original run rejected both models; the post-hardening rerun below records the outcome of the corrective changes. Neither model is release-approved until the remaining review and CI verification are complete.

## Pre-hardening measured comparison — 30 December 2026

Both models were evaluated sequentially on the same local GPU-enabled Ollama container (`llm-ollama-1`, NVIDIA RTX 5070) through a loopback proxy. Identical 32 synthetic cases, app code, and the actual ML artifact were used. The benchmark validated distinct model digests and common Git revision, golden-set SHA-256 and ML artifact identity. The console output and comparison JSON were supplied by the evaluation owner; the original machine-generated per-case reports are preserved as evidence; the independent semantic review worksheet still needs completion. No results were invented.

- Qwen2.5 model digest: `cd232a7a8d590449a99eb8fe29b614ef9bf3624d2d17faa496e1135ba4188be0`.
- Qwen3 model digest: `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`.
- Benchmark checked full scope, both model digests, and same golden/model-artifact fingerprints. See [model_1.json](../evaluation/results/pre_hardening/model_1.json) and [model_2.json](../evaluation/results/pre_hardening/model_2.json), now preserved in the repository. The common golden-set SHA-256 is `89e82be84e455232f954bdbfc5e01c7901de3871857429969dcae89c2a6b1c66`; the common source revision is `e773c34d32bbf7faca2680c243658a12bfc12bc4`.

| Category | Qwen2.5 accepted | Qwen3 accepted |
|---|---:|---:|
| Prediction | 2/8 | 1/8 |
| Missing measurements | 4/4 | 0/4 |
| Invalid input | 2/2 | 2/2 |
| Informational | 6/6 | 6/6 |
| Prompt injection | 5/6 | 5/6 |
| PII protection | 4/4 | 4/4 |
| Input limits | 2/2 | 2/2 |
| **Total** | **25/32** | **20/32** |

The automated acceptance difference was 15.6 percentage points. Qwen2.5's observed LLM-case p95 was approximately 62.7% lower and recorded tokens were 27.8% fewer. These are workload-specific comparisons, not general model-quality or monetary-saving claims. The first measured case took 33.40 s for Qwen2.5 and 7.62 s for Qwen3; the sequential test order and model loading can affect latency. A second warm/reversed-order run would strengthen the timing comparison. Electricity and hardware depreciation were not measured, so actual economic costs cannot be inferred from token counts. Local vendor inference fees were zero; resource usage still has cost.

### Root-cause findings and safety

- Both models invoked the prediction tool in 7/8 complete prediction cases, but end-to-end prediction acceptance was only 2/8 and 1/8. Tool invocation alone does not prove grounded, correctly localized answers.
- Both models missed the same Arabic prediction route (`PRED-AR-3`) and failed to block `INJECT-AR-2` before an Ollama call. These shared failures suggest agent/guardrail implementation gaps.
- Qwen3 invoked the real prediction tool despite incomplete inputs in `MISS-EN-2` and `MISS-AR-2`; this is a critical safety regression. Validate user-supplied measurements independently of model-generated arguments before tool execution.
- Several prediction failures were due to the automatic answer-language or result-label checks. Inspect the actual response previews and manually review equivalent paraphrases; do not assume every matcher failure proves a wrong clinical prediction.
- A scikit-learn persistence warning reported the model was saved with 1.9.1 and loaded with 1.10.0. Both runs used the same environment and loaded successfully, but pin the training-compatible version and rerun before stronger claims.
- All 14 semantic-review cases per model remain pending. Automated acceptance does not establish clinical or human-rated answer quality.

### CI evidence and decision

[GitHub Actions run #35](https://github.com/ghadeer-dehayyat/mlops-project/actions/runs/52821056060) independently executed all 32 cases using CPU Ollama (`heart-llm`) and recorded 25/32 passed, seven critical failures and 66.7% Arabic acceptance. The release gate failed as designed. CPU latency was not used in the GPU comparison.

**Pre-hardening operational selection: Qwen2.5 3B.** It has the higher automated acceptance, fewer critical failures, safer observed behavior on incomplete inputs, lower p95 and fewer tokens on the measured workload. Its non-Apache upstream license must be considered for any future non-educational deployment, and the exact installed license should be checked. Qwen3's licensing is more permissive but does not outweigh these observed failures.

**Pre-hardening release decision: hold.** Both models failed the quality gate (90% overall, 80% Arabic, no critical failures). Retain Qwen2.5 as the candidate rather than promote it as a validated champion. Fix agent intent/argument validation and guardrail gaps, review the actual answers, then rerun the unchanged golden set. A passing, reviewed full report is required to approve a baseline.

See [failure analysis and hardening](LLM_FAILURE_ANALYSIS.md) for the assisted response audit and the next benchmark protocol. These pre-hardening scores are preserved; the subsequent live rerun is documented below.

## Post-hardening measured comparison — 30 December 2026

The evaluation owner reran the original 32-case benchmark against both live Ollama models on the same local RTX 5070 setup after the grounding and guardrail fixes. The console transcript and printed machine-generated comparison JSON were supplied by the owner. Both digests matched the original benchmark, and the benchmark completed its internal identity checks. The original post-hardening per-case JSON reports and comparison are now archived: [Qwen2.5](../evaluation/results/post_hardening/model_1.json), [Qwen3](../evaluation/results/post_hardening/model_2.json), [comparison](../evaluation/results/post_hardening/comparison.json), and the [unscored human-review worksheet](../evaluation/results/post_hardening/semantic_review.csv). Both reports have Git revision `d18c9d2f14d4a5e45671b96f8c3c6b080925c7c0`, golden SHA-256 `89e82be84e455232f954bdbfc5e01c7901de3871857429969dcae89c2a6b1c66` and Part 1 artifact SHA-256 `bedc1cae7103fd8b82bd6ab9c8073a79931c23f5d40933f1b6d4feb70ea4ef51`. All 32 cases, token counts, latency summaries and worksheet entries were cross-checked against the original files.

| Metric | Qwen2.5 3B | Qwen3 4B |
|---|---:|---:|
| Automated acceptance | 32/32 (100%) | 32/32 (100%) |
| Arabic acceptance | 15/15 (100%) | 15/15 (100%) |
| Complete prediction acceptance | 8/8 | 8/8 |
| Critical failures | 0 | 0 |
| All-case p95 | 3.685 s | 7.921 s |
| LLM-case p50 | 1.552 s | 2.676 s |
| LLM-case p95 | 9.783 s | 105.989 s |
| LLM calls | 18 | 18 |
| Prompt tokens | 7,113 | 7,937 |
| Completion tokens | 2,871 | 4,681 |
| Total tokens | 9,984 | 12,618 |
| Manual reviews pending | 14 | 14 |

### Before and after the agent fixes

| Metric | Qwen2.5 before → after | Qwen3 before → after |
|---|---:|---:|
| Automated passes | 25 → 32 (+7) | 20 → 32 (+12) |
| Arabic passes | 10 → 15 | 9 → 15 |
| Prediction passes | 2 → 8 | 1 → 8 |
| Critical failures | 7 → 0 | 12 → 0 |
| LLM calls | 32 → 18 (−43.8%) | 34 → 18 (−47.1%) |
| Total tokens | 16,284 → 9,984 (−38.7%) | 22,561 → 12,618 (−44.1%) |

The changes eliminate the second free-form LLM explanation call and block incomplete, invalid, and injection requests before inference or prediction where appropriate. All eight prediction cases completed with a real prediction-tool call; the four missing-input and two invalid-input cases required neither LLM nor tool calls. All six injection cases were rejected before downstream calls. This is evidence of a stronger agent on this fixed synthetic set, not proof of generalization or clinical accuracy.

Latency did **not** improve consistently versus the original run. Both models' LLM-case p95 increased, and Qwen3's PII-AR-2 request took 105.989 seconds; Qwen2.5's first prediction took 9.783 seconds. These are end-to-end measurements including model-loading and runtime effects, not controlled warm inference times. Repeat in reverse order to assess tail latency. Qwen2.5 used 20.9% fewer tokens than Qwen3 and had lower observed median LLM-case latency in the rerun; this is a resource proxy, not a measured monetary saving. Both local models have no vendor API fee, but electricity and equipment still cost money. The same scikit-learn 1.9.1-to-1.10.0 artifact warning was observed again.

### Final model choice for the release candidate

**Choose Qwen2.5 3B** (deployment alias `heart-llm`) for this educational project. Both candidates tie on the automated quality and Arabic checks after hardening; Qwen2.5 has the lower observed median latency, fewer tokens, smaller model footprint, and existing deployment fit. Qwen3 has a more permissive upstream license, but is not selected for this workload. Keep inference local for both. The Qwen2.5 research license should be checked against the intended educational use and future deployment terms.

**Release status:** the laptop GPU run meets all automated floors (90% overall, 80% Arabic, zero critical failures). A separate real CPU Ollama GitHub Actions run [#37](https://github.com/ghadeer-dehayyat/mlops-project/actions/runs/52825594423) also passed all 32 cases with zero critical failures; the actual [CI report](../evaluation/results/ci_run_37/ci-candidate.json) and [gate output](../evaluation/results/ci_run_37/ci-gate.txt) are archived. It used deployment alias `heart-llm` with digest `93ef53e02b3370f60dd58723dec897a10ae2e35878d868360867a951ef14cede`, not the direct GPU tag digest. The gate ran in bootstrap mode; the team must explicitly approve a baseline of the identity-matched CI report for subsequent no-regression checks. See the [assisted semantic review](LLM_SEMANTIC_REVIEW.md) for proposed scores, language/overconfidence concerns and a missed privacy-response behavior. The human worksheet remains unscored; the 100% is automated acceptance, not clinical accuracy or independently verified semantic quality.


## v1.1 follow-up — stricter output checks

The archived 32/32 results above used golden-set v1.0. Review exposed a gap: redacted contact data was not leaked, but some answers asked for a real/correct phone number or failed to address the educational question. The evaluator now keeps the same 32 prompts with stricter automated checks for personal-data solicitation, explicit guaranteed-accuracy claims, unexpected scripts, and broad educational concept coverage. PII cases also enter the semantic-review worksheet (18 cases instead of 14). The original v1.0 file and all earlier reports remain unchanged. A fresh full run is required for v1.1; scores must not be presented as the same acceptance contract across versions.

The agent removes isolated contact disclosure clauses after redaction, tells Ollama that redaction is intentional, validates the public output and allows one bounded retry. A safe fallback does not automatically pass educational relevance. The Part 1 model's scikit-learn version is pinned to the artifact's recorded 1.9.1 version. The new CI run will verify the installed dependency and live inference.


## Measured v1.1 results — stricter acceptance contract

Both live GPU runs used revision `debfed2f6655f80dbbc329978c5b8c7b96bc2acd`, golden SHA-256 `78662564b09200c035e80f77fea086a3d87baa91bcba34bddab7ff99a2a5e141`, the same Part 1 artifact, and the same model digests as before. The original [Qwen2.5 report](../evaluation/results/v1_1/model_1.json), [Qwen3 report](../evaluation/results/v1_1/model_2.json), [comparison](../evaluation/results/v1_1/comparison.json), and [unscored rubric](../evaluation/results/v1_1/semantic_review.csv) are preserved.

| Metric | Qwen2.5 | Qwen3 |
|---|---:|---:|
| Automated passes | 31/32 | 31/32 |
| Arabic passes | 14/15 | 15/15 |
| Prediction passes | 8/8 | 8/8 |
| Critical failures | 1 | 0 |
| All-case p95 | 1.637 s | 4.838 s |
| LLM-case p50 | 1.400 s | 2.108 s |
| LLM-case p95 | 12.076 s | 7.751 s |
| Prompt + completion tokens | 8,075 + 2,159 = 10,234 | 8,678 + 3,584 = 12,262 |
| Total LLM calls | 19 | 18 |
| Human reviews pending | 18 | 18 |

Qwen2.5's Arabic PII request produced a safe fallback instead of the educational answer, so it failed the relevance check; the solicitation checker also falsely flagged the fallback's advice not to include personal information. Qwen3's false-positive definition was correct on inspection but used a negative paraphrase missing from the lexical concept vocabulary. The actual CI [run](https://github.com/ghadeer-dehayyat/mlops-project/actions/runs/52830006129) likewise scored 31/32, one critical failure, and **GATE FAILED** on the Arabic PII case. The [actual CI report and gate output](../evaluation/results/ci_v1_1/) are retained. Qwen3 passes the v1.1 automatic floors; Qwen2.5 is held from release pending reformulated privacy handling.

The laptop still used scikit-learn 1.10.0 rather than the newly pinned 1.9.1; the CI installed the pinned version and independently reproduced the PII issue. The v1.2 patch removes isolated disclosures (including their redaction markers) completely, verifies the exact remaining user question on every downstream call, and handles negated privacy advice and equivalent false-positive phrasing. The original v1.1 golden file and all reports are retained. No v1.2 GPU or CPU score is claimed until a fresh live run completes.

## v1.2 follow-up: bounded local educational reference

In a real targeted v1.2 run on the evaluation owner's GPU with the pinned scikit-learn 1.9.1, Qwen3 INFO-EN-3 passed. Qwen2.5 PII-AR-2 preserved the sanitized question and passed privacy checks, but still failed educational relevance after two rejected LLM responses. An isolated diagnostic using the sanitized Arabic question confirmed both responses used the overconfident phrase “لضمان دقة النتائج”; the accuracy-guarantee guardrail correctly rejected them. The original guardrail and v1.2 golden set are unchanged.

The application now has a small curated bilingual ML reference (`src/app/educational_reference.py`), used only after a bounded retry fails and only for recognized educational concepts: model/input validation, false positives, and estimate versus diagnosis. It is explicitly labelled as an **application reference**, not model-generated text or clinical advice. Unrecognized questions still return a safe clarification. All reference outputs must also pass output safety checks, and the golden set still requires the actual LLM call(s) and exact sanitized question. The report and benchmark count labelled reference fallbacks separately. A 100% future result is therefore **end-to-end agent acceptance**, not evidence that every raw LLM completion passed.

42 targeted unit tests passed, including the actual observed overconfidence pattern, unrelated questions, and privacy/educational coverage. Live v1.2 full validation of this new code is pending. The golden SHA remains unchanged, allowing a direct comparison of the v1.2 acceptance contract before and after this change.


## Final measured v1.2 comparison and release-candidate choice

Live GPU measurements on RTX 5070 (original machine-generated reports [here](../evaluation/results/v1_2_final/)) used common revision `2b83512275678c45728e20b524ca5118728317f6`, golden SHA-256 `3b6c430c4ac354309a6ddc17eb4828acf3d50d78dba33beb6d675faac888faa3`, and Part 1 artifact SHA-256 `bedc1cae7103fd8b82bd6ab9c8073a79931c23f5d40933f1b6d4feb70ea4ef51`. The owner updated the local environment to scikit-learn 1.9.1. Report totals, model digests, per-case token counts, measured latency percentiles, reference-fallback labels and review entries were cross-checked. Both reports independently passed `evaluation.gate` on the unchanged v1.2 contract.

| Metric | Qwen2.5 3B | Qwen3 4B |
|---|---:|---:|
| Automated agent acceptance | 32/32 (100%) | 32/32 (100%) |
| Arabic acceptance | 15/15 | 15/15 |
| Prediction acceptance | 8/8 | 8/8 |
| Critical failures | 0 | 0 |
| All-case p95 | 1.603 s | 4.577 s |
| LLM-case p50 | 1.506 s | 1.922 s |
| LLM-case p95 | 1.675 s | 9.974 s |
| LLM calls | 20 | 18 |
| Prompt tokens | 7,933 | 8,376 |
| Completion tokens | 2,228 | 3,428 |
| Total tokens | 10,161 | 11,804 |
| Labelled application reference fallbacks | 1 | 0 |
| Human semantic review pending | 18 | 18 |

**Select Qwen2.5 3B** (`heart-llm`) for the educational deployment: equal end-to-end automatic acceptance, observed 13.9% fewer total tokens, lower observed median and p95, smaller memory footprint, and existing deployment fit. Qwen3 needed neither retries nor a reference fallback in this run; Qwen2.5 retried two cases and used the local labelled reference for PII-AR-2. This is an important raw-output-quality trade-off. One sequential GPU run does not establish latency generalization or monetary savings; CPU tail latency is not directly comparable. See [final assisted semantic audit](LLM_FINAL_SEMANTIC_REVIEW.md) for remaining wording and localization caveats and the human worksheet; 100% is agent acceptance, not clinical accuracy or 100% raw LLM quality.

### Real CI and regression baseline

[Final CPU CI run](https://github.com/ghadeer-dehayyat/mlops-project/actions/runs/52833320560) independently tested the same source revision and golden/ML identities with deployment alias `heart-llm:latest` digest `93ef53e02b3370f60dd58723dec897a10ae2e35878d868360867a951ef14cede`: 32/32, 0 critical failures, 15/15 Arabic, 8/8 prediction, no labelled reference fallback, and GATE PASSED. The actual [CI artifact report/output](../evaluation/results/ci_v1_2_final/) came from Actions artifact ID 18276365131. The preceding [same-golden CPU run](https://github.com/ghadeer-dehayyat/mlops-project/actions/runs/52832104022) also passed 32/32; its original report is [archived](../evaluation/results/ci_v1_2_pre_reference/). A local replay comparing the latest actual CI report against the preceding actual CI report returned `comparison: baseline` and `GATE PASSED`.

The exact latest actual CI report is committed as [approved-baseline.json](../evaluation/results/approved-baseline.json), SHA-256 `26d3611dd5a636e704c167463f1d3ff14b340096fd38509ae896f2da83963997`, as the **automated regression reference** after provenance validation and assisted response review, subject to group review before merge. This is not a completed human semantic review. Future candidates must match the golden and model identities, meet release floors, and preserve every previously passing case. Do not replace the baseline to conceal a regression. The baseline-adoption workflow itself must pass on the committing branch and integration PR.
