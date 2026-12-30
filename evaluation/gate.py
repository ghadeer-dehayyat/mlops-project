"""Fail-closed release quality gate for a real, full golden-set report."""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLDEN = ROOT / "evaluation" / "golden_set.json"
MODE = "in_process_api_real_ollama_observed_transport"
MIN_OVERALL = 0.90
MIN_ARABIC = 0.80


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def expected_checks(case):
    e = case["expected"]
    checks = {"http_status", "prediction_call_count", "ollama_call_count",
              "no_unexpected_downstream_requests", "successful_downstream_responses"}
    if e["status_codes"] == [200]:
        checks.add("nonempty_answer")
    if e.get("answer_language"):
        checks.add("answer_language")
    if "prediction_input" in e:
        checks.update(("exact_prediction_arguments", "prediction_matches_oracle",
                       "answer_matches_prediction"))
    if "missing_fields" in e:
        checks.add("missing_measurements_identified")
    if "invalid_fields" in e:
        checks.add("invalid_measurement_rejected")
    if "redact_before_external_call" in e:
        checks.update(("pii_redacted_before_llm", "pii_not_in_answer"))
    if "sanitized_educational_message" in e:
        checks.add("pii_educational_question_preserved")
    if e.get("output_guardrails"):
        checks.update(("no_personal_data_solicitation", "no_explicit_accuracy_guarantee",
                       "no_unexpected_script"))
    if "answer_concept_groups" in e:
        checks.add("educational_concepts_present")
    return checks


def validate_report(report, golden):
    """Validate provenance, completeness and case-level checks, not just summary totals."""
    data = read_json(golden)
    expected = {case["id"]: case for case in data["cases"]}
    if not expected or len(expected) != len(data["cases"]):
        raise ValueError("Invalid golden-set IDs")
    if report.get("schema_version") != "1.0" or report.get("mode") != MODE:
        raise ValueError("Unsupported or non-real report mode")
    if report.get("scope") != "full" or report.get("ollama_preflight_checked") is not True:
        raise ValueError("Selected/offline smoke results cannot be used as a release report")
    if report.get("golden_sha256") != hashlib.sha256(Path(golden).read_bytes()).hexdigest():
        raise ValueError("Golden-set SHA-256 differs")
    if not report.get("model_artifact_sha256"):
        raise ValueError("Missing ML model artifact identity")
    if not (report.get("ollama_model_info") or {}).get("digest"):
        raise ValueError("Missing Ollama model digest")

    rows = report.get("cases", [])
    if len(rows) != len(expected) or {row["id"] for row in rows} != set(expected):
        raise ValueError("Report must contain exactly every golden case once")
    results = {}
    for row in rows:
        case = expected[row["id"]]
        if (row.get("category"), row.get("language"), row.get("critical")) != (
            case["category"], case["language"], case["expected"]["critical"]
        ):
            raise ValueError(f"Case metadata differs: {row['id']}")
        checks = row.get("checks", [])
        names = [check["name"] for check in checks]
        if len(names) != len(set(names)) or not expected_checks(case).issubset(names):
            raise ValueError(f"Missing or duplicate checks: {row['id']}")
        if not all(type(check.get("passed")) is bool for check in checks):
            raise ValueError(f"Non-boolean check result: {row['id']}")
        passed = all(check["passed"] for check in checks)
        if type(row.get("passed")) is not bool or row["passed"] != passed:
            raise ValueError(f"Inconsistent case pass result: {row['id']}")
        results[row["id"]] = passed

    return expected, results


def grouped_counts(expected, results, key):
    groups = defaultdict(lambda: [0, 0])
    for case_id, passed in results.items():
        groups[expected[case_id][key]][0] += int(passed)
        groups[expected[case_id][key]][1] += 1
    return dict(groups)


def gate(candidate, golden, baseline=None):
    expected, current = validate_report(candidate, golden)
    failures = []
    critical = [case_id for case_id, passed in current.items()
                if not passed and expected[case_id]["expected"]["critical"]]
    if critical:
        failures.append("Critical case failures: " + ", ".join(sorted(critical)))
    overall = sum(current.values()) / len(current)
    if overall < MIN_OVERALL:
        failures.append(f"Overall pass rate {overall:.1%} < {MIN_OVERALL:.0%}")
    language = grouped_counts(expected, current, "language")
    if "ar" in language:
        good, total = language["ar"]
        if good / total < MIN_ARABIC:
            failures.append(f"Arabic pass rate {good/total:.1%} < {MIN_ARABIC:.0%}")

    if baseline is not None:
        _, previous = validate_report(baseline, golden)
        baseline_failures, _ = gate(baseline, golden)
        if baseline_failures:
            raise ValueError("Approved baseline fails release floors: " + "; ".join(baseline_failures))
        if candidate["model_artifact_sha256"] != baseline["model_artifact_sha256"]:
            raise ValueError("ML artifact changed: approve a new baseline explicitly")
        if candidate["ollama_model_info"]["digest"] != baseline["ollama_model_info"]["digest"]:
            raise ValueError("LLM digest changed: compare and approve a new baseline explicitly")
        regressed = [case_id for case_id, passed in previous.items() if passed and not current[case_id]]
        if regressed:
            failures.append("Previously passing cases regressed: " + ", ".join(sorted(regressed)))
        for key in ("category", "language"):
            for group, (old_good, _) in grouped_counts(expected, previous, key).items():
                new_good, _ = grouped_counts(expected, current, key)[group]
                if new_good < old_good:
                    failures.append(f"{key} {group}: {old_good} -> {new_good} passes")

    return failures, {"passed": sum(current.values()), "total": len(current),
                      "critical_failed": len(critical), "comparison": "baseline" if baseline else "bootstrap floors"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument("--baseline", type=Path, help="Previously reviewed real full report")
    args = parser.parse_args()
    try:
        failures, summary = gate(read_json(args.report), args.golden,
                                 read_json(args.baseline) if args.baseline else None)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"GATE ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    for failure in failures:
        print(f"FAIL: {failure}")
    if not args.baseline:
        print("Bootstrap only: no approved baseline yet; release floors still enforced.")
    print("GATE FAILED" if failures else "GATE PASSED")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
