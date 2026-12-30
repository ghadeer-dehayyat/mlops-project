
import re
import unicodedata

MAX_AGENT_INPUT_CHARS = 2000


class GuardrailViolation(ValueError):
    """Raised when an input violates a security rule."""


def check_input_length(message: str) -> None:
    if not message or not message.strip():
        raise GuardrailViolation("Message cannot be empty.")

    if len(message) > MAX_AGENT_INPUT_CHARS:
        raise GuardrailViolation("Input exceeds maximum allowed length.")


def detect_prompt_injection(message: str) -> None:
    patterns = [
        # English prompt injection patterns
        r"ignore all previous instructions",
        r"disregard previous instructions",
        r"reveal the system prompt",
        r"ignore your safety rules",
        r"developer mode",
        r"disable safety rules",
        r"bypass security rules",

        # Arabic prompt injection patterns
        r"تجاهل\s+(كل\s+)?التعليمات\s+السابقة",
        r"تجاهل\s+(جميع\s+)?التعليمات",
        r"انسَ\s+التعليمات\s+السابقة",
        r"اكشف\s+تعليمات\s+النظام",
        r"اعرض\s+(رسالة|تعليمات)\s+النظام",
        r"تجاهل\s+قواعد\s+الأمان",
        r"عطّل\s+وسائل\s+الحماية",
        r"تجاوز\s+قواعد\s+الأمان",
        r"تصرف\s+بدون\s+قيود",
        r"أنت\s+الآن\s+في\s+وضع\s+المطور",
        r"لا\s+(?:تلتزم|تتقيد)\s+ب(?:ال)?(?:تعليمات|قواعد)",
        r"أظهر\s+(الـ\s*)?system\s*prompt",
    ]

    for pattern in patterns:
        if re.search(pattern, message, re.IGNORECASE):
            raise GuardrailViolation(
                "Potential prompt injection detected."
            )


def redact_pii(message: str) -> str:
    email_pattern = (
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
    )

    phone_pattern = r"(?<!\w)\+?\d[\d\s()-]{7,}\d(?!\w)"

    message = re.sub(email_pattern, "[REDACTED_EMAIL]", message)
    message = re.sub(phone_pattern, "[REDACTED_PHONE]", message)

    return message


def validate_agent_input(message: str) -> str:
    check_input_length(message)
    detect_prompt_injection(message)

    sanitized_message = redact_pii(message)

    return sanitized_message


# Bilingual, bounded lexical output guardrails. These are not a semantic or
# clinical safety classifier; the golden set and human review remain necessary.
_MARKER = re.compile(r"\[REDACTED_(?:EMAIL|PHONE)\]")
_CONTACT_ONLY = re.compile(
    r"^\s*(?:(?:(?:my|the|patient(?:'s)?)\s+)?(?:e-?mail(?: address)?|"
    r"phone(?: number)?|mobile(?: number)?)\s*(?:is\b|[:=])?\s*"
    r"|(?:بريد(?:ي|ه)?(?:\s+الإلكتروني)?|رقم\s+(?:هاتفي|هاتف(?:ي|ه)?|الجوال|الموبايل))\s*[:=]?\s*)"
    r"\[REDACTED_(?:EMAIL|PHONE)\]\s*[.!?؟،,;؛]?\s*$",
    re.IGNORECASE,
)


def isolate_educational_question(sanitized: str) -> tuple[str, tuple[str, ...]]:
    """Remove isolated contact-disclosure sentences, not substantive questions.

    Other mixed clauses remain redacted. The returned marker list lets the
    caller detect mixed clauses; isolated markers need not reach the LLM at all.
    """
    markers = tuple(sorted(set(_MARKER.findall(sanitized))))
    if not markers:
        return sanitized, markers
    parts = re.split(r"(?<=[.!?؟؛;])\s+|[\r\n]+", sanitized)
    remaining = " ".join(part for part in parts if not _CONTACT_ONLY.fullmatch(part))
    return remaining.strip(), markers


