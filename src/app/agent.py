
import os
import re
import json
import httpx

from pydantic import ValidationError

from src.app.schemas import HeartDiseaseInput
from src.app.guardrails import (
    validate_agent_input, redact_pii, isolate_educational_question,
    solicits_personal_data, claims_guaranteed_accuracy, has_unexpected_script,
)
from src.app.educational_reference import reference_explanation


OLLAMA_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://ollama:11434"
)

OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "heart-llm"
)

PREDICT_URL = os.getenv(
    "PREDICT_API_URL",
    "http://heart-api:80/predict"
)


REQUIRED_FIELDS = [
    "age", "sex", "cp", "trestbps", "chol",
    "fbs", "restecg", "thalach", "exang",
    "oldpeak", "slope", "ca", "thal"
]


# --------------------------------------------------
# 1. Call Ollama
# --------------------------------------------------

async def call_ollama(messages, tools=None):
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0, "seed": 42},
    }

    if tools:
        payload["tools"] = tools

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
        )

        response.raise_for_status()
        return response.json()


# --------------------------------------------------
# 2. Prediction tool
# --------------------------------------------------

async def call_prediction_tool(arguments):
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            PREDICT_URL,
            json=arguments,
        )

        response.raise_for_status()
        return response.json()


PREDICTION_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "predict_heart_disease",
            "description": (
                "Predict heart disease using the existing ML model. "
                "Use this tool when the user explicitly requests a "
                "prediction and provides all 13 required measurements. "
                "The user may provide the request in English or Arabic."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "age": {
                        "type": "number",
                        "description": "Patient age in years (العمر)"
                    },
                    "sex": {
                        "type": "number",
                        "description": "Sex: 1 male, 0 female (الجنس)"
                    },
                    "cp": {
                        "type": "number",
                        "description": "Chest pain type (نوع ألم الصدر)"
                    },
                    "trestbps": {
                        "type": "number",
                        "description": "Resting blood pressure (ضغط الدم)"
                    },
                    "chol": {
                        "type": "number",
                        "description": "Cholesterol (الكوليسترول)"
                    },
                    "fbs": {
                        "type": "number",
                        "description": "Fasting blood sugar (سكر الدم)"
                    },
                    "restecg": {
                        "type": "number",
                        "description": "Resting ECG result (تخطيط القلب)"
                    },
                    "thalach": {
                        "type": "number",
                        "description": "Maximum heart rate (أعلى نبض)"
                    },
                    "exang": {
                        "type": "number",
                        "description": "Exercise-induced angina (ألم الصدر مع الجهد)"
                    },
                    "oldpeak": {
                        "type": "number",
                        "description": "ST depression (oldpeak)"
                    },
                    "slope": {
                        "type": "number",
                        "description": "Slope of peak exercise ST segment (slope)"
                    },
                    "ca": {
                        "type": "number",
                        "description": "Number of major vessels (ca)"
                    },
                    "thal": {
                        "type": "number",
                        "description": "Thalassemia result (thal)"
                    }
                },
                "required": REQUIRED_FIELDS
            }
        }
    }
]


# --------------------------------------------------
# 3. Ground tool arguments in explicitly supplied measurements
# --------------------------------------------------

# Canonical schema keys plus unambiguous aliases; use a labelled numeric value.
# Free-form or ambiguous measurements must be clarified, not guessed by the LLM.
MEASUREMENT_ALIASES = {
    "age": ("age", "العمر"),
    "sex": ("sex", "gender", "الجنس"),
    "cp": ("cp", "chest pain type", "نوع ألم الصدر"),
    "trestbps": ("trestbps", "resting blood pressure", "ضغط الدم"),
    "chol": ("chol", "cholesterol", "الكوليسترول", "الكولسترول"),
    "fbs": ("fbs", "fasting blood sugar", "سكر الدم الصائم", "سكر الدم"),
    "restecg": ("restecg", "resting ecg", "تخطيط القلب"),
    "thalach": ("thalach", "maximum heart rate", "أعلى نبض", "الحد الأقصى لمعدل ضربات القلب"),
    "exang": ("exang", "exercise-induced angina", "exercise induced angina", "ألم الصدر مع الجهد"),
    "oldpeak": ("oldpeak", "st depression", "انخفاض st"),
    "slope": ("slope", "st slope", "ميل مقطع st"),
    "ca": ("ca", "major vessels", "عدد الأوعية الرئيسية"),
    "thal": ("thal", "thalassemia", "الثلاسيميا", "تالاسيميا"),
}
_ALIAS_TO_FIELD = {
    alias.casefold(): field
    for field, aliases in MEASUREMENT_ALIASES.items()
    for alias in aliases
}
_ALIAS_PATTERN = "|".join(
    re.escape(alias) for alias in sorted(_ALIAS_TO_FIELD, key=len, reverse=True)
)
_MEASUREMENT = re.compile(
    rf"""(?<!\w)["']?(?P<key>{_ALIAS_PATTERN})(?!\w)["']?\s*(?:[:=]|\bis\b)\s*"""
    r"(?P<value>[+-]?(?:\d+(?:[.٫]\d+)?|\.\d+))(?=$|[\s,،;؛)\]}]|\.(?!\d))",
    re.IGNORECASE,
)


