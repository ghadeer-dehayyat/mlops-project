# System Architecture

## 1. Overview

The Heart Disease Prediction project is an educational MLOps system that integrates machine learning development, model evaluation, REST API serving, containerization, continuous integration, and GitOps-based Kubernetes deployment.

The architecture separates model development from application delivery and inference. This separation allows each component to evolve independently while maintaining traceability between the deployed application, source code, and model artifacts.

## 2. High-Level Architecture

```mermaid
flowchart TB
    subgraph ML["1. Model Development"]
        DATA["UCI Cleveland Dataset"]
        PREP["Preprocessing Pipeline"]
        TRAIN["Candidate Model Training"]
        TRACK["MLflow Experiment Tracking"]
        SELECT["Candidate Selection"]
        GATE{"Promotion Gate"}
        REG["MLflow Champion Registry"]
        ART["model.joblib + metrics.json"]
        KEEP["Retain Existing Champion"]

        DATA --> PREP --> TRAIN
        TRAIN --> TRACK
        TRAIN --> SELECT --> GATE
        GATE -->|Promotion approved| REG
        GATE -->|Rejected or not improved| KEEP
        REG --> ART
    end

    subgraph CI["2. Continuous Integration and Delivery"]
        GIT["GitHub Repository"]
        TEST["FastAPI Tests"]
        BUILD["Multi-stage Docker Build"]
        SMOKE["Container Smoke Test"]
        SCAN["Trivy Security Scan"]
        GHCR["GitHub Container Registry"]
        UPDATE["Update Kubernetes Image Tag"]

        GIT --> TEST --> BUILD --> SMOKE --> SCAN
        SCAN -->|Approved main build| GHCR
        GHCR --> UPDATE
    end

    ART -->|Commit approved artifacts| GIT

    subgraph GITOPS["3. GitOps Control Plane"]
        MANIFEST["Git Desired State - k8s/"]
        ARGO["Argo CD"]
        KAPI["Kubernetes API"]

        MANIFEST --> ARGO
        ARGO -->|Automatic reconciliation| KAPI
    end

    UPDATE --> MANIFEST

    subgraph K8S["4. Minikube Runtime"]
        DEP["Deployment: heart-api"]
        RS["ReplicaSet"]
        SVC["ClusterIP Service: port 80"]
        CLIENT["In-cluster Client"]
        P1["Pod 1: FastAPI + Model"]
        P2["Pod 2: FastAPI + Model"]

        DEP --> RS
        RS --> P1
        RS --> P2
        CLIENT --> SVC
        SVC --> P1
        SVC --> P2
    end

    KAPI --> DEP
    KAPI --> SVC
    GHCR -.->|Container image| P1
    GHCR -.->|Container image| P2
```

The model training workflow is executed separately from the current GitHub Actions delivery pipeline. Approved model artifacts are committed to the repository and packaged into the serving image.

## 3. Model Development Architecture

The system uses the UCI Cleveland heart disease dataset, containing 303 records and 13 input features.

The training pipeline uses a stratified 80/20 train-test split with a fixed random seed. Candidate models share a preprocessing pipeline that performs missing-value imputation, numerical feature scaling, and categorical feature encoding.

Three candidate classifiers are evaluated:

- Logistic Regression
- Random Forest
- Gradient Boosting

Candidate selection prioritizes five-fold cross-validation F1 on the training set, subject to latency and model-size constraints.

MLflow records model parameters, evaluation metrics, dataset hashes, model signatures, slice-level metrics, and serialized model artifacts.

### Promotion Gate

| Criterion | Default threshold |
|---|---:|
| Accuracy | >= 0.80 |
| F1 score | >= 0.80 |
| Recall | >= 0.80 |
| p95 single-row prediction latency | <= 50 ms |
| Serialized model size | <= 500 KB |
| F1 improvement | Strictly greater than champion F1 plus MIN_IMPROVEMENT |

A candidate that fails the gate is rejected. A candidate that passes the gate but does not improve on the existing champion normally leaves the current champion unchanged.

The bootstrap option allows initial registration when a registry champion is unavailable, provided the quality and resource gates pass.

