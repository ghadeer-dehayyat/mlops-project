
from fastapi.testclient import TestClient
from src.app.main import app


def test_health_endpoint_returns_200():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200


def test_health_endpoint_reports_healthy_and_model_loaded():
    with TestClient(app) as client:
        response = client.get("/health")
        data = response.json()

        assert data["status"] == "healthy"
        assert data["model_loaded"] is True

        assert "model_info" in data
        assert data["model_info"]["model_type"] == "logistic_regression"
        assert data["model_info"]["mlflow_run_id"]
        assert data["model_info"]["model_version"] == 1
        assert "features" in data["model_info"]
        assert "metrics" in data["model_info"]
        assert "data_sha256" in data["model_info"]
        assert len(data["model_info"]["data_sha256"]) == 64

def test_health_returns_503_when_model_is_missing(monkeypatch):
    def mock_load_model(model_path):
        raise FileNotFoundError("Model not found")

    monkeypatch.setattr(
        "src.app.main.load_heart_model",
        mock_load_model,
    )

    with TestClient(app) as client:
        response = client.get("/health")

        assert response.status_code == 503
        assert response.json()["status"] == "unhealthy"
        assert response.json()["model_loaded"] is False


def test_swagger_docs_endpoint_available():
    with TestClient(app) as client:
        response = client.get("/docs")
        assert response.status_code == 200
