# Operations Runbook

## 1. Purpose

This runbook provides operational procedures for monitoring, troubleshooting, maintaining, and recovering the Heart Disease Prediction MLOps system.

It covers the FastAPI application, model artifacts, Docker containers, GitHub Actions, GitHub Container Registry, Kubernetes, and Argo CD.

The procedures assume a Linux or WSL terminal and access to the project repository and local Minikube cluster.

## 2. System Reference

| Component | Configuration |
|---|---|
| Kubernetes context | minikube |
| Application namespace | default |
| Deployment | heart-api |
| Service | heart-api |
| Desired replicas | 2 |
| Container port | 8000 |
| Service port | 80 |
| Argo CD namespace | argocd |
| Argo CD Application | heart-api |
| Git source branch | main |
| GitOps source directory | k8s/ |
| Container registry | ghcr.io/ghadeer-dehayyat/mlops-project |
| Health endpoint | /health |
| Prediction endpoint | /predict |

## 3. Initial Health Assessment

Before investigating an incident, verify the active Kubernetes context:

```bash
kubectl config current-context
```

The expected context is `minikube`.

Check the cluster and application:

```bash
minikube status

kubectl get nodes

kubectl get deployment,rs,pods,svc -l app=heart-api

kubectl get applications -n argocd
```

Expected steady state:

| Indicator | Expected value |
|---|---|
| Node status | Ready |
| Deployment readiness | 2/2 |
| Pod readiness | 1/1 per Pod |
| Pod status | Running |
| Argo CD synchronization | Synced |
| Argo CD health | Healthy |
| Health endpoint | HTTP 200 |
| Model loaded | true |

Unexpected or increasing restart counts should be investigated.

### Inspect Application Logs

```bash
kubectl logs -l app=heart-api --prefix=true --tail=100
```

Follow logs continuously:

```bash
kubectl logs -l app=heart-api \
  --prefix=true \
  --tail=30 \
  -f
```

### Inspect Recent Events

```bash
kubectl get events -n default \
  --sort-by=.lastTimestamp
```

### Check Resource Consumption

```bash
kubectl top nodes

kubectl top pods -l app=heart-api

kubectl top pods -n argocd
```

If the Metrics API is unavailable:

```bash
minikube addons enable metrics-server

kubectl rollout status deployment/metrics-server \
  -n kube-system \
  --timeout=180s
```

Allow time for metrics collection before repeating the commands.

## 4. Incident Severity

| Severity | Description | Example |
|---|---|---|
| P1 - Critical | Application unavailable | All replicas unhealthy |
| P2 - High | Partial degradation or failed delivery | One replica unavailable or failed rollout |
| P3 - Medium | Configuration or operational issue | Persistent GitOps synchronization mismatch |
| P4 - Low | Non-blocking maintenance issue | Documentation inconsistency or dependency warning |

Prioritize restoring application availability, preserving evidence, and maintaining consistency with Git.

## 5. Application Health and Model Loading Failure

### Symptoms

- `/health` returns HTTP 503.
- `model_loaded` is false.
- Pods fail startup or readiness probes.
- Logs report a model loading exception.

### Diagnosis

```bash
kubectl get pods -l app=heart-api

kubectl logs -l app=heart-api --prefix=true --tail=100
```

Select an affected Pod:

```bash
POD=$(kubectl get pods -l app=heart-api \
  -o jsonpath='{.items[0].metadata.name}')

kubectl describe pod "$POD"
```

If the container is running, inspect the model artifacts:

```bash
kubectl exec "$POD" -- ls -lh /app/models/
```

Inspect the configured model path:

```bash
kubectl exec "$POD" -- python -c \
'import os; print(os.getenv("MODEL_PATH", "/app/models/model.joblib"))'
```

### Possible Causes

- Missing or corrupted `model.joblib`.
- Incorrect `MODEL_PATH`.
- Incompatible serialization dependencies.
- Incorrect file permissions.
- Incorrect container image contents.

### Recovery

1. Identify the root cause using application logs.
2. Verify the model artifact and its associated metadata.
3. Correct the application configuration or container build in Git.
4. Submit the correction through a pull request.
5. Allow CI/CD and Argo CD to deploy the corrected image.
6. Verify `/health` and `/predict`.

If the incident affects availability, consider restoring a previously verified image using the GitOps rollback procedure.

### Verified Behavior

A deliberately broken Docker image with an invalid model path was tested. The application returned HTTP 503, the smoke test failed, and the temporary test container was removed.

## 6. API Error Troubleshooting