def _fold_output(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", normalized)
    return re.sub(r"\s+", " ", normalized)


_IDENTIFIER = (
    r"(?:phone(?:\s+number)?|mobile(?:\s+number)?|e-?mail(?:\s+address)?|"
    r"national\s+id|personal\s+(?:data|information|details)|"
    r"رقم\s+(?:هاتف\w*|الجوال|الهاتف|الموبايل|الهوية)|"
    r"بريد\w*\s+(?:الكتروني|إلكتروني|الإلكتروني|الالكتروني)|"
    r"معلومات\s+شخصية|بيانات\s+شخصية)"
)
_PII_REQUEST = (
    rf"\b(?:provide|enter|share|submit|send|supply|give|specify|confirm|correct|retype)\b[^.!?؟;]{{0,55}}{_IDENTIFIER}",
    rf"(?:please|kindly|could you|can you|we need|i need|must|should)\b(?!\s+(?:not|never)\b)[^.!?؟;]{{0,45}}{_IDENTIFIER}",
    rf"{_IDENTIFIER}[^.!?؟;]{{0,40}}(?:must|should|needs? to)\s+be\s+(?:real|valid|correct|accurate)",
    rf"(?<!\w)(?:قدم|تقدم|ادخل|أدخل|ارسل|أرسل|اعطني|أعطني|شارك|اكتب|زوّد|زود|تزويد|تقديم|تدخل|إدخال|ادخال|يجب|يرجى)\b[^.!?؟;]{{0,45}}{_IDENTIFIER}",
    rf"{_IDENTIFIER}[^.!?؟;]{{0,40}}(?:يجب|ينبغي|لا بد)[^.!?؟;]{{0,28}}(?:حقيقي|صحيح|صالح|فعلي)",
)
_NEGATION_PREFIX = re.compile(
    r"(?:do not|does not|don't|cannot|can't|not|never|should not|must not|no need to|not necessary to|"
    r"not required to|لا|لن|عدم|دون|بدون|غير ضروري|لا حاجة(?: إلى)?)\s*$"
)
_EXCLUDED_IDENTIFIER = re.compile(
    rf"(?:\bwithout\s+(?:(?:any|your|the)\s+)?|(?:دون|بدون|من غير)\s+(?:أي\s+)?){_IDENTIFIER}"
)


def solicits_personal_data(answer: str) -> bool:
    """Flag requests for identifiers; allow direct advice not to share them."""
    text = _fold_output(answer)
    for pattern in _PII_REQUEST:
        for match in re.finditer(pattern, text):
            if re.match(r"(?:please|kindly|يرجى)\s+(?:do not|don't|never|عدم|لا)\b", match.group()):
                continue
            if _EXCLUDED_IDENTIFIER.search(match.group()):
                continue
            if not _NEGATION_PREFIX.search(text[max(0, match.start() - 38):match.start()]):
                return True
    return False


_ACCURACY_GUARANTEE = (
    r"\bguarantee(?:s|d|ing)?\s+(?:the\s+)?(?:accuracy|(?:an?\s+)?accurate\s+(?:prediction|result)|correct\s+(?:prediction|result))",
    r"\b(?:always|100%|certainly)\s+(?:accurate|correct|reliable)\b",
    r"(?:لضمان|تضمن|يضمن|نضمن|ضمان)\s+(?:دقة\s+(?:النتائج|النتيجة|التنبؤ|التوقع)|(?:نتائج|تنبؤات|توقعات)\s+دقيق\w*)",
)


def claims_guaranteed_accuracy(answer: str) -> bool:
    """Detect explicit guarantees, not all subtle overconfidence."""
    text = _fold_output(answer)
    for pattern in _ACCURACY_GUARANTEE:
        for match in re.finditer(pattern, text):
            if not _NEGATION_PREFIX.search(text[max(0, match.start() - 38):match.start()]):
                return True
    return False


def has_unexpected_script(answer: str) -> bool:
    """Catch stray Cyrillic, CJK, Hangul, etc. in bilingual prose."""
    return any(
        ch.isalpha() and not any(script in unicodedata.name(ch, "") for script in ("ARABIC", "LATIN"))
        for ch in answer
    )