An approved model is registered in MLflow under the `heart-disease-classifier` registered model with the `champion` alias.

The promoted pipeline and its metadata are exported to:

- `models/model.joblib`
- `models/metrics.json`

### Current Champion

The committed serving metadata identifies Logistic Regression as model version 1.

| Metric | Value |
|---|---:|
| Accuracy | 0.8689 |
| Precision | 0.8125 |
| Recall | 0.9286 |
| F1 score | 0.8667 |
| ROC-AUC | 0.9578 |

These are recorded offline evaluation metrics, not live production monitoring results.

## 4. Application Serving Architecture

The inference service is implemented using FastAPI, Pydantic, pandas, and Scikit-learn.

```mermaid
flowchart LR
    CLIENT["API Client"]
    VALID["Pydantic Validation"]
    FRAME["Feature DataFrame"]
    PIPE["Serialized sklearn Pipeline"]
    RESULT["JSON Prediction"]
    INVALID["HTTP 422"]

    CLIENT -->|POST /predict| VALID
    VALID -->|Valid| FRAME
    VALID -->|Invalid| INVALID
    FRAME --> PIPE --> RESULT
    RESULT --> CLIENT
```

During application startup, the FastAPI lifespan handler loads the serialized model and its metadata from the container filesystem.

The prediction endpoint validates the request, constructs a DataFrame with the expected feature names, executes the complete preprocessing and classification pipeline, and returns a JSON prediction.

### API Endpoints

| Endpoint | Purpose |
|---|---|
| GET /health | Reports model availability and stored metadata |
| POST /predict | Validates input and returns a prediction |
| GET /docs | Interactive Swagger API documentation |

The API returns HTTP 422 for invalid requests, HTTP 503 when the model is unavailable, and HTTP 500 for unexpected prediction errors.

The serving application does not require a live connection to the MLflow server because the model artifacts are included in the container image.

## 5. Container Architecture

The application uses a multi-stage Docker build based on Python 3.12 Slim.

The builder stage installs dependencies into a virtual environment. The runtime stage copies the environment, application source code, and model artifacts.

Security and operational features include:

- Numeric non-root user and group with UID/GID 999.
- Debian package security updates during image construction.
- Exclusion of unnecessary project files through `.dockerignore`.
- Docker health checks against the `/health` endpoint.
- Trivy vulnerability scanning before image publication.

The application runs using Uvicorn on port 8000.

## 6. CI/CD Architecture

The delivery pipeline is implemented using two GitHub Actions workflows.

### Pull Request Validation

Pull requests targeting `main` trigger automated API tests, Docker image construction, container smoke testing, and vulnerability scanning.

Pull request builds do not publish images or modify deployment manifests.

### Main Branch Delivery

After the FastAPI Tests workflow succeeds for a push to `main`, the Docker workflow builds the tested commit, executes a smoke test, and performs a Trivy scan.

The security scan blocks publication when fixable HIGH or CRITICAL vulnerabilities are detected under the configured scan policy.

Approved images are published to GitHub Container Registry using the full Git commit SHA as the image tag.

For eligible current builds, the workflow also updates the `latest` tag and writes the new commit-tagged image into `k8s/deployment.yaml`.

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant Git as GitHub
    participant CI as GitHub Actions
    participant Registry as GHCR
    participant Argo as Argo CD
    participant K8s as Kubernetes

    Dev->>Git: Merge approved pull request
    Git->>CI: Run FastAPI tests
    CI->>CI: Build, smoke test and security scan
    CI->>Registry: Publish SHA-tagged image
    CI->>Git: Commit updated deployment manifest
    Argo->>Git: Read desired state
    Argo->>K8s: Automatically synchronize resources
    K8s->>Registry: Retrieve image if required
    K8s->>K8s: Perform rolling update
    K8s-->>Argo: Report resource health
