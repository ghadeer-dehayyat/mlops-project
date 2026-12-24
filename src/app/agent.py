
import os
import httpx

from src.app.guardrails import validate_agent_input
import json

from src.app.schemas import HeartDiseaseInput
import re
from pydantic import ValidationError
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
    # Step 1: Apply input security checks
    safe_message = validate_agent_input(user_message)

    # Step 2: Extract measurements directly from user input
    user_measurements = extract_measurements(safe_message)

    prediction_requested = bool(
        re.search(
            r"\b(predict|prediction|predicting)\b",
            safe_message,
            re.IGNORECASE
        )
    )

    # Step 3: Block prediction if measurements are missing
    if prediction_requested:
        missing_fields = [
            field for field in REQUIRED_FIELDS
            if field not in user_measurements
        ]

        if missing_fields:
            return (
                "I cannot make a prediction yet. "
                "Please provide these missing measurements: "
                + ", ".join(missing_fields)
            )

    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful heart disease information assistant. "
                "Use the predict_heart_disease tool only when the user "
                "requests a prediction and provides all 13 measurements. "
                "Never invent or assume patient measurements. "
                "If information is missing, ask the user for it. "
                "Do not present predictions as a medical diagnosis."
            ),
        },
        {
            "role": "user",
            "content": safe_message,
        },
    ]

    # Step 4: Ask Ollama to respond or call a tool
    for _ in range(3):
        ollama_result = await call_ollama(
            messages,
            tools=PREDICTION_TOOL,
        )

        assistant_message = ollama_result.get("message", {})
        messages.append(assistant_message)

        tool_calls = assistant_message.get("tool_calls", [])

        # No tool requested; return normal answer
        if not tool_calls:
            return assistant_message.get("content", "")

        # Step 5: Execute requested tools safely
        for tool_call in tool_calls:
            function = tool_call.get("function", {})
            tool_name = function.get("name")

            if tool_name != "predict_heart_disease":
                raise ValueError("Unknown tool requested by the agent.")

            # Never trust measurements generated by the LLM.
            # Use only measurements extracted from the user's message.
            if len(user_measurements) != len(REQUIRED_FIELDS):
                return "Please provide all 13 patient measurements first."

            try:
                validated_input = HeartDiseaseInput.model_validate(
                    user_measurements
                )
            except ValidationError:
                return (
                    "Some measurements are invalid. "
                    "Please check the values and try again."
                )

            prediction_result = await call_prediction_tool(
                validated_input.model_dump()
            )

            messages.append(
                {
                    "role": "tool",
                    "content": json.dumps(prediction_result),
                }
            )

    return "The agent could not complete the request."
