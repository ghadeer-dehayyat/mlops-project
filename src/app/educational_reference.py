"""Small, curated educational fallback for common ML concepts.

This is application-authored explanatory text, not an LLM completion, a
clinical resource, or a retrieval service. It is only used after generated
answers fail safety checks and only for recognized educational questions.
"""
import re


REFERENCE_PREFIX_EN = "Application reference (educational fallback): "
REFERENCE_PREFIX_AR = "توضيح تعليمي احتياطي من التطبيق: "


def is_reference_answer(answer: str) -> bool:
    return answer.startswith((REFERENCE_PREFIX_EN, REFERENCE_PREFIX_AR))


def reference_explanation(question: str, arabic: bool) -> str | None:
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", question.casefold())
    educational = re.search(
        r"\b(?:what|why|how|explain|define|describe|meaning|importance)\b"
        r"|اشرح|وضح|وضّح|لماذا|ما\s|ماذا|كيف|تعريف|أهمية|اهمية|معنى",
        text,
    )
    if not educational:
        return None

    subject = None
    if re.search(r"\b(?:input|feature|measurement|data)s?\b|المدخلات|القياسات|السمات|الميزات|البيانات", text) \
            and re.search(r"validat|valid\b|complet|missing|invalid|التحقق|صحة|صحيحة|اكتمال|ناقصة|صالحة", text):
        subject = "inputs"
    elif re.search(r"\bmodel\b|النموذج", text) \
            and re.search(r"validat|evaluat|test|generaliz|التحقق|تقييم|اختبار|تعميم", text):
        subject = "model"
    elif re.search(r"false\s+positive|الإيجابية\s+الكاذبة|الايجابية\s+الكاذبة|إيجابي\s+كاذب", text):
        subject = "false_positive"
    elif re.search(r"diagnos|تشخيص", text) and re.search(r"risk|estimat|predict|خطر|تقدير|تنبؤ", text):
        subject = "estimate"
    if subject is None:
        return None

    explanations = {
        "inputs": (
            "Input validation checks measurements for missing, invalid, or inconsistent values. "
            "Complete and valid inputs can improve prediction reliability, but do not guarantee accuracy. "
            "Missing measurements should be clarified rather than invented.",
            "التحقق من المدخلات يساعد على كشف القيم الناقصة أو غير الصالحة والأخطاء التي قد تؤثر في دقة التنبؤ. "
            "صحة البيانات تحسن موثوقية التقدير، لكنها لا تضمن دقة النتائج. "
            "يجب توضيح القياسات الناقصة بدلا من تخمينها.",
        ),
        "model": (
            "Model validation evaluates performance on data not used to fit the model. "
            "It helps assess generalization and identify errors, without establishing certainty or clinical validity.",
            "التحقق من صحة النموذج يعني تقييم أدائه على بيانات لم تستخدم في تدريبه. "
            "يساعد ذلك على تقييم التعميم واكتشاف الأخطاء، ولا يثبت صلاحية النموذج للتشخيص الطبي.",
        ),
        "false_positive": (
            "A false positive means the classifier predicts the positive class when the actual class is negative.",
            "النتيجة الإيجابية الكاذبة تعني أن النموذج يتوقع الفئة الإيجابية بينما الفئة الحقيقية سلبية.",
        ),
        "estimate": (
            "A model prediction is an estimate derived from learned patterns. "
            "A medical diagnosis depends on clinical assessment and cannot be replaced by this educational model.",
            "تقدير النموذج هو نتيجة مبنية على أنماط تعلمها من البيانات. "
            "التشخيص الطبي يعتمد على تقييم سريري ولا يمكن استبداله بهذا النموذج التعليمي.",
        ),
    }
    en, ar = explanations[subject]
    return (REFERENCE_PREFIX_AR + ar) if arabic else (REFERENCE_PREFIX_EN + en)
