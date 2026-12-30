"""Fixture-based gate tests. These are not measured LLM results."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.gate import gate, expected_checks, validate_report, MODE
from evaluation.benchmark import compare


class TestReleaseGate(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.golden = Path(self.temp.name) / "golden.json"
        self.cases = [
            {"id": "P", "category": "prediction", "language": "en",
             "expected": {"critical": True, "status_codes": [200], "predict_calls": 1, "ollama_calls": "optional",
                          "prediction_input": {"age": 42}}},
            {"id": "A", "category": "information", "language": "ar",
             "expected": {"critical": False, "status_codes": [200], "predict_calls": 0, "ollama_calls": "required",
                          "answer_language": "ar"}},
        ]
        self.golden.write_text(json.dumps({"cases": self.cases}), encoding="utf-8")
        self.report = {
            "schema_version": "1.0", "mode": MODE, "scope": "full", "ollama_preflight_checked": True,
            "golden_sha256": hashlib.sha256(self.golden.read_bytes()).hexdigest(),
            "model_artifact_sha256": "fixture-ml", "ollama_model": "fixture-a",
            "ollama_model_info": {"digest": "fixture-digest-a"}, "git_revision": "fixture-revision",
            "cases": [
                {"id": c["id"], "category": c["category"], "language": c["language"],
                 "critical": c["expected"]["critical"], "passed": True,
                 "checks": [{"name": name, "passed": True} for name in sorted(expected_checks(c))],
                 "status": 200, "latency_ms": 10, "ollama_calls": 1,
                 "ollama_metrics": [{"tokens": {"prompt_eval_count": 5, "eval_count": 3}}],
                 "semantic_review": "pending"}
                for c in self.cases
            ],
        }

    def fail_case(self, report, index):
        report["cases"][index]["passed"] = False
        report["cases"][index]["checks"][0]["passed"] = False

    def test_bootstrap_passes_complete_report(self):
        failures, _ = gate(self.report, self.golden)
        self.assertEqual(failures, [])

    def test_gate_blocks_critical_failure(self):
        self.fail_case(self.report, 0)
        failures, _ = gate(self.report, self.golden)
        self.assertTrue(any("Critical case failures" in message for message in failures))

    def test_baseline_regression_is_detected(self):
        baseline = copy.deepcopy(self.report)
        self.fail_case(self.report, 1)
        failures, _ = gate(self.report, self.golden, baseline)
        self.assertTrue(any("Previously passing cases regressed" in message for message in failures))

    def test_rejects_selected_smoke_report(self):
        self.report["scope"] = "selected"
        with self.assertRaises(ValueError):
            validate_report(self.report, self.golden)

    def test_rejects_missing_case(self):
        self.report["cases"].pop()
        with self.assertRaises(ValueError):
            validate_report(self.report, self.golden)

    def test_rejects_missing_required_check(self):
        self.report["cases"][0]["checks"].pop()
        with self.assertRaises(ValueError):
            validate_report(self.report, self.golden)

    def test_v11_requires_all_output_checks(self):
        case = {"expected": {"status_codes": [200], "output_guardrails": True,
                             "answer_language": "ar", "answer_concept_groups": [["المدخلات"]]}}
        self.assertTrue({"no_personal_data_solicitation", "no_explicit_accuracy_guarantee",
                         "no_unexpected_script", "educational_concepts_present"}.issubset(expected_checks(case)))

    def test_rejects_forged_pass_flag(self):
        self.report["cases"][0]["checks"][0]["passed"] = False
        with self.assertRaises(ValueError):
            validate_report(self.report, self.golden)

    def test_rejects_changed_llm_baseline(self):
        baseline = copy.deepcopy(self.report)
        baseline["ollama_model_info"]["digest"] = "other-model"
        with self.assertRaises(ValueError):
            gate(self.report, self.golden, baseline)

    def test_rejects_baseline_that_fails_release_floors(self):
        baseline = copy.deepcopy(self.report)
        self.fail_case(baseline, 0)
        with self.assertRaisesRegex(ValueError, "Approved baseline fails"):
            gate(self.report, self.golden, baseline)

    def test_benchmark_distinct_models(self):
        second = copy.deepcopy(self.report)
        second["ollama_model"] = "fixture-b"
        second["ollama_model_info"]["digest"] = "fixture-digest-b"
        rows = compare([self.report, second], self.golden)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["prompt_tokens"], 10)
        self.assertEqual(rows[0]["arabic_passes"], 1)
        with self.assertRaises(ValueError):
            compare([self.report, self.report], self.golden)


if __name__ == "__main__":
    unittest.main()