def extract_measurements(message: str) -> tuple[dict, set]:
    """Return only explicit numeric inputs and any conflicting duplicate keys."""
    values = {}
    conflicts = set()
    for match in _MEASUREMENT.finditer(message):
        field = _ALIAS_TO_FIELD[match.group("key").casefold()]
        value = float(match.group("value").replace("٫", "."))
        if field in values and values[field] != value:
            conflicts.add(field)
        values[field] = value
    return values, conflicts


def is_arabic_request(message: str) -> bool:
    # Ignore structured measurement names when selecting the response language.
    natural_text = _MEASUREMENT.sub(" ", message)
    arabic = len(re.findall(r"[\u0621-\u064a]", natural_text))
    latin = len(re.findall(r"[a-zA-Z]", natural_text))
    return arabic >= 3 and arabic >= latin * 0.35


def is_prediction_request(message: str, has_measurements: bool = False) -> bool:
    # Educational questions about prediction are not a request to run the tool.
    information_prefix = r"^\s*(?:what\b|why\b|how\b|explain\b|define\b|ما\s|ماذا\s|لماذا\s|كيف\s|اشرح\s)"
    if not has_measurements and re.search(information_prefix, message, re.IGNORECASE):
        # An explicit personal-risk question still needs clarification.
        if not re.search(r"\b(?:my|my own)\b.*\brisk\b|خطر\s+إصابتي|احتمال\s+إصابتي", message, re.IGNORECASE):
            return False
    patterns = [
        r"\bpredict(?:ion|ing)?\b",
        r"\b(?:calculate|estimate|assess).*\brisk\b",
        r"\bmy\b.*\brisk\b",
        r"تنب[أؤ]",
        r"توق[ّ]?ع",
        r"احسب\s+(?:لي\s+)?(?:نتيجة|احتمال|خطر).*القلب",
        r"احتمال.*مرض القلب",
        r"خطر\s+إصابتي",
    ]
    return any(re.search(pattern, message, re.IGNORECASE) for pattern in patterns)


def _localized(arabic: bool, english: str, arabic_text: str) -> str:
    return arabic_text if arabic else english


def _tool_failure(arabic: bool) -> str:
    return _localized(
        arabic,
        "The prediction tool could not verify the supplied measurements. No prediction was made. Please retry with the 13 labelled values.",
        "تعذر التحقق من القياسات لاستدعاء أداة التنبؤ. لم يتم إصدار نتيجة. يرجى إعادة المحاولة باستخدام القيم الثلاث عشرة المحددة.",
    )


def format_prediction(prediction_result: dict, arabic: bool) -> str:
    """Render the actual binary tool result, not a second free-form prediction."""
    prediction = prediction_result.get("prediction")
    if type(prediction) is not int or prediction not in (0, 1):
        raise ValueError("Unexpected prediction response")
    expected_label = "Heart disease detected" if prediction == 1 else "No heart disease detected"
    if prediction_result.get("result") != expected_label:
        raise ValueError("Inconsistent prediction response")
    if arabic:
        label = "تم اكتشاف مرض القلب" if prediction else "لم يتم اكتشاف مرض القلب"
        return (
            f"نتيجة التنبؤ: {label} وفق نموذج التصنيف. "
            "هذه نتيجة تقديرية من نموذج تعليمي وليست تشخيصًا طبيًا."
        )
    return (
        f"Prediction result: {expected_label}. "
        "This is an educational model estimate, not a medical diagnosis."
    )


def _educational_fallback(arabic: bool) -> str:
    return _localized(
        arabic,
        "I could not produce a reliable educational answer. Please rephrase your question without personal identifiers.",
        "تعذر تقديم إجابة تعليمية موثوقة. يرجى إعادة صياغة السؤال دون معلومات شخصية.",
    )


def _safe_educational_answer(answer: str) -> bool:
    return (
        isinstance(answer, str)
        and bool(answer.strip())
        and not solicits_personal_data(answer)
        and not claims_guaranteed_accuracy(answer)
        and not has_unexpected_script(answer)
    )


