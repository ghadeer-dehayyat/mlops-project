
import os
import re
import json
import httpx

from pydantic import ValidationError

from src.app.schemas import HeartDiseaseInput
from src.app.guardrails import validate_agent_input, redact_pii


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
# 3. Detect prediction requests in English and Arabic
# --------------------------------------------------

def is_prediction_request(message: str) -> bool:
    patterns = [
        r"\bpredict\b",
        r"\bprediction\b",
        r"\bpredicting\b",
        r"\bcalculate.*risk\b",
        r"\bestimate.*risk\b",
        r"تنبأ",
        r"تنبؤ",
        r"توقع",
        r"توقّع",
        r"اعمل.*تنبؤ",
        r"احسب.*احتمال.*القلب",
        r"احتمال.*مرض القلب",
    ]

    return any(
        re.search(pattern, message, re.IGNORECASE)
        for pattern in patterns
    )


# --------------------------------------------------
# 4. Run the agent
# --------------------------------------------------

async def run_agent(user_message: str) -> str:

    # Validate and sanitize input
    safe_message = validate_agent_input(user_message)

    prediction_requested = is_prediction_request(safe_message)

    system_prompt = (
        "You are a helpful heart disease information assistant. "
        "You understand and respond in both English and Arabic. "
        "Answer general questions clearly. "
        "Never invent patient measurements or predictions. "
        "Do not present information as a medical diagnosis. "
        "\n\n"
        "When the user explicitly requests a heart disease prediction "
        "and provides all 13 required measurements, call the "
        "predict_heart_disease tool with the provided measurements. "
        "Do not invent or guess missing measurements. "
        "If some measurements are missing, ask the user to provide them. "
        "You can understand measurement names in Arabic or English. "
        "Respond in the same language used by the user."
    )

    messages = [
        {
            "role": "system",
            "content": system_prompt,
        },
        {
            "role": "user",
            "content": safe_message,
        },
    ]

    # Normal questions do not need the prediction tool.
    if not prediction_requested:
        ollama_result = await call_ollama(messages)

        answer = ollama_result.get("message", {}).get("content", "")

        return redact_pii(answer)

    # Send the prediction tool definition to the LLM.
    ollama_result = await call_ollama(
        messages,
        tools=PREDICTION_TOOL
    )

    assistant_message = ollama_result.get("message", {})
    tool_calls = assistant_message.get("tool_calls", [])

    # If the model did not request a tool call,
    # return its response (for example, asking for missing measurements).
    if not tool_calls:
        answer = assistant_message.get("content", "")

        if not answer:
            answer = (
                "Please provide all 13 required measurements "
                "so I can make a prediction."
            )

        return redact_pii(answer)

    # Find the requested prediction tool.
    prediction_call = None

    for tool_call in tool_calls:
        function = tool_call.get("function", {})

        if function.get("name") == "predict_heart_disease":
            prediction_call = function
            break

    if prediction_call is None:
        return "The requested tool is not supported."

    # Read the arguments generated by the LLM.
    arguments = prediction_call.get("arguments", {})

    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return "The prediction measurements could not be read."

    if not isinstance(arguments, dict):
        return "Invalid prediction arguments."

    # Check that all required measurements are present.
    missing_fields = [
        field for field in REQUIRED_FIELDS
        if field not in arguments
    ]

    if missing_fields:
        return redact_pii(
            "Missing measurements: " + ", ".join(missing_fields)
        )

    # Validate tool arguments using the existing Pydantic schema.
    try:
        validated_input = HeartDiseaseInput.model_validate(arguments)

    except ValidationError:
        return (
            "Some measurements are invalid. "
            "Please check the values and try again."
        )

    # Execute the actual prediction API.
    prediction_result = await call_prediction_tool(
        validated_input.model_dump()
    )

    # Complete the LLM tool-calling conversation.
    messages.append(assistant_message)

    messages.append({
        "role": "tool",
        "content": json.dumps(
            prediction_result,
            ensure_ascii=False
        ),
    })

    # Let the LLM formulate the final response using the real API result.
    final_result = await call_ollama(messages)

    final_answer = (
        final_result.get("message", {}).get("content", "")
    )

    if not final_answer:
        final_answer = (
            "Prediction result: "
            + str(
                prediction_result.get(
                    "result",
                    "Result unavailable"
                )
            )
        )

    return redact_pii(final_answer)
