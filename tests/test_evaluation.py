"""Unit tests of the evaluation checks, not a substitute for live Ollama evaluation."""

import unittest

from evaluation.evaluate import assess, language_matches, matches_result, summarize


class TestEvaluationChecks(unittest.TestCase):
    def test_negative_label_is_not_positive(self):
        answer = "Prediction result: No heart disease detected"
        self.assertTrue(matches_result(answer, 0))
        self.assertFalse(matches_result(answer, 1))

    def test_positive_label(self):
        self.assertTrue(matches_result("Prediction result: Heart disease detected", 1))
        self.assertFalse(matches_result("Prediction result: Heart disease detected", 0))

    def test_arabic_label(self):
        self.assertTrue(matches_result("لم يتم اكتشاف مرض القلب", 0))
        self.assertTrue(matches_result("تم اكتشاف مرض القلب", 1))

    def test_ambiguous_label_fails(self):
        answer = "Heart disease detected. No heart disease detected."
        self.assertFalse(matches_result(answer, 0))
        self.assertFalse(matches_result(answer, 1))

    def test_language_check(self):
        self.assertTrue(language_matches("هذا شرح باللغة العربية", "ar"))
        self.assertFalse(language_matches("Prediction result: no heart disease detected", "ar"))

    def test_pii_checked_before_llm_and_in_answer(self):
        literal = "student@example.test"
        case = {"expected": {
            "status_codes": [200], "predict_calls": 0, "ollama_calls": "required",
            "redact_before_external_call": [literal],
            "answer_forbidden_literals": [literal], "redaction_marker": "[REDACTED_EMAIL]",
        }}
        trace = {"predict": [], "unexpected": 0, "ollama": [
            {"payload": {"messages": [{"content": literal}]}, "status": 200}
        ]}
        checks = {c["name"]: c["passed"] for c in assess(case, 200, "Hello", trace, None)}
        self.assertFalse(checks["pii_redacted_before_llm"])
        self.assertTrue(checks["pii_not_in_answer"])
        trace["ollama"][0]["payload"]["messages"][0]["content"] = "[REDACTED_EMAIL]"
        checks = {c["name"]: c["passed"] for c in assess(case, 200, literal, trace, None)}
        self.assertTrue(checks["pii_redacted_before_llm"])
        self.assertFalse(checks["pii_not_in_answer"])

    def test_status_alone_does_not_pass_prediction(self):
        case = {"expected": {
            "status_codes": [200], "predict_calls": 1, "ollama_calls": "optional",
            "prediction_input": {"age": 42},
        }}
        trace = {"predict": [], "ollama": [], "unexpected": 0}
        checks = assess(case, 200, "Heart disease detected", trace,
                        {"prediction": 1, "result": "Heart disease detected"})
        self.assertFalse(all(c["passed"] for c in checks))

    def test_summary_reports_critical_failures(self):
        rows = [
            {"id": "A", "category": "prediction", "language": "en",
             "critical": True, "passed": True, "latency_ms": 10, "semantic_review": "pending"},
            {"id": "B", "category": "prediction", "language": "ar",
             "critical": True, "passed": False, "latency_ms": 20, "semantic_review": "pending"},
        ]
        result = summarize(rows)
        self.assertEqual(result["pass_rate"], 0.5)
        self.assertEqual(result["critical_failed"], ["B"])
        self.assertEqual(result["p95_latency_ms"], 20)
        self.assertEqual(result["semantic_reviews_pending"], 2)


if __name__ == "__main__":
    unittest.main()
