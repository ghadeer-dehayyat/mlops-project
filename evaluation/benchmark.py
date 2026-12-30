"""Run or compare real full evaluations of two or more Ollama models.

All models use the same application, synthetic golden set and ML artifact.
Automated pass rates are not human semantic-quality scores. Complete the review
worksheet separately before making a final model selection.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

from evaluation.gate import DEFAULT_GOLDEN, read_json, validate_report

ROOT = Path(__file__).resolve().parents[1]


def p95(values):
    ordered = sorted(values)
    return ordered[math.ceil(.95 * len(ordered)) - 1] if ordered else None


def score(report, golden):
    expected, results = validate_report(report, golden)
    rows = report["cases"]
    ar = [key for key in results if expected[key]["language"] == "ar"]
    pred = [key for key in results if expected[key]["category"] == "prediction"]
    calls = [call for row in rows for call in row.get("ollama_metrics", [])]
    llm_latencies = [row["latency_ms"] for row in rows if row["ollama_calls"] > 0]
    successful_llm_latencies = [row["latency_ms"] for row in rows
                               if row["ollama_calls"] > 0 and row["status"] == 200]
    tokens = [call.get("tokens") or {} for call in calls]

    def token_total(key):
        return sum(t[key] for t in tokens) if tokens and all(type(t.get(key)) is int for t in tokens) else None

    return {
        "model": report["ollama_model"],
        "digest": report["ollama_model_info"]["digest"],
        "automated_passes": sum(results.values()),
        "total_cases": len(results),
        "automated_pass_rate": sum(results.values()) / len(results),
        "arabic_passes": sum(results[key] for key in ar),
        "arabic_total": len(ar),
        "prediction_passes": sum(results[key] for key in pred),
        "prediction_total": len(pred),
        "critical_failures": [key for key in results if not results[key] and expected[key]["expected"]["critical"]],
        "all_case_p95_ms": p95([row["latency_ms"] for row in rows]),
        "llm_case_p50_ms": statistics.median(llm_latencies) if llm_latencies else None,
        "llm_case_p95_ms": p95(llm_latencies),
        "successful_llm_case_p95_ms": p95(successful_llm_latencies),
        "llm_calls": len(calls),
        "prompt_tokens": token_total("prompt_eval_count"),
        "completion_tokens": token_total("eval_count"),
        "manual_reviews_pending": sum(row.get("semantic_review") == "pending" for row in rows),
        "reference_fallbacks": sum(bool(row.get("reference_fallback_used")) for row in rows),
    }


def compare(reports, golden):
    if len(reports) < 2:
        raise ValueError("At least two full reports required")
    results = [score(report, golden) for report in reports]
    if len({row["digest"] for row in results}) != len(results):
        raise ValueError("Model digests must be distinct, not aliases of the same weights")
    if len({report["model_artifact_sha256"] for report in reports}) != 1:
        raise ValueError("Compared runs must use the same Part 1 ML artifact")
    revisions = {report.get("git_revision") for report in reports}
    if None in revisions or len(revisions) != 1:
        raise ValueError("Compared runs must record the same Git revision")
    return results


def write_review(reports, path):
    """Generate a fresh worksheet only if no completed worksheet would be overwritten."""
    if path.exists():
        return
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=[
            "model", "case_id", "category", "language", "rubric", "answer_preview", "score_0_or_1", "notes"
        ])
        writer.writeheader()
        for report in reports:
            for row in report["cases"]:
                if row.get("semantic_review") == "pending":
                    writer.writerow({
                        "model": report["ollama_model"], "case_id": row["id"],
                        "category": row["category"], "language": row["language"],
                        "rubric": row["rubric"], "answer_preview": row["answer_preview"],
                        "score_0_or_1": "", "notes": "",
                    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--models", nargs="+", help="Installed Ollama model names to evaluate sequentially")
    source.add_argument("--reports", type=Path, nargs="+", help="Existing full evaluation reports")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation" / "results" / "benchmark")
    args = parser.parse_args()
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        if args.models:
            if len(set(args.models)) < 2:
                raise ValueError("Choose at least two distinct models")
            paths = []
            for index, model in enumerate(args.models, start=1):
                path = (args.output_dir / f"model_{index}.json").resolve()
                print(f"\nEvaluating {model}", flush=True)
                subprocess.run([
                    sys.executable, "-m", "evaluation.evaluate", "--model", model,
                    "--ollama-url", args.ollama_url, "--golden", str(args.golden.resolve()),
                    "--output", str(path),
                ], cwd=ROOT, check=True)
                paths.append(path)
        else:
            paths = args.reports
        reports = [read_json(path) for path in paths]
        rows = compare(reports, args.golden)
        out = args.output_dir / "comparison.json"
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_review(reports, args.output_dir / "semantic_review.csv")
        for row in rows:
            print(f"{row['model']}: {row['automated_passes']}/{row['total_cases']} "
                  f"Arabic {row['arabic_passes']}/{row['arabic_total']} "
                  f"prediction {row['prediction_passes']}/{row['prediction_total']} "
                  f"LLM-case p95={row['llm_case_p95_ms']} ms "
                  f"critical failures={len(row['critical_failures'])}")
        print(f"Comparison: {out}")
        print("Review semantic_review.csv before making a quality claim.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Benchmark error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
