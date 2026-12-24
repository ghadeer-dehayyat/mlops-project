
import os
import httpx


import json

from src.app.schemas import HeartDiseaseInput
import re
from pydantic import ValidationError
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
                "Predict heart disease using the existing "
                "Heart Disease Machine Learning model. "
                "Use this tool only when the user provides "
                "all required patient measurements."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "age": {"type": "number"},
                    "sex": {"type": "number"},
                    "cp": {"type": "number"},
                    "trestbps": {"type": "number"},
                    "chol": {"type": "number"},
                    "fbs": {"type": "number"},
                    "restecg": {"type": "number"},
                    "thalach": {"type": "number"},
                    "exang": {"type": "number"},
                    "oldpeak": {"type": "number"},
                    "slope": {"type": "number"},
                    "ca": {"type": "number"},
                    "thal": {"type": "number"}
                },
                "required": [
                    "age", "sex", "cp", "trestbps",
                    "chol", "fbs", "restecg", "thalach",
                    "exang", "oldpeak", "slope", "ca", "thal"
                ]
            }
        }
    }
]
REQUIRED_FIELDS = [
    "age", "sex", "cp", "trestbps", "chol",
    "fbs", "restecg", "thalach", "exang",
    "oldpeak", "slope", "ca", "thal"
]


def extract_measurements(message: str) -> dict:
    measurements = {}

    for field in REQUIRED_FIELDS:
        pattern = (
            rf"\b{field}\s*[:=]\s*"
            rf"(-?\d+(?:\.\d+)?)\b"
        )

        match = re.search(pattern, message, re.IGNORECASE)

        if match:
            measurements[field] = float(match.group(1))

    return measurements


async def run_agent(user_message: str) -> str:
    # Step 1: Validate and sanitize user input
    safe_message = validate_agent_input(user_message)

    # Step 2: Extract measurements from the user's message
    user_measurements = extract_measurements(safe_message)

    prediction_requested = bool(
        re.search(
            r"\b(predict|prediction|predicting)\b",
            safe_message,
            re.IGNORECASE
        )
    )

    # Step 3: Handle prediction requests directly
    if prediction_requested:

        missing_fields = [
            field for field in REQUIRED_FIELDS
            if field not in user_measurements
        ]

        if missing_fields:
            return redact_pii(
                "I cannot make a prediction yet. "
                "Please provide these missing measurements: "
                + ", ".join(missing_fields)
            )

        # Step 4: Validate measurements using Pydantic
        try:
            validated_input = HeartDiseaseInput.model_validate(
                user_measurements
            )
        except ValidationError:
            return (
                "Some measurements are invalid. "
                "Please check the values and try again."
            )

        # Step 5: Call the actual prediction API
        prediction_result = await call_prediction_tool(
            validated_input.model_dump()
        )

        # Step 6: Return the actual API result
        return redact_pii(
            "Prediction result: "
            + str(prediction_result.get("result", "Result unavailable"))
        )

    # Step 7: Handle normal informational questions using Ollama
    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful heart disease information assistant. "
                "Answer general questions clearly. "
                "Never invent patient measurements or predictions. "
                "Do not present information as a medical diagnosis."
            ),
        },
        {
            "role": "user",
            "content": safe_message,
        },
    ]

    ollama_result = await call_ollama(messages)

    assistant_message = ollama_result.get("message", {})

    # Step 8: Redact PII from the final response
    answer = assistant_message.get("content", "")

    return redact_pii(answer)
