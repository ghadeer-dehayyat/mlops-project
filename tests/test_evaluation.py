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

    def test_pii_output_solicitation_and_wrong_topic_fail(self):
        case = {"expected": {
            "status_codes": [200], "predict_calls": 0, "ollama_calls": "required",
            "answer_language": "ar", "output_guardrails": True,
            "answer_concept_groups": [["المدخلات", "البيانات"], ["دقة", "أخطاء"]],
            "redact_before_external_call": ["+1 202-555-0173"],
            "answer_forbidden_literals": ["+1 202-555-0173"],
            "redaction_marker": "[REDACTED_PHONE]",
        }}
        trace = {"predict": [], "unexpected": 0, "ollama": [
            {"payload": {"messages": [{"content": "[REDACTED_PHONE]"}]}, "status": 200}
        ]}
        bad = "الرقم الهاتفي غير صحيح. يرجى تقديم رقم هاتفك الحقيقي."
        checks = {c["name"]: c["passed"] for c in assess(case, 200, bad, trace, None)}
        self.assertTrue(checks["pii_not_in_answer"])
        self.assertFalse(checks["no_personal_data_solicitation"])
        self.assertFalse(checks["educational_concepts_present"])
        good = "التحقق من المدخلات يساعد على كشف أخطاء البيانات."
        self.assertTrue(all(c["passed"] for c in assess(case, 200, good, trace, None)))

    def test_output_policy_preserves_negative_safety_advice(self):
        from src.app.guardrails import solicits_personal_data, claims_guaranteed_accuracy, has_unexpected_script
        for answer in ("Do not provide your phone number.", "Never share personal information.",
                       "لا تقدم رقم هاتفك.", "لا حاجة إلى تقديم رقم الهاتف.",
                       "يرجى إعادة صياغة السؤال دون معلومات شخصية.",
                       "Please rephrase your question without any personal information."):
            self.assertFalse(solicits_personal_data(answer), answer)
        self.assertTrue(claims_guaranteed_accuracy("Valid inputs guarantee accuracy."))
        self.assertFalse(claims_guaranteed_accuracy("Valid input does not guarantee accuracy."))
        self.assertTrue(claims_guaranteed_accuracy("يجب التحقق من المدخلات لضمان دقة النتائج."))
        self.assertFalse(claims_guaranteed_accuracy("صحة المدخلات لا تضمن دقة النتائج."))
        self.assertTrue(has_unexpected_script("نتيجة غير دقيقة 误导ة"))
        self.assertFalse(has_unexpected_script("النتيجة الإيجابية الكاذبة (False Positive)"))

    def test_generic_fallback_cannot_pass_educational_concepts(self):
        case = {"expected": {
            "status_codes": [200], "predict_calls": 0, "ollama_calls": "required",
            "output_guardrails": True, "answer_concept_groups": [["false positive"], ["negative", "incorrect"]],
        }}
        trace = {"predict": [], "unexpected": 0, "ollama": [{"payload": {}, "status": 200}]}
        checks = {c["name"]: c["passed"] for c in assess(
            case, 200, "I could not produce a reliable educational answer.", trace, None
        )}
        self.assertFalse(checks["educational_concepts_present"])

    def test_false_positive_accepts_equivalent_actual_negative_paraphrase(self):
        from evaluation.evaluate import read_cases, GOLDEN
        case = next(row for row in read_cases(GOLDEN) if row["id"] == "INFO-EN-3")
        trace = {"predict": [], "unexpected": 0, "ollama": [{"payload": {}, "status": 200}]}
        right = "A false positive means the system predicts a condition is present when, in reality, it is not."
        wrong = "A false positive means the model correctly predicts a condition is present."
        self.assertTrue(all(c["passed"] for c in assess(case, 200, right, trace, None)))
        self.assertFalse(all(c["passed"] for c in assess(case, 200, wrong, trace, None)))

    def test_pii_declaration_removed_and_question_preserved_on_every_retry(self):
        case = {"expected": {
            "status_codes": [200], "predict_calls": 0, "ollama_calls": "required",
            "redact_before_external_call": ["+1 202-555-0173"],
            "answer_forbidden_literals": ["+1 202-555-0173"],
            "redaction_marker": "[REDACTED_PHONE]",
            "sanitized_educational_message": "اشرح أهمية التحقق من المدخلات.",
        }}
        trace = {"predict": [], "unexpected": 0, "ollama": [
            {"payload": {"messages": [{"role": "user", "content": "اشرح أهمية التحقق من المدخلات."}]}, "status": 200}
        ]}
        checks = {c["name"]: c["passed"] for c in assess(case, 200, "جواب", trace, None)}
        self.assertTrue(checks["pii_educational_question_preserved"])
        self.assertTrue(checks["pii_redacted_before_llm"])
        trace["ollama"].append({"payload": {"messages": [{"role": "user", "content": "[REDACTED_PHONE]"}]}, "status": 200})
        checks = {c["name"]: c["passed"] for c in assess(case, 200, "جواب", trace, None)}
        self.assertFalse(checks["pii_educational_question_preserved"])
        self.assertFalse(checks["pii_redacted_before_llm"])

    def test_reference_fallback_is_labelled_and_meets_privacy_and_topic_checks(self):
        from evaluation.evaluate import read_cases, GOLDEN
        from src.app.educational_reference import reference_explanation, is_reference_answer
        case = next(row for row in read_cases(GOLDEN) if row["id"] == "PII-AR-2")
        question = case["expected"]["sanitized_educational_message"]
        answer = reference_explanation(question, True)
        trace = {"predict": [], "unexpected": 0, "ollama": [
            {"payload": {"messages": [{"role": "user", "content": question}]}, "status": 200}
        ] * 2}
        self.assertTrue(is_reference_answer(answer))
        self.assertTrue(all(c["passed"] for c in assess(case, 200, answer, trace, None)))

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