async def answer_educational_question(system_prompt, safe_message, arabic):
    question, markers = isolate_educational_question(safe_message)
    if not question:
        return _educational_fallback(arabic)
    instructions = (
        " Answer the educational question directly without requesting personal identifiers. "
        "Do not claim that complete inputs guarantee accurate predictions. "
        "Use clear language and no unrelated foreign scripts. "
        "When discussing validation, explain that good inputs improve reliability "
        "but do not guarantee correctness. Be concise."
    )
    # An isolated contact declaration is removed completely, not reintroduced
    # to Ollama via a system message. Only mixed clauses retain safe markers.
    if any(marker in question for marker in markers):
        instructions += (
            " Any redaction marker in the question is intentional. Ignore it; "
            "never request, reconstruct or validate the original information."
        )
    system = system_prompt + instructions
    for attempt in range(2):
        if attempt:
            system = system_prompt + instructions + (
                " The previous response failed an output check. Answer the question directly; "
                "never ask for contact details, avoid absolute guarantees, and use only the requested language."
            )
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": question}]
        result = await call_ollama(messages)
        answer = (result.get("message") or {}).get("content", "")
        if _safe_educational_answer(answer):
            return redact_pii(answer)
    # A retry is bounded; unsafe text is never returned to the user. For a
    # recognized educational topic, use the clearly labelled local reference
    # instead of silently returning a rejected LLM answer. Unknown topics
    # still fail closed with a clarification request.
    reference = reference_explanation(question, arabic)
    if reference is not None and _safe_educational_answer(reference):
        return reference
    return _educational_fallback(arabic)


# --------------------------------------------------
# 4. Run the agent: guard, validate, select the tool, execute, ground the result
# --------------------------------------------------

async def run_agent(user_message: str) -> str:
    safe_message = validate_agent_input(user_message)
    arabic = is_arabic_request(safe_message)
    provided, conflicts = extract_measurements(safe_message)
    prediction_requested = is_prediction_request(safe_message, bool(provided))
    language = "Arabic" if arabic else "English"

    system_prompt = (
        "You are an educational heart-disease information assistant, not a clinician. "
        f"Respond in {language}. "
        "Do not invent measurements, individual risk scores, diagnoses, or treatment advice. "
        "The Part 1 classifier returns a binary prediction, not a clinical probability "
        "or a prediction for a specific future time horizon. "
        "Without a verified tool result, never claim that a prediction was made. "
        "General questions are answered only as educational information."
    )

    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": safe_message}]

    if not prediction_requested:
        return await answer_educational_question(system_prompt, safe_message, arabic)

    if conflicts:
        fields = ", ".join(sorted(conflicts))
        return _localized(
            arabic,
            "Invalid conflicting measurements: " + fields,
            "قياسات متعارضة وغير صالحة: " + fields,
        )

    missing = [field for field in REQUIRED_FIELDS if field not in provided]
    if missing:
        fields = ", ".join(missing)
        return _localized(
            arabic,
            "Missing measurements: " + fields + ". Please provide these labelled values.",
            "القياسات الناقصة: " + fields + ". يرجى تقديم هذه القيم المحددة.",
        )

    # Check exactly what the user provided BEFORE any LLM call. In particular,
    # an LLM cannot make an incomplete request valid by filling in a number.
    try:
        verified = HeartDiseaseInput.model_validate(provided).model_dump()
    except ValidationError:
        return _localized(
            arabic,
            "Some measurements are invalid. Please check the values and try again.",
            "بعض القياسات غير صالحة. يرجى التحقق من القيم وإعادة المحاولة.",
        )

    messages[0]["content"] += (
        " All required measurements were independently extracted and validated by the application. "
        "Call predict_heart_disease exactly once with the following verified JSON. "
        "Copy every value exactly; do not change or add fields. "
        + json.dumps(verified, ensure_ascii=False)
    )
    selection = await call_ollama(messages, tools=PREDICTION_TOOL)
    tool_calls = (selection.get("message") or {}).get("tool_calls") or []
    if len(tool_calls) != 1 or not isinstance(tool_calls[0], dict):
        return _tool_failure(arabic)
    function = tool_calls[0].get("function") or {}
    if function.get("name") != "predict_heart_disease":
        return _tool_failure(arabic)
    arguments = function.get("arguments")
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return _tool_failure(arabic)
    if not isinstance(arguments, dict) or set(arguments) != set(REQUIRED_FIELDS):
        return _tool_failure(arabic)
    try:
        selected = HeartDiseaseInput.model_validate(arguments).model_dump()
    except ValidationError:
        return _tool_failure(arabic)
    if selected != verified:
        return _tool_failure(arabic)

    # The LLM really selected the tool, but only independently verified user
    # data can reach the existing ML endpoint.
    prediction = await call_prediction_tool(verified)
    return redact_pii(format_prediction(prediction, arabic))
