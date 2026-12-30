# Team Roles and Responsibilities

## AI381 – Machine Learning Operations
### Production-Grade ML Service – Project Part 1

## 1. Lujain – FastAPI and Testing

- Implement the FastAPI service.
- Implement health and prediction endpoints.
- Implement Pydantic input validation.
- Implement ML model loading.
- Write at least 10 automated tests.
- Manage application dependencies.

## 2. Lama – Docker and CI/CD

- Implement a secure multi-stage Dockerfile.
- Configure a non-root container user.
- Configure container health checks.
- Implement GitHub Actions workflows.
- Automate testing and Docker image builds.
- Perform security scanning using Trivy.
- Push Docker images to GHCR.

## 3. Aya – ML Training and MLflow

- Implement the model training pipeline.
- Configure MLflow experiment tracking.
- Log model parameters, metrics, and artifacts.
- Evaluate candidate models.
- Implement the model promotion gate.
- Select the champion model.

## 4. Ghadeer – Kubernetes, GitOps and Documentation

- Configure Minikube.
- Implement Kubernetes Deployment manifests.
- Implement Kubernetes Service manifests.
- Deploy the ML service on Minikube.
- Verify deployment reliability and application endpoints.
- Maintain Kubernetes manifests in Git.
- Create the architecture diagram.
- Write README.md.
- Write RUNBOOK.md.
- Write COST.md.

## Shared Responsibilities

- Review pull requests.
- Resolve integration issues.
- Verify end-to-end system functionality.
- Maintain a stable main branch.
- Prepare the final project submission.

## Project Part 2 — Group 21

| Member | Primary responsibility |
|---|---|
| Lujain | Ollama serving, Kubernetes/Argo CD delivery, cost optimization |
| Aya | Tool-calling agent, Part 1 /predict integration, input guardrails |
| Ghadeer | Golden set, evaluation harness, CI quality and regression gate, model selection, evaluation-driven fixes |
| Lama | Tracing, Prometheus/Grafana, drift monitoring, SLO and alerts |

Integration and live demo are shared. Each member must verify their own GitHub commits and demonstrate their actual contribution running.