```

The workflow supports a deployment pull request fallback when direct manifest updates are rejected by branch protection. The direct-push path has been verified; the fallback path has not been exercised.

## 7. Kubernetes Architecture

The application is deployed to a single-node Minikube cluster using the Docker driver.

### Deployment

| Configuration | Value |
|---|---|
| Deployment name | heart-api |
| Namespace | default |
| Desired replicas | 2 |
| Container port | 8000 |
| Update strategy | RollingUpdate |
| maxSurge | 1 |
| maxUnavailable | 0 |
| Revision history limit | 3 |
| Image pull policy | IfNotPresent |

The Deployment controller manages ReplicaSets, which maintain the desired number of application Pods.

### Service

The `heart-api` ClusterIP Service selects application Pods using the `app: heart-api` label.

It exposes port 80 internally and forwards traffic to the named HTTP container port, 8000.

For local development and verification, the application can be accessed using:

```bash
kubectl port-forward svc/heart-api 8000:80
```

Port forwarding establishes a local tunnel to a selected backing Pod. It is a development access mechanism rather than an external production load balancer.

### Resource Management

| Resource | Request per Pod | Limit per Pod |
|---|---:|---:|
| CPU | 100m | 500m |
| Memory | 256Mi | 512Mi |

### Health Probes

| Probe | Endpoint | Purpose |
|---|---|---|
| Startup | /health | Allows time for model initialization |
| Readiness | /health | Determines eligibility for Service traffic |
| Liveness | /health | Detects unhealthy containers requiring restart |

### Kubernetes Security

The deployment enforces:

- Non-root execution.
- UID and GID 999.
- RuntimeDefault seccomp profile.
- Disabled privilege escalation.
- Removal of all Linux capabilities.

## 8. GitOps Architecture

Argo CD continuously compares the desired Kubernetes configuration stored in Git with the actual cluster state.

| Setting | Value |
|---|---|
| Application | heart-api |
| Argo CD namespace | argocd |
| Source branch | main |
| Source directory | k8s/ |
| Destination namespace | default |
| Automatic synchronization | Enabled |
| Self-healing | Enabled |
| Automatic pruning | Disabled |

The Argo CD Application definition is stored in `gitops/application.yaml` and is applied during initial environment setup.

Subsequent application deployments are reconciled from the manifests in `k8s/`.

Automatic self-healing restores unauthorized or accidental changes to managed resources. Automatic pruning is disabled to reduce the risk of unintended resource deletion.

## 9. Model and Deployment Lineage

The system supports traceability across application delivery and model development.

```mermaid
flowchart LR
    COMMIT["Source Commit SHA"]
    IMAGE["GHCR Image Tag"]
    MANIFEST["Deployment Manifest"]
    POD["Running Pod"]
    META["Model Metadata"]
    RUN["MLflow Run ID"]
    DATA["Dataset SHA-256"]

    COMMIT --> IMAGE --> MANIFEST --> POD
    POD --> META
    META --> RUN
    META --> DATA