| HTTP status | Meaning | Recommended action |
|---|---|---|
| 200 | Successful request | No action required |
| 422 | Invalid request | Inspect input fields and validation constraints |
| 503 | Model unavailable | Investigate model loading |
| 500 | Unexpected prediction failure | Inspect application logs |

### Access the API Locally

```bash
kubectl port-forward svc/heart-api 8000:80
```

In another terminal:

```bash
curl -i http://localhost:8000/health
```

For HTTP 422, review the request against the Swagger documentation:

http://localhost:8000/docs

For HTTP 500:

```bash
kubectl logs -l app=heart-api --prefix=true --tail=100
```

Do not expose internal exception details or sensitive patient information in public issue reports.

## 7. Pod Failure and Kubernetes Self-Healing

### Symptoms

- A Pod disappears or terminates unexpectedly.
- Deployment readiness temporarily falls below the desired count.

### Diagnosis

```bash
kubectl get deployment heart-api

kubectl get pods -l app=heart-api -o wide

kubectl get events -n default \
  --sort-by=.lastTimestamp
```

The Deployment controller and ReplicaSet should automatically maintain the desired number of Pods.

### Controlled Recovery Test

Perform this test only in the educational Minikube environment.

```bash
POD=$(kubectl get pods -l app=heart-api \
  -o jsonpath='{.items[0].metadata.name}')

kubectl delete pod "$POD"
```

Monitor replacement:

```bash
kubectl get pods -l app=heart-api -w
```

Verify recovery:

```bash
kubectl rollout status deployment/heart-api \
  --timeout=300s

kubectl get deployment heart-api
```

### Verified Behavior

Deleting an application Pod caused Kubernetes to create a replacement Pod automatically. The Deployment returned to two available replicas.

## 8. ImagePullBackOff and ErrImagePull

### Symptoms

- Pods remain Pending.
- Pod status reports `ImagePullBackOff` or `ErrImagePull`.

### Diagnosis

```bash
kubectl get pods -l app=heart-api
```

Inspect the affected Pod:

```bash
kubectl describe pod <pod-name>
```

Replace `<pod-name>` with the actual Pod name.

Retrieve the deployed image reference:

```bash
IMAGE=$(kubectl get deployment heart-api \
  -o jsonpath='{.spec.template.spec.containers[0].image}')

echo "$IMAGE"
```

Test image availability:

```bash
docker pull "$IMAGE"
```

Check whether the image is present in Minikube:

```bash
minikube image ls
```

### Possible Causes

- Incorrect image tag.
- Image not published to GHCR.
- Registry authentication failure.
- Network connectivity problems.
- Registry service interruption.

### Recovery

1. Confirm the image was published successfully.
2. Inspect the Docker workflow logs.
3. Verify registry access permissions.
4. Correct the image reference in Git if necessary.
5. Allow Argo CD to reconcile the Deployment.

Do not commit registry credentials or authentication tokens to the repository.

## 9. CrashLoopBackOff

### Symptoms

- Containers repeatedly restart.
- Pod status reports `CrashLoopBackOff`.
- Restart counts increase.

### Diagnosis

```bash
kubectl describe pod <pod-name>

kubectl logs <pod-name>

kubectl logs <pod-name> --previous
```

Check the container termination reason, exit code, health probe failures, and resource limits.

### Possible Causes

- Application startup exception.
- Missing dependencies.
- Invalid configuration.
- Repeated liveness probe failures.
- Memory limit exceeded.

### Recovery

Correct the underlying application or configuration issue through Git and redeploy.

Deleting a failing Pod without correcting the cause may only reproduce the same failure.

## 10. Resource Exhaustion

### Configured Resources

| Resource | Request per Pod | Limit per Pod |
|---|---:|---:|
| CPU | 100m | 500m |
| Memory | 256Mi | 512Mi |

### Symptoms

- `OOMKilled` container termination.
- Pending Pods with insufficient resource events.
- Slow responses.
- CPU throttling.

### Diagnosis

```bash
kubectl top nodes

kubectl top pods -l app=heart-api

kubectl top pods -n argocd

kubectl describe nodes

kubectl describe pod <pod-name>
```

Check host resources:

```bash
free -h

docker stats --no-stream
```

### Recovery

- Stop unnecessary local development containers.
- Investigate abnormal application memory consumption.
- Review CPU and memory requests and limits.
- Increase Minikube resources if the host has sufficient capacity.
- Commit justified resource configuration changes to Git.

Resource limits should be adjusted using measurements rather than arbitrary increases.

The current configuration was validated under light or idle workloads. Production capacity requires additional load testing.

