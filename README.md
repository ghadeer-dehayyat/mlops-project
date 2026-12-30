# Heart Disease Prediction | End-to-End MLOps

![FastAPI Tests](https://github.com/ghadeer-dehayyat/mlops-project/actions/workflows/ci.yml/badge.svg)
![Docker Build, Scan & Push](https://github.com/ghadeer-dehayyat/mlops-project/actions/workflows/docker.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688)
![MLflow](https://img.shields.io/badge/MLflow-Model_Tracking-0194E2)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Minikube-326CE5)
![Argo CD](https://img.shields.io/badge/Argo_CD-GitOps-EF7B4D)

An end-to-end educational MLOps system for heart disease prediction, integrating machine learning, experiment tracking, model promotion, REST API serving, automated testing, secure container delivery, and GitOps-based Kubernetes deployment.

Developed as part of the AI381 Machine Learning Operations course.

**Project Part 2:** a bilingual Ollama tool-calling agent, a real golden-set CI gate, privacy/grounding checks, Grafana and Jaeger observability, and measured model comparison. See the [Part 2 architecture](ARCHITECTURE.md#13-project-part-2--llm-agent-and-operations), [evaluation](docs/LLM_EVALUATION.md), [LLM memo](docs/LLM_MODEL_SELECTION.md), [observability](docs/OBSERVABILITY.md), and [live demo plan](docs/PART2_DEMO.md). Historical Part 1 measurements below remain unchanged.

## Table of Contents

- [Project Highlights](#project-highlights)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Model Performance](#model-performance)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
- [API Usage](#api-usage)
- [Model Training](#model-training)
- [Docker Deployment](#docker-deployment)
- [Kubernetes Deployment](#kubernetes-deployment)
- [GitOps with Argo CD](#gitops-with-argo-cd)
- [CI/CD Pipeline](#cicd-pipeline)
- [Testing and Reliability](#testing-and-reliability)
- [Documentation](#documentation)
- [Team Contributions](#team-contributions)
- [Limitations](#limitations)

## Project Highlights

- Three candidate machine learning models with shared preprocessing.
- MLflow experiment tracking and champion model registration.
- Model promotion gates based on quality, latency, and model size.
- FastAPI prediction service with Pydantic input validation.
- 22 automated API test cases.
- Multi-stage, non-root Docker image.
- Automated container smoke testing and Trivy vulnerability scanning.
- Commit-tagged container images published to GitHub Container Registry.
- Kubernetes deployment with two replicas and health probes.
- Automated GitOps synchronization and configuration drift recovery.
- Verified end-to-end delivery from GitHub merge to Kubernetes deployment.

## System Architecture

```mermaid
flowchart TD
    DATA["Heart Disease Dataset"] --> TRAIN["Training and Evaluation"]
    TRAIN --> MLFLOW["MLflow Tracking"]
    TRAIN --> GATE{"Promotion Gate"}
    GATE -->|Approved| MODEL["Champion Model Artifacts"]
    MODEL -->|Commit artifacts| GIT["GitHub Repository"]

    GIT --> CI["GitHub Actions"]
    CI --> TEST["Automated Tests"]
    TEST --> BUILD["Docker Build"]
    BUILD --> SMOKE["Smoke Test"]
    SMOKE --> SCAN["Trivy Scan"]
    SCAN --> GHCR["Container Registry"]
    GHCR --> UPDATE["Git Manifest Update"]
    UPDATE --> ARGO["Argo CD"]
    ARGO --> K8S["Kubernetes Deployment"]

    K8S --> P1["FastAPI Pod 1"]
    K8S --> P2["FastAPI Pod 2"]
    CLIENT["In-cluster Client"] --> SVC["ClusterIP Service"]
    SVC --> P1
    SVC --> P2
```

Model training is executed separately from the automated application delivery workflows. Approved model artifacts are packaged into the serving container image.

For the complete architecture, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Technology Stack

| Layer | Technologies |
|---|---|
| Programming | Python 3.12 |
| Machine Learning | Scikit-learn, pandas, NumPy |
| Experiment Tracking | MLflow |
| Model Serialization | Joblib |
| API | FastAPI, Pydantic, Uvicorn |
| Testing | Pytest, HTTPX |
| Containerization | Docker |
| Security Scanning | Trivy |
| CI/CD | GitHub Actions |
| Container Registry | GHCR |
| Orchestration | Kubernetes, Minikube |
| GitOps | Argo CD |
| Version Control | Git, GitHub |

## Model Performance

The project uses the UCI Cleveland heart disease dataset with 303 records and 13 input features.

Three classifiers were evaluated:

| Model | CV F1 | Test F1 | Recall | ROC-AUC |
|---|---:|---:|---:|---:|
| Logistic Regression | 0.801 | 0.867 | 0.929 | 0.958 |
| Random Forest | 0.779 | 0.900 | 0.964 | 0.943 |
| Gradient Boosting | 0.776 | 0.881 | 0.929 | 0.945 |

Logistic Regression was selected based on training-set cross-validation performance and resource constraints.

### Current Champion

| Metric | Value |
|---|---:|
| Model | Logistic Regression |
| Model version | 1 |
| Accuracy | 86.89% |
| Precision | 81.25% |
| Recall | 92.86% |
| F1 score | 86.67% |
| ROC-AUC | 95.78% |

These values represent recorded offline evaluation results, not live production performance.

See [MODEL_SELECTION.md](MODEL_SELECTION.md) and [Model Comparison](docs/model_comparison.md) for additional details.

## Repository Structure

```text
mlops-project/
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── docker.yml
├── data/
│   └── heart.csv
├── docs/
│   └── model_comparison.md
├── gitops/
│   └── application.yaml
├── k8s/
│   ├── deployment.yaml
│   └── service.yaml
├── models/
│   ├── model.joblib
│   └── metrics.json
├── scripts/
│   └── smoke_test.sh
├── src/
│   └── app/
│       ├── config.py
│       ├── main.py
│       ├── model.py
│       └── schemas.py
├── tests/
├── training/
│   ├── preprocess.py
│   ├── train.py
│   └── evaluate.py
├── .dockerignore
├── Dockerfile
├── requirements.txt
├── ARCHITECTURE.md
├── MODEL_SELECTION.md
├── RUNBOOK.md
├── COST.md
├── TEAM_ROLES.md
└── README.md
```

## Quick Start

### Prerequisites

For local API execution:

- Python 3.12
- Git

For container and Kubernetes deployment:

- Docker
- kubectl
- Minikube

The commands below assume a Linux or WSL terminal.

### Clone the Repository

```bash
git clone https://github.com/ghadeer-dehayyat/mlops-project.git
cd mlops-project
```

### Create a Virtual Environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

### Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Run the Application

```bash
uvicorn src.app.main:app --host 0.0.0.0 --port 8000
```

Open:

- Swagger UI: http://localhost:8000/docs
- Health endpoint: http://localhost:8000/health

The committed model artifacts allow inference without retraining the model or starting MLflow.

## API Usage

### Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | /health | Model availability and metadata |
| POST | /predict | Heart disease classification |
| GET | /docs | Interactive API documentation |

### Health Check

```bash
curl -fsS http://localhost:8000/health
```

The response includes the application status, model availability, and stored model metadata.

### Prediction Example

```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{
    "age": 67,
    "sex": 1,
    "cp": 4,
    "trestbps": 160,
    "chol": 286,
    "fbs": 0,
    "restecg": 2,
    "thalach": 108,
    "exang": 1,
    "oldpeak": 1.5,
    "slope": 2,
    "ca": 3,
    "thal": 3
  }'
```

Expected response for the verified champion:

```json
{
  "prediction": 1,
  "result": "Heart disease detected"
}
```

Prediction labels:

- `0`: No heart disease detected.
- `1`: Heart disease detected.

These labels are educational model outputs, not medical diagnoses.

### Error Handling

| HTTP Status | Meaning |
|---|---|
| 200 | Successful request |
| 422 | Invalid request input |
| 503 | Model unavailable |
| 500 | Unexpected prediction error |

The `MODEL_PATH` environment variable can override the default model artifact location. The associated metadata file remains at `models/metrics.json`, so alternative model artifacts must be accompanied by consistent metadata.

## Model Training

Start an MLflow tracking server in a separate terminal from the repository root:

```bash
source .venv/bin/activate

mlflow server \
  --host 127.0.0.1 \
  --port 5000 \
  --backend-store-uri sqlite:///mlflow.db \
  --artifacts-destination ./mlartifacts
```

Open the MLflow UI at http://localhost:5000.

In another terminal:

```bash
source .venv/bin/activate

export MLFLOW_TRACKING_URI=http://127.0.0.1:5000
```

For initial champion registration in a new tracking environment:

```bash
python -m training.train --bootstrap
```

For subsequent training runs:

```bash
python -m training.train
```

### Promotion Gate

| Criterion | Default requirement |
|---|---:|
| Accuracy | >= 0.80 |
| F1 score | >= 0.80 |
| Recall | >= 0.80 |
| p95 prediction latency | <= 50 ms |
| Serialized model size | <= 500 KB |

Normal promotion also requires an improvement over the existing champion's F1 score. Initial registry bootstrap is handled separately.

The training process records parameters, metrics, model artifacts, model signatures, dataset hashes, and slice-level evaluation results in MLflow.

Approved models are registered under `heart-disease-classifier` with the `champion` alias.

Promoted artifacts are exported to:

```text
models/model.joblib
models/metrics.json
```

Review generated artifacts and evaluation results before committing changes.

Training and promotion are currently executed separately from the GitHub Actions delivery workflows.

## Docker Deployment

### Build Locally

```bash
docker build --pull -t heart-api:local .
```

### Run the Container

```bash
docker run --rm -d \
  --name heart-api \
  -p 8000:8000 \
  heart-api:local
```

Verify:

```bash
docker ps
curl -fsS http://localhost:8000/health
```

Stop:

```bash
docker stop heart-api
```

### Use the Published Image

Retrieve the image reference directly from the deployment manifest:

```bash
IMAGE=$(awk '$1 == "image:" {print $2; exit}' k8s/deployment.yaml)

docker pull "$IMAGE"

docker run --rm -d \
  --name heart-api \
  -p 8000:8000 \
  "$IMAGE"
```

Published images are available through:

[GitHub Container Registry](https://github.com/ghadeer-dehayyat/mlops-project/pkgs/container/mlops-project)

The deployment uses full Git commit SHA tags rather than the mutable `latest` tag.

### Container Smoke Test

```bash
bash scripts/smoke_test.sh "$IMAGE" 8001
```

The smoke test verifies model loading and a successful prediction, then removes its temporary container.

## Kubernetes Deployment

### Start Minikube

Ensure Docker is running.

```bash
minikube start \
  --driver=docker \
  --cpus=2 \
  --memory=3072 \
  --nodes=1
```

Verify the cluster:

```bash
kubectl get nodes
kubectl get pods -A
kubectl config current-context
```

The expected context is `minikube`.

### Manual Deployment

For standalone Kubernetes verification before enabling GitOps:

```bash
kubectl apply -f k8s/

kubectl rollout status deployment/heart-api \
  --timeout=300s
```

Inspect the resources:

```bash
kubectl get deployment,rs,pods,svc -l app=heart-api
```

### Access the Application

```bash
kubectl port-forward svc/heart-api 8000:80
```

Open http://localhost:8000/docs.

Use another terminal for API requests while port forwarding is active.

### Deployment Configuration

| Configuration | Value |
|---|---|
| Replicas | 2 |
| Service type | ClusterIP |
| Service port | 80 |
| Container port | 8000 |
| CPU request / limit | 100m / 500m |
| Memory request / limit | 256Mi / 512Mi |
| Update strategy | RollingUpdate |
| maxSurge | 1 |
| maxUnavailable | 0 |
| Container UID/GID | 999 |

The deployment includes startup, readiness, and liveness probes, non-root execution, disabled privilege escalation, dropped Linux capabilities, and a RuntimeDefault seccomp profile.

## GitOps with Argo CD

Argo CD continuously reconciles the cluster with the desired configuration stored in Git.

### Install Argo CD

The project was verified using Argo CD v3.6.6.

```bash
kubectl create namespace argocd \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -n argocd \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.6/manifests/install.yaml
```

Wait for the components to become ready:

```bash
kubectl get pods -n argocd
```

### Register the Application

```bash
kubectl apply -f gitops/application.yaml
```

The application monitors the `k8s/` directory on the `main` branch and deploys resources to the `default` namespace.

| GitOps Policy | Configuration |
|---|---|
| Automatic synchronization | Enabled |
| Self-healing | Enabled |
| Automatic pruning | Disabled |

### Access the Argo CD Dashboard

```bash
kubectl port-forward svc/argocd-server \
  -n argocd 8080:443
```

Open https://localhost:8080.

Retrieve the initial administrator password in a separate terminal:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath='{.data.password}' | base64 -d

echo
```

Use `admin` as the initial username. Keep credentials private.

### Verify Synchronization

```bash
kubectl get applications -n argocd
kubectl get deployment heart-api
kubectl get pods -l app=heart-api
```

Expected steady state:

```text
NAME        SYNC STATUS   HEALTH STATUS
heart-api   Synced        Healthy
```

Once GitOps is active, application configuration changes should be made through Git rather than manual modifications to the managed Deployment.

## CI/CD Pipeline

Two GitHub Actions workflows implement automated application delivery.

### Pull Request Validation

- Install Python dependencies.
- Execute automated API tests.
- Build the Docker image.
- Execute container smoke tests.
- Scan the image using Trivy.

Pull request builds do not publish container images or modify deployment manifests.

### Main Branch Delivery

```mermaid
flowchart LR
    PR["Merge PR"] --> TEST["FastAPI Tests"]
    TEST --> BUILD["Docker Build"]
    BUILD --> SMOKE["Smoke Test"]
    SMOKE --> SCAN["Trivy"]
    SCAN --> PUSH["GHCR Push"]
    PUSH --> GIT["Manifest Update"]
    GIT --> ARGO["Argo CD"]
    ARGO --> K8S["Rolling Update"]
```

Successful main-branch builds publish commit-tagged images to GHCR.

Eligible builds automatically update the image reference in `k8s/deployment.yaml`. Argo CD detects the Git change and reconciles the Kubernetes Deployment without requiring a manual application update.

The configured Trivy policy fails the build for fixable HIGH or CRITICAL vulnerabilities.

## Testing and Reliability

### Automated API Tests

```bash
python -m pytest -v
```

The project contains 22 automated API tests covering:

- Health endpoint behavior.
- Model loading.
- Prediction functionality.
- Input validation.
- Error handling.

### Verified Infrastructure Tests

| Test | Result |
|---|---|
| Container smoke test | Passed |
| Missing-model failure handling | Passed |
| Kubernetes deployment | Passed |
| Pod replacement | Passed |
| Manual scaling | Passed |
| Rolling update | Passed |
| Kubernetes rollback | Passed |
| GHCR image deployment | Passed |
| Argo CD automatic synchronization | Passed |
| GitOps configuration drift recovery | Passed |
| Post-synchronization API tests | Passed |
| End-to-end automated deployment | Passed |

### End-to-End Deployment Evidence

The delivery cycle was verified on December 11, 2026, following the merge of pull request #6.

| Evidence | Observed result |
|---|---|
| Source commit | 063ac97 |
| FastAPI Tests | Workflow #25 passed |
| Docker Build, Scan & Push | Workflow #7 passed |
| Automated manifest commit | 4bc4f73 |
| Argo CD synchronization | Automatically initiated, succeeded |
| Application state | Synced and Healthy |
| Available replicas | 2/2 |
| Container restarts | 0 |

The desired image reference in Git exactly matched the deployed image reference.

GitOps self-healing was also verified by manually increasing the replica count from two to three. Argo CD restored the desired count of two replicas.

## Model Lineage

The system provides traceability through:

```text
Git commit SHA
    -> GHCR image tag
    -> Kubernetes deployment
    -> Model version
    -> MLflow run ID
    -> Dataset SHA-256
```

The `/health` endpoint exposes the stored model metadata.

This metadata supports lineage investigation but does not independently verify the availability of the original MLflow run.

## Documentation

| Document | Purpose |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design and architecture diagrams |
| [MODEL_SELECTION.md](MODEL_SELECTION.md) | Model selection rationale |
| [Model Comparison](docs/model_comparison.md) | Candidate evaluation results |
| [RUNBOOK.md](RUNBOOK.md) | Operational procedures and troubleshooting |
| [COST.md](COST.md) | Resource measurements and cost analysis |
| [TEAM_ROLES.md](TEAM_ROLES.md) | Team responsibilities |

## Team Contributions

| Team Member | Responsibilities |
|---|---|
| Aya | ML training, experiment tracking, evaluation, and promotion gates |
| Lujain | FastAPI development, input validation, and automated testing |
| Lama | Docker, container security, CI/CD, and GHCR integration |
| Ghadeer | Kubernetes, deployment reliability, Argo CD, GitOps, and documentation |

All team members contribute to integration, testing, and project review.

## Limitations

- The dataset is small and is not representative of all patient populations.
- The application is not clinically validated.
- Minikube uses a single-node cluster and does not provide node-level high availability.
- Rolling updates preserved available replicas during observed tests, but continuous request testing was not performed to establish zero downtime.
- Resource measurements reflect light or idle workloads.
- Automated model retraining is not currently integrated into the delivery workflows.
- The current dataset SHA-256 matches the serving metadata, but the original MLflow run has not been independently revalidated.
- Automatic resource pruning is disabled.

## Disclaimer

This project is developed for educational purposes as part of an MLOps course. It is not a medical diagnostic system and must not be used as a substitute for professional medical assessment.