```

The image tag identifies the source commit used for the container build. The `/health` endpoint exposes the stored model version, MLflow run ID, evaluation metrics, and dataset hash.

These identifiers support investigation and reproducibility, although the metadata alone does not prove that the original MLflow run remains accessible.

## 10. Verified Reliability and Deployment Results

The following behaviors were verified in the local Minikube environment:

| Test | Observed result |
|---|---|
| Pod deletion | Kubernetes created a replacement Pod |
| Manual scaling | Deployment scaled from two to three replicas and back |
| Rolling update | New Pods became ready before old Pods were removed |
| Kubernetes rollback | Previous application image restored |
| GHCR integration | Published container image successfully deployed |
| GitOps synchronization | Desired and actual image tags matched |
| GitOps self-healing | Manual scaling from two to three replicas was automatically corrected |
| API verification | Both replicas passed health and prediction tests after GitOps synchronization |
| End-to-end delivery | PR #6 triggered automatic image publication, manifest update, and Kubernetes reconciliation |

### End-to-End Deployment Evidence

Verified on December 11, 2026:

- Source merge commit: `063ac9707bec0d594523e0c27066de94e34d02b5`
- FastAPI Tests workflow: #25
- Docker Build, Scan & Push workflow: #7
- Automated manifest commit: `4bc4f73`
- Kubernetes ReplicaSet: `heart-api-5995cc8f9f`
- Argo CD synchronization: Succeeded, automatically initiated
- Application status: Synced and Healthy
- Available replicas: 2/2
- Container restarts: 0

The image tag in Git exactly matched the image tag in the running Deployment.

## 11. Architectural Limitations

- The single-node Minikube cluster does not provide node-level high availability.
- Rolling updates maintained the required available replica count during observed tests, but continuous request testing was not performed to establish zero downtime.
- Resource measurements were collected under light or idle workloads rather than sustained production traffic.
- Model retraining and promotion are not currently triggered automatically by the delivery workflows.
- The same health endpoint is used for startup, readiness, and liveness probes.
- The dataset is small and the model is not clinically validated.
- The current dataset SHA-256 matches the serving metadata. The original MLflow run has not been independently revalidated.
- Automatic pruning is disabled, so resource deletion requires deliberate management.

## 12. Related Documentation

- `README.md`: Project setup and usage.
- `MODEL_SELECTION.md`: Model selection rationale.
- `docs/model_comparison.md`: Candidate evaluation results.
- `RUNBOOK.md`: Operational procedures and incident recovery.
- `COST.md`: Resource usage and deployment cost analysis.


## 13. Project Part 2 — LLM agent and operations

The deployed API also serves `POST /agent`. It uses Ollama (`heart-llm`, derived from Qwen2.5 3B) as a tool-calling LLM, not a RAG pipeline. The Part 1 prediction endpoint remains the source of the binary classifier result.

```mermaid
flowchart LR
    U["User / synthetic request"] --> A["FastAPI /agent"]
    A --> G["Bilingual input guardrails"]
    G --> O["Ollama: heart-llm"]
    O --> T["Validated tool selection"]
    T --> P["POST /predict: Part 1 model.joblib"]
    P --> R["Grounded bilingual response"]
    G --> I["Educational question: remove isolated PII"]
    I --> O
    O --> S["Output checks / retry / labelled reference"]
    S --> R
    R --> U
    A -.-> M["Prometheus metrics: traffic, errors, latency, saturation, tokens, drift"]
    O -.-> J["Jaeger: LLM and tool spans"]
    M --> F["Grafana + Prometheus SLO alerts"]
    D["Versioned 32-case golden set"] --> E["Evaluation in GitHub Actions"]
    E --> Q{"LLM quality gate"}
    Q -->|Pass on main| B["Docker build / smoke / Trivy"]
    Q -->|Fail| H["Block image publication"]
    B --> C["GHCR + Git image update"]
    C --> AR["Argo CD"]
    AR --> K["Minikube API + Ollama + monitoring"]
```

**Request flow:** input length, injection and privacy are checked first. For an explicit prediction all 13 labelled measurements are validated before the LLM selects the tool; only those exact verified values reach `/predict`. The answer is formatted from the actual binary tool response, not a second invented LLM prediction. Educational requests use a bounded-output-guarded inference path without prediction. If two generated attempts fail, a transparent application-authored reference can explain a recognized ML concept; other topics fail safely. There is no retrieval step.

**Change flow:** a PR runs automated tests and the golden set. The CI checks real Ollama requests, actual in-process Part 1 predictions and critical guardrails. Successful main-branch CI enables the Docker delivery workflow and GitOps reconciliation. A failed gate stops automatic delivery. GitHub required status checks must additionally be enabled to prohibit a failing merge.

**GitOps applications:** `gitops/application.yaml` (heart API), `gitops/ollama-application.yaml` (Ollama and model pull), and `gitops/monitoring-application.yaml` (Prometheus, Grafana and Jaeger) target main for the integrated release. Apply the Ollama application manifest after integration so Argo CD no longer follows a contributor branch. The cluster deployment must still be verified on the actual demo laptop.

See [evaluation and gate](docs/LLM_EVALUATION.md), [model comparison](docs/LLM_MODEL_SELECTION.md), [observability](docs/OBSERVABILITY.md), [cost](COST.md), and [demo plan](docs/PART2_DEMO.md). Use synthetic requests only: tool spans currently record measurements and prediction results, and the system is educational, not approved for actual patient data.

## Disclaimer

This system is intended for educational purposes only. It is not a clinically validated diagnostic system and must not be used as a substitute for professional medical assessment.