## 11. CI/CD Pipeline Failure

GitHub Actions:

https://github.com/ghadeer-dehayyat/mlops-project/actions

### Failure Investigation

| Failed stage | Recommended action |
|---|---|
| FastAPI Tests | Inspect failing tests and reproduce locally |
| Docker Build | Inspect Dockerfile and dependency installation |
| Smoke Test | Check model loading and prediction behavior |
| Trivy Scan | Review vulnerability details and available fixes |
| GHCR Push | Check registry permissions and authentication |
| Manifest Update | Inspect Git permissions, image references, and branch protection |

### Reproduce API Tests

```bash
python -m pytest -v
```

### Reproduce Container Build

```bash
docker build --pull -t heart-api:debug .
```

### Reproduce Container Smoke Test

```bash
bash scripts/smoke_test.sh heart-api:debug 8001
```

Do not bypass failed checks simply to publish an image.

A failed delivery pipeline should not replace the currently deployed healthy image.

## 12. Security Scan Failure

The Docker workflow uses Trivy to block publication when fixable HIGH or CRITICAL vulnerabilities are detected.

### Reproduce the Scan Locally

```bash
docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v trivy-cache:/root/.cache/ \
  aquasec/trivy:latest image \
  --severity HIGH,CRITICAL \
  --ignore-unfixed \
  --exit-code 1 \
  heart-api:debug
```

### Recovery

1. Identify the affected package and vulnerability.
2. Check whether a fixed package version is available.
3. Update the affected dependency or base image.
4. Rebuild the image.
5. Repeat the security scan and smoke test.
6. Submit the correction through Git.

For potentially stale base images or cached package layers:

```bash
docker build --pull --no-cache \
  -t heart-api:debug .
```

### Verified Behavior

A local Trivy scan previously detected fixable HIGH-severity Debian package vulnerabilities.

A fresh rebuild using `--pull --no-cache` installed updated packages. The subsequent Trivy scan and smoke test passed.

The configured policy ignores vulnerabilities without available fixes. A passing scan therefore does not establish that the image contains no vulnerabilities.

## 13. Model Promotion Gate Failure

### Default Gate Configuration

| Criterion | Requirement |
|---|---:|
| Accuracy | >= 0.80 |
| F1 | >= 0.80 |
| Recall | >= 0.80 |
| p95 prediction latency | <= 50 ms |
| Model size | <= 500 KB |

Normal promotion also requires improvement over the current champion's F1 score.

### Symptoms

- Training exits with code 1.
- MLflow records a failed promotion gate.
- Candidate model is not promoted.

### Diagnosis

Inspect the training output and MLflow experiment:

- Experiment: `heart-disease-risk`
- Registered model: `heart-disease-classifier`
- Champion alias: `champion`

Review:

- Evaluation metrics.
- Gate failure reasons.
- Model size and prediction latency.
- Dataset hash.
- Existing champion metrics.

### Controlled Failure Test

With an isolated MLflow tracking environment running:

```bash
sha256sum models/model.joblib models/metrics.json

MIN_F1=0.99 python -m training.train

echo "Training exit code: $?"

sha256sum models/model.joblib models/metrics.json
```

The command is expected to fail the gate for the previously evaluated candidates. Confirm the actual result and compare artifact hashes.

### Recovery

Do not lower evaluation thresholds simply to force promotion.

Investigate data quality, preprocessing, model performance, or resource constraints.

Keep the existing champion when the candidate fails the gate or does not provide the required improvement.

### Verified Behavior

A forced gate failure returned exit code 1 without changing the committed serving artifacts during integration testing.

Training and model promotion are currently separate from the automated application delivery pipeline.

## 14. Argo CD Synchronization Failure

### Symptoms

- Application status remains `OutOfSync`.
- Synchronization operation fails.
- Desired and actual image references differ.

### Diagnosis

```bash
kubectl get applications -n argocd

kubectl describe application heart-api -n argocd
```

Inspect the latest synchronization result:

```bash
kubectl get application heart-api -n argocd \
  -o jsonpath='{.status.operationState.phase}{"\n"}{.status.operationState.message}{"\n"}'
```

Compare the desired and actual image references:

```bash
git fetch origin main

echo "===== Desired State ====="

git show origin/main:k8s/deployment.yaml | grep 'image:'

echo "===== Actual State ====="

kubectl get deployment heart-api \
  -o jsonpath='{.spec.template.spec.containers[0].image}'

echo
```

Inspect Argo CD logs:

