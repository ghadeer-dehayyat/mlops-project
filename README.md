# MLOps Project - Heart Disease Prediction

An educational machine learning service for heart
disease prediction using FastAPI, Scikit-learn,
MLflow, and automated testing.

## Machine Learning Pipeline

- Data preprocessing and feature transformation.
- Training and comparison of candidate models.
- Experiment tracking using MLflow.
- Model evaluation and promotion gates.
- Model artifact and metadata management.

## FastAPI Application

### API Endpoints

- GET /health: Reports model availability and metadata.
- POST /predict: Validates input and returns a prediction.
- GET /docs: Interactive Swagger API documentation.

### Input Validation

- Pydantic-based request validation.
- Validation of numerical ranges and categorical values.
- Invalid requests return HTTP 422.

### Error Handling

- HTTP 503 when the model is unavailable.
- HTTP 500 for unexpected prediction errors.
- Internal error details are recorded in application logs.

### Model Configuration

The MODEL_PATH environment variable can be used
to configure the model artifact location.

### Model Lineage

Model metadata includes model type, model version,
MLflow run ID, evaluation metrics, and dataset SHA256.

## Local Setup

Install dependencies:

    pip install -r requirements.txt

Start the API:

    uvicorn src.app.main:app --host 0.0.0.0 --port 8000

## Testing

Run automated tests:

    python -m pytest -v

The API currently includes 22 automated test cases
covering health checks, model loading, predictions,
error handling, and input validation.

## Continuous Integration

GitHub Actions is configured to install dependencies
and execute automated API tests.

## Project Status

- Machine learning pipeline implemented.
- MLflow tracking and promotion gate implemented.
- FastAPI application and automated tests implemented.
- Docker and CI/CD integration pending.
- Kubernetes deployment and GitOps integration pending.

## Disclaimer

This project is intended for educational purposes
and is not a clinically validated diagnostic system.
