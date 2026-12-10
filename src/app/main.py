
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from src.app.model import (
    load_heart_model,
    predict_heart_disease,
)
from src.app.config import MODEL_PATH
from src.app.schemas import HeartDiseaseInput, PredictionResponse


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[2]
METRICS_PATH = ROOT_DIR / "models" / "metrics.json"


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        app.state.model = load_heart_model(MODEL_PATH)
        app.state.model_error = None
        logger.info("Model loaded successfully")

    except Exception as exc:
        app.state.model = None
        app.state.model_error = str(exc)
        logger.exception("Failed to load model")

    try:
        with open(METRICS_PATH, "r") as file:
            app.state.model_metadata = json.load(file)

    except (OSError, json.JSONDecodeError):
        app.state.model_metadata = None
        logger.exception("Failed to load model metadata")

    yield


app = FastAPI(
    title="Heart Disease Prediction API",
    description="Educational FastAPI service for heart disease prediction.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
def health_check():
    model = getattr(app.state, "model", None)

    if model is None:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "model_loaded": False,
                "detail": "Model is not loaded",
            },
        )

    return {
        "status": "healthy",
        "model_loaded": True,
        "model_info": getattr(app.state, "model_metadata", None),
    }


@app.post("/predict", response_model=PredictionResponse)
def predict(payload: HeartDiseaseInput):
    model = getattr(app.state, "model", None)

    if model is None:
        raise HTTPException(
            status_code=503,
            detail="Model is not loaded",
        )

    try:
        pred_int, label = predict_heart_disease(
            model,
            payload.model_dump(),
        )

        return PredictionResponse(
            prediction=pred_int,
            result=label,
        )

    except Exception:
        logger.exception("Prediction failed")

        raise HTTPException(
            status_code=500,
            detail="Internal server error during prediction",
        )