```bash
kubectl logs -n argocd \
  deployment/argocd-repo-server --tail=100

kubectl logs -n argocd \
  statefulset/argocd-application-controller --tail=100
```

### Possible Causes

- Repository connectivity failure.
- Invalid Kubernetes manifests.
- Registry or image availability problems.
- Kubernetes resource constraints.
- Disabled synchronization policy.

### Recovery

Correct the desired configuration in Git and allow Argo CD to retry reconciliation.

Do not repeatedly apply managed Kubernetes manifests manually while automated GitOps synchronization is active.

## 15. GitOps Configuration Drift

The application uses:

```yaml
syncPolicy:
  automated:
    enabled: true
    prune: false
    selfHeal: true
```

Argo CD restores managed resource configuration when it differs from the desired state in Git.

### Controlled Drift Test

Only perform this test in the local educational environment.

Start monitoring:

```bash
kubectl get deployment heart-api -w
```

In another terminal:

```bash
kubectl scale deployment heart-api --replicas=3
```

Do not manually restore the replica count during the test.

Inspect the events:

```bash
kubectl get events -n default \
  --field-selector involvedObject.name=heart-api \
  --sort-by=.lastTimestamp
```

Verify synchronization:

```bash
kubectl get application heart-api -n argocd \
  -o jsonpath='{.status.operationState.phase}{"\n"}{.status.operationState.operation.initiatedBy}{"\n"}'
```

### Verified Behavior

The replica count was manually increased from two to three.

Argo CD restored the desired count of two replicas automatically.

The Kubernetes event timestamps showed approximately one second between the scale-up and scale-down events.

The application returned to:

- Synced.
- Healthy.
- Two available replicas.

This observed correction interval is not a guaranteed recovery-time objective.

## 16. Rolling Update Failure

### Symptoms

- New Pods do not become ready.
- Deployment rollout exceeds its expected duration.
- Application health becomes degraded.

### Diagnosis

```bash
kubectl rollout status deployment/heart-api \
  --timeout=300s

kubectl rollout history deployment/heart-api

kubectl get rs -l app=heart-api

kubectl get pods -l app=heart-api
```

Inspect the new Pods using `kubectl describe pod` and `kubectl logs`.

The configured rolling update strategy uses:

- `maxSurge: 1`
- `maxUnavailable: 0`

This allows an additional Pod during an update and requires the desired number of available replicas to be maintained during normal rollout behavior.

If the new Pods fail readiness checks, investigate before attempting another deployment.

## 17. Rollback Procedures

### 17.1 Standalone Kubernetes Rollback

Use this procedure only when the Deployment is not actively managed by Argo CD automated reconciliation.

```bash
kubectl rollout history deployment/heart-api

kubectl rollout undo deployment/heart-api

kubectl rollout status deployment/heart-api \
  --timeout=300s
```

Verify the image reference and application health.

This procedure was successfully tested before GitOps management was enabled.

### 17.2 GitOps Rollback

When Argo CD self-healing is active, a manual Kubernetes rollback can be overwritten by reconciliation.

The preferred recovery mechanism is to restore a previously verified image reference in Git.

Coordinate the rollback with the team before proceeding.

1. Identify the last known healthy image tag.
2. Confirm the image remains available in GHCR.
3. Review the current CI/CD workflow behavior.
4. Temporarily suspend the automatic manifest-update mechanism and allow any active delivery jobs to finish.
5. Create a rollback branch from the latest `main`.
6. Restore the verified image reference in `k8s/deployment.yaml`.
7. Review and merge the rollback pull request.
8. Allow Argo CD to synchronize the restored desired state.
9. Verify both replicas and the prediction endpoint.
10. Re-enable normal delivery automation after resolving the underlying incident.

Inspect previous manifest changes:

```bash
git log --oneline -- k8s/deployment.yaml
```

Inspect a previously verified manifest:

```bash
git show <known-good-commit>:k8s/deployment.yaml
```

The automatic manifest-update workflow must be considered because a new main-branch build may otherwise replace the rollback image tag.

The GitOps rollback procedure is a recommended operational process. It has not yet been exercised end-to-end in the current automated configuration.

## 18. Post-Recovery Verification

After any deployment or incident recovery:

```bash
kubectl get deployment heart-api

kubectl get pods -l app=heart-api

kubectl get applications -n argocd
```

Verify model loading and prediction independently on each running replica:

```bash
for POD in $(kubectl get pods -l app=heart-api -o name); do
  echo "===== $POD ====="

  kubectl exec "$POD" -- python -c '
import urllib.request
import json

base = "http://127.0.0.1:8000"

health = json.load(
    urllib.request.urlopen(base + "/health", timeout=10)
)

assert health["model_loaded"] is True
print("Health: PASS")

payload = {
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
}

request = urllib.request.Request(
    base + "/predict",
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json"}
)

result = json.load(
    urllib.request.urlopen(request, timeout=10)
)

assert result["prediction"] in (0, 1)
assert "result" in result

print("Prediction: PASS", result)
' || exit 1
done
```

For the currently verified Logistic Regression champion, the example payload previously returned prediction `1`.

A future approved model may produce a different valid prediction.

## 19. Model Lineage Investigation

Inspect the deployed image and container image identifiers:

```bash
kubectl get pods -l app=heart-api \
  -o custom-columns='NAME:.metadata.name,IMAGE:.spec.containers[0].image,IMAGE_ID:.status.containerStatuses[0].imageID'
```

Inspect `/health` for:

- Model type.
- Model version.
- MLflow run ID.
- Dataset SHA-256.
- Recorded evaluation metrics.

Compare the current dataset hash:

```bash
sha256sum data/heart.csv
```

Review the committed model metadata:

```bash
cat models/metrics.json
```

If metadata differs from the training report, investigate the original training artifacts and dataset version before changing the recorded identifiers.

Do not manually replace a dataset hash simply to make documentation values match.

## 20. Cluster Shutdown and Restart

### Stop the Local Environment

Stop active port-forwarding sessions using Ctrl+C.

```bash
minikube stop
```

This stops the local cluster without intentionally deleting its stored configuration.

### Restart the Environment

Ensure Docker is running.

```bash
minikube start

kubectl config current-context

kubectl get nodes

kubectl get pods -A

kubectl get applications -n argocd
```

Wait for application and Argo CD components to become healthy.

Re-establish port forwarding when required.

Avoid using `minikube delete` unless permanent removal of the local cluster is intended.

## 21. Incident Record Template

| Field | Details |
|---|---|
| Incident ID | |
| Date and time | |
| Severity | |
| Affected component | |
| Symptoms | |
| Source commit SHA | |
| Deployed image tag | |
| Model version | |
| Root cause | |
| Recovery action | |
| Verification results | |
| Follow-up improvements | |

Preserve relevant logs and event timestamps before they expire or are overwritten.

## 22. Operational Limitations

- The deployment runs on a single-node Minikube cluster.
- Continuous availability under sustained request traffic has not been established.
- Resource measurements were collected under light or idle workloads.
- Automated resource pruning is disabled.
- Automated model retraining is not integrated into the delivery workflows.
- The GitOps rollback procedure requires coordination with automatic image-tag updates.
- The application does not currently provide a complete production monitoring and alerting stack.
- The current dataset hash matches the serving metadata. Future discrepancies must be investigated before modifying recorded identifiers.

## 23. Related Documentation

- [README.md](README.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [MODEL_SELECTION.md](MODEL_SELECTION.md)
- [COST.md](COST.md)

## Disclaimer

This runbook supports an educational MLOps environment. The application is not a clinically validated diagnostic system.

## 24. Observed Incident: ApplicationSet Controller Failure

**Date:** December 11, 2026

### Symptoms

- ApplicationSet Controller experienced 27 container restarts.
- The container entered CrashLoopBackOff with exit code 1.
- Controller startup failed after a 120-second cache synchronization timeout.

### Root Cause

The ApplicationSet Custom Resource Definition
(applicationsets.argoproj.io) was missing from the cluster.

The controller could not discover the ApplicationSet resource
in the argoproj.io/v1alpha1 API group.

### Resolution

1. Inspected container termination status and previous logs.
2. Confirmed that the ApplicationSet CRD was missing.
3. Installed the missing CRD using the matching Argo CD version.
4. Restarted only the affected ApplicationSet Controller.
5. Verified CRD registration and successful controller startup.

### Recovery Evidence

- All seven Argo CD components were Running and Ready.
- The replacement controller started ten workers successfully.
- No restarts were observed during the initial 159-second
  post-recovery observation.
- Heart API remained Synced and Healthy.
- Both application replicas remained Ready.
- Both replicas passed subsequent health and prediction tests.

### Lessons Learned

- A Running container does not necessarily indicate sustained stability.
- Inspect previous container logs when investigating repeated restarts.
- Verify required CRDs when troubleshooting Kubernetes controllers.
- Prefer targeted recovery over restarting the entire platform.
- The original reason for the missing CRD was not established.
- Longer-term controller stability requires continued observation.

