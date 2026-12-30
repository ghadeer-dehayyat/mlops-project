# Infrastructure Cost and Resource Analysis

## 1. Overview

This document evaluates the infrastructure requirements, measured resource consumption, operational costs, scalability, and cost optimization opportunities of the Heart Disease Prediction MLOps system.

The project is deployed locally using Minikube and open-source technologies to minimize infrastructure expenses while demonstrating an automated MLOps delivery architecture.

The analysis distinguishes observed measurements from hypothetical cloud deployment estimates.

## 2. Infrastructure Inventory

| Component | Technology | Deployment |
|---|---|---|
| Development environment | WSL2 Ubuntu | Local machine |
| Container engine | Docker | Local machine |
| Container orchestration | Kubernetes / Minikube | Single-node cluster |
| Application serving | FastAPI / Uvicorn | Two replicas |
| Machine learning | Scikit-learn | Local training and container inference |
| Experiment tracking | MLflow | Local tracking server |
| CI/CD | GitHub Actions | Hosted runners |
| Container registry | GHCR | Hosted registry |
| Security scanning | Trivy | Local and CI execution |
| GitOps | Argo CD | Local Kubernetes cluster |
| Resource monitoring | Metrics Server | Local Kubernetes cluster |

## 3. Local Infrastructure Configuration

The Minikube cluster was configured using:

```bash
minikube start \
  --driver=docker \
  --cpus=2 \
  --memory=3072 \
  --nodes=1
```

| Resource | Allocation |
|---|---:|
| Kubernetes nodes | 1 |
| CPU | 2 vCPUs |
| Memory | 3 GiB |
| Application replicas | 2 |
| Container runtime | containerd |
| Minikube driver | Docker |

The cluster runs on existing development hardware rather than rented cloud infrastructure.

This configuration avoids direct cloud compute charges during local development but still consumes electricity, storage, network bandwidth, and hardware resources.

## 4. Kubernetes Resource Allocation

The application Deployment defines explicit CPU and memory requests and limits.

| Resource | Request per Pod | Limit per Pod |
|---|---:|---:|
| CPU | 100m | 500m |
| Memory | 256Mi | 512Mi |

### Total Application Allocation

| Resource | Two replicas |
|---|---:|
| CPU requests | 200m |
| CPU limits | 1000m |
| Memory requests | 512Mi |
| Memory limits | 1024Mi |

Resource requests influence Kubernetes scheduling decisions. Resource limits constrain container consumption.

The configured requests represent approximately 10% of the nominal Minikube CPU allocation and 16.7% of its nominal memory allocation.

These percentages exclude Kubernetes system components and other workloads.

## 5. Measured Application Resource Consumption

Resource measurements were collected using Kubernetes Metrics Server:

```bash
kubectl top pods -l app=heart-api
```

Observed measurements during integration testing:

| Component | CPU usage | Memory usage |
|---|---:|---:|
| API Pod 1 | 1–4m | 141Mi |
| API Pod 2 | 1–4m | 145Mi |
| Total | 2–8m | 286Mi |

These measurements were collected under idle or light workloads.

### Memory Utilization

| Metric | Pod 1 | Pod 2 |
|---|---:|---:|
| Observed memory | 141Mi | 145Mi |
| Memory request | 256Mi | 256Mi |
| Memory limit | 512Mi | 512Mi |
| Usage relative to request | 55.1% | 56.6% |
| Usage relative to limit | 27.5% | 28.3% |

The observed application memory consumption remained below both the configured requests and limits.

The current configuration provides resource headroom for model initialization and request processing. However, sustained load testing is required before reducing resource allocations or estimating maximum serving capacity.

## 6. Argo CD Resource Overhead

Argo CD introduces additional infrastructure components to support automated GitOps synchronization and configuration drift recovery.

The installed components include:

- Application Controller.
- ApplicationSet Controller.
- Repository Server.
- API Server.
- Redis.
- Dex.
- Notifications Controller.

### Observed Component Consumption

| Component | CPU | Memory |
|---|---:|---:|
| Application Controller | 2m | 27Mi |
| ApplicationSet Controller | 7m | 26Mi |
| Dex | 2m | 45Mi |
| Notifications Controller | 3m | 23Mi |
| Redis | 3m | 5Mi |
| Repository Server | 3m | 23Mi |
| API Server | 3m | 41Mi |
| Total | 23m | 190Mi |

Measurements were collected using:

```bash
kubectl top pods -n argocd
```

### Minikube Node Container Memory

| Measurement | Memory usage | Percentage of 3 GiB allocation |
|---|---:|---:|
| Before Argo CD installation | 1.077 GiB | 35.9% |
| After Argo CD installation | 1.669 GiB | 55.6% |
| Observed difference | Approximately 606 MiB | 19.7 percentage points |

The node container measurements include Kubernetes system services, application containers, container runtime activity, and other memory consumption.

Therefore, the difference between the two measurements must not be interpreted as the exclusive memory consumption of Argo CD.

### Cost-Benefit Analysis

Argo CD increases infrastructure resource consumption but provides operational benefits:

- Automated application synchronization.
- Configuration drift detection.
- Automatic self-healing.
- Reduced manual deployment effort.
- Improved deployment consistency.
- Git-based desired-state traceability.

For this project, the additional resource consumption is justified by the automation and reliability capabilities demonstrated during integration testing.

## 7. Model Efficiency

Three machine learning candidates were evaluated during model development.

| Model | Cross-validation F1 | Test F1 |
|---|---:|---:|
| Logistic Regression | 0.801 | 0.867 |
| Random Forest | 0.779 | 0.900 |
| Gradient Boosting | 0.776 | 0.881 |

The selected Logistic Regression model provides a favorable balance between predictive performance, serialized model size, and inference latency.

The promotion gate includes resource constraints:

| Constraint | Maximum allowed |
|---|---:|
| Serialized model size | 500 KB |
| p95 prediction latency | 50 ms |

During integration testing, Logistic Regression had an approximate serialized size of 5 KB, while Random Forest exceeded the 500 KB model-size budget.

Selecting a compact model can reduce:

- Model artifact storage.
- Model loading overhead.
- Inference computation requirements.
- Memory requirements.
- Model distribution overhead.

However, model size is only one contributor to total container size and runtime memory consumption.

The complete serving environment also includes Python, application dependencies, preprocessing libraries, and operating system packages.

## 8. Container Image Storage

The application uses a multi-stage Docker build based on Python 3.12 Slim.

A previously published GHCR image was inspected during integration testing.

| Metric | Observed value |
|---|---:|
| Image size in bytes | 1,362,921,442 |
| Approximate decimal size | 1.36 GB |
| Approximate binary size | 1.27 GiB |
| Runtime user | UID/GID 999 |

The image size represents the locally reported image size and does not necessarily equal compressed registry transfer size or billable registry storage.

Docker layers may also be shared between image versions.

### Current Optimization Measures

- Multi-stage Docker build.
- Slim Python base image.
- Removal of pip from the copied runtime virtual environment.
- Exclusion of unnecessary project files using `.dockerignore`.
- Removal of package manager lists.
- Compact serialized champion model.

### Future Optimization Opportunities

The current requirements file includes dependencies used for training, experiment tracking, and testing.

Separating runtime, training, and development dependencies could reduce the serving image size.

A possible future structure is:

```text
requirements-runtime.txt
requirements-training.txt
requirements-dev.txt
```

The serving image would install only the dependencies necessary for inference.

Potential benefits include:

- Smaller container images.
- Reduced image transfer time.
- Lower registry storage requirements.
- Faster deployment initialization.
- Reduced dependency-related security exposure.

This optimization has not yet been implemented or benchmarked.

## 9. CI/CD Resource Consumption

The GitHub Actions pipeline performs automated testing, Docker image construction, container smoke testing, vulnerability scanning, image publication, and manifest updates.

Observed workflow durations during integration testing included:

| Workflow | Observed duration |
|---|---:|
| FastAPI Tests | Approximately 55–59 seconds |
| Docker Build, Scan & Push | Approximately 2 minutes 36 seconds |

Actual workflow durations vary depending on dependency installation, image caching, runner availability, vulnerability database updates, and network performance.

Pull request validation and main-branch delivery both consume CI resources.

The manifest update job is restricted to eligible main-branch delivery runs, preventing unnecessary publication during pull request validation.

### CI/CD Cost Considerations

GitHub Actions charges and included usage depend on repository visibility, account plan, runner type, and applicable service policies.

Actual billing information was not collected for this project.

No claim is made that hosted CI/CD usage is universally free.

### Optimization Opportunities

- Cache Python dependencies where appropriate.
- Use controlled Docker build caching.
- Avoid redundant workflow execution.
- Separate runtime dependencies from training dependencies.
- Retain security scanning before image publication.

Build caching should not prevent necessary security updates.

## 10. Local Deployment Cost

The current deployment does not require rented cloud compute infrastructure.

| Cost category | Current situation |
|---|---|
| Cloud virtual machines | Not used |
| Managed Kubernetes service | Not used |
| Managed MLflow service | Not used |
| External load balancer | Not used |
| Paid database service | Not used |
| Local electricity | Consumed, not measured |
| Local hardware | Existing development machine |
| GitHub Actions | Subject to account usage and billing policies |
| GHCR storage and transfer | Subject to applicable registry policies |
| Software licensing | Open-source stack; no paid software licenses purchased for the local deployment |

The direct rented infrastructure cost is therefore zero for the verified local deployment.

The total economic cost is not necessarily zero because electricity, hardware depreciation, developer time, and hosted service usage may contribute additional expenses.

## 11. Illustrative Cloud Deployment Estimate

A future cloud deployment could use a small Linux virtual machine for the application and supporting infrastructure.

The following estimate is illustrative and does not represent a current provider quotation.

### Assumptions

| Parameter | Assumption |
|---|---|
| Virtual machines | 1 |
| CPU | 2 vCPUs |
| Memory | 4 GiB |
| Operating hours | 730 hours per month |
| Assumed compute rate | USD 0.04 per hour |
| Assumed storage cost | USD 3 per month |
| Assumed network cost | USD 2 per month |

### Estimated Monthly Cost

| Component | Calculation | Estimated cost |
|---|---|---:|
| Compute | 730 × USD 0.04 | USD 29.20 |
| Storage | Assumed monthly amount | USD 3.00 |
| Network | Assumed monthly amount | USD 2.00 |
| Total | | USD 34.20 |

The estimated annual cost under these assumptions is:

USD 34.20 × 12 = USD 410.40

This scenario excludes managed Kubernetes control-plane charges, managed databases, external load balancers, backup services, taxes, and additional hosted service fees.

A single virtual machine would also retain a single point of failure.

The proposed 4 GiB configuration is an initial planning assumption, not a validated production capacity requirement.

Actual deployment sizing and cost require provider-specific pricing and workload measurements.

## 12. Scaling and Cost Trade-offs

Each additional application replica increases requested resources by:

- 100m CPU.
- 256Mi memory.

| Replicas | CPU requests | Memory requests | CPU limits | Memory limits |
|---:|---:|---:|---:|---:|
| 1 | 100m | 256Mi | 500m | 512Mi |
| 2 | 200m | 512Mi | 1000m | 1024Mi |
| 3 | 300m | 768Mi | 1500m | 1536Mi |
| 4 | 400m | 1024Mi | 2000m | 2048Mi |

These values represent application resource configuration only.

Kubernetes system services, Argo CD, Metrics Server, and other workloads require additional resources.

The table does not establish that all replica configurations are schedulable or sustainable under load on the current cluster.

### Why Two Replicas?

Two replicas were selected to balance resource consumption and application-level reliability.

This configuration supports:

- Replacement of failed Pods.
- Rolling updates.
- Continued availability of another replica during individual Pod failures.
- Demonstration of Kubernetes scaling and reconciliation.

The single-node cluster remains vulnerable to node-level failure.

### Rolling Update Overhead

The Deployment uses:

```yaml
rollingUpdate:
  maxSurge: 1
  maxUnavailable: 0
```

During a normal rolling update, Kubernetes can temporarily create an additional application Pod.

The infrastructure must therefore accommodate at least the additional requested CPU and memory associated with the surge Pod.

This temporary overhead supports safer application updates.

## 13. Cost Optimization Strategy

| Priority | Optimization | Status |
|---|---|---|
| High | Use a compact champion model | Implemented |
| High | Configure resource requests and limits | Implemented |
| High | Use multi-stage container builds | Implemented |
| High | Automate deployment and reconciliation | Implemented |
| Medium | Separate runtime and training dependencies | Proposed |
| Medium | Perform sustained load testing | Proposed |
| Medium | Optimize resource allocations using measurements | Proposed |
| Medium | Improve build caching | Proposed |
| Medium | Define container image retention policies | Proposed |
| Future | Evaluate Horizontal Pod Autoscaling | Proposed |
| Future | Evaluate multi-node or managed cloud deployment | Proposed |

Horizontal Pod Autoscaling is not currently configured.

Any future autoscaling configuration must be coordinated with GitOps management of the Deployment replica count to prevent conflicting reconciliation behavior.

## 14. Resource Measurement Procedures

### Application Pods

```bash
kubectl top pods -l app=heart-api
```

### Argo CD Components

```bash
kubectl top pods -n argocd
```

### Kubernetes Nodes

```bash
kubectl top nodes
```

### Local Docker Resource Consumption

```bash
docker stats --no-stream
```

### Container Image Size

```bash
IMAGE=$(awk '$1 == "image:" {print $2; exit}' k8s/deployment.yaml)

docker pull "$IMAGE"

docker image inspect "$IMAGE" \
  --format 'Image size: {{.Size}} bytes'
```

### Local Host Memory

```bash
free -h
```

### Local Docker Storage

```bash
docker system df
```

Measurements should be repeated after significant model, dependency, infrastructure, or workload changes.

## 15. Limitations

- Resource measurements represent snapshots rather than long-term monitoring.
- Measurements were collected under idle or light workloads.
- Maximum throughput and concurrent request capacity have not been established.
- Cloud costs are illustrative assumptions rather than verified provider prices.
- Electricity consumption and hardware depreciation were not measured.
- Actual GitHub Actions and GHCR billing information was not collected.
- The inspected container image size may differ from subsequent builds.
- The single-node Minikube deployment does not provide node-level high availability.
- Proposed container dependency optimizations have not been implemented or benchmarked.

## 16. Conclusion

The project demonstrates an automated MLOps deployment architecture using existing development hardware and open-source infrastructure.

The measured application memory consumption remained below configured resource requests and limits during integration testing.

The compact champion model, controlled resource allocation, multi-stage container build, and automated GitOps reconciliation provide a practical foundation for resource-efficient deployment.

The main opportunities for further optimization are reducing runtime dependencies, benchmarking sustained workloads, refining resource allocations, and evaluating cloud deployment requirements.

The current architecture prioritizes educational reproducibility, deployment reliability, operational traceability, and controlled infrastructure consumption.

## 17. Related Documentation

- [README.md](README.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [RUNBOOK.md](RUNBOOK.md)
- [MODEL_SELECTION.md](MODEL_SELECTION.md)

## 18. Final Resource Audit

### Reported Capacity vs. Enforced Limits

The final audit identified a difference between Kubernetes
reported node capacity and Docker container configuration.

| Resource | Observed value |
|---|---:|
| Kubernetes reported CPU capacity | 32 cores |
| Kubernetes reported memory capacity | Approximately 7.62 GiB |
| Docker memory limit | 3 GiB |
| Docker NanoCPUs | 0 |
| Docker CPUQuota | 0 |
| Docker CPUPeriod | 0 |

Although Minikube was initially started with a two-CPU
configuration, the inspected Docker quota fields do not
confirm an enforced two-core CPU limit.

CPU affinity and other cgroup restrictions were not
independently verified.

Capacity planning must account for actual container limits,
rather than relying exclusively on Kubernetes reported capacity.

### Final Observed Resource Usage

| Component | CPU | Memory |
|---|---:|---:|
| Heart API replica 1 | 3m | 132 MiB |
| Heart API replica 2 | 3m | 131 MiB |
| Total Heart API | 6m | 263 MiB |
| Argo CD (seven components) | 13m | 251 MiB |

The Argo CD measurements were collected after restoring
the missing ApplicationSet CRD.

These measurements represent point-in-time observations,
not sustained load testing or peak resource consumption.

No resource configuration changes were made during this audit.

## 19. Ollama LLM Serving and Cost Optimization

### 19.1 Deployment Configuration

The LLM serving component is deployed inside the local Minikube Kubernetes cluster using Ollama.

| Configuration | Value |
|---|---|
| Serving framework | Ollama |
| Container image | ollama/ollama:0.40.21 |
| Model | heart-llm |
| Base model | qwen2.5:3b |
| Deployment replicas | 1 |
| Service port | 11434 |
| Model context | 4096 tokens |
| Model storage | Persistent Volume Claim |
| Deployment management | Argo CD |
| Git branch | lujain-part2-serving |

### 19.2 Kubernetes Resource Allocation

The Ollama Deployment defines the following resource requests and limits:

| Resource | Request | Limit |
|---|---:|---:|
| CPU | 500m | 4 CPUs |
| Memory | 3Gi | 4Gi |

These resource settings reserve capacity for model serving and define maximum container resource consumption.

### 19.3 Measured Resource Consumption

Resource measurements were collected using Kubernetes Metrics Server:

```bash
kubectl top pods -n default
```

An earlier point-in-time test recorded 2250Mi loaded and 195Mi unloaded.
A newer validation test was performed on December 23, 2026:

| Model State | CPU | Memory |
|---|---:|---:|
| Model loaded | 430m | 2899Mi |
| Model unloaded after 5 minutes idle | 3m | 753Mi |

The newer test showed a memory reduction of 2146Mi (approximately 74.0%)
and a CPU reduction of 427m.

The earlier measurements are retained as historical observations. All
measurements are point-in-time snapshots, not long-term averages.

### 19.4 Model Keep-Alive Optimization

Initially, the Ollama Deployment used:

```yaml
- name: OLLAMA_KEEP_ALIVE
  value: 24h
```

The configuration was changed to:

```yaml
- name: OLLAMA_KEEP_ALIVE
  value: 5m
```

This setting allows Ollama to unload an inactive model after approximately five minutes.

The change was committed and pushed to the Git branch:

`lujain-part2-serving`

Commit:

`446ce60 - optimize Ollama model keep alive`

Argo CD successfully synchronized the new revision, and Kubernetes confirmed that the applied value was `5m`.

### 19.5 Optimization Validation

The optimization was validated through the following tests:

| Test | Observed Result |
|---|---|
| Argo CD synchronization | Synced |
| Application health | Healthy |
| Applied Keep-Alive value | 5m |
| Model status after idle period | No model loaded |
| Latest memory after model unload | 753Mi |
| Latest memory while model loaded | 2899Mi |
| Latest CPU while model loaded | 430m |
| Latest CPU after model unload | 3m |
| New inference request | Successful |
| Model status after inference | heart-llm loaded |
| Loaded model size | 2.2 GB |

The model successfully generated a response after being unloaded, confirming that it could be loaded again when a new inference request arrived.

### 19.6 Cost and Resource Trade-offs

The Keep-Alive optimization reduces idle memory consumption by unloading the model when it is no longer needed.

Benefits include:

- Lower idle memory consumption.
- Better resource availability for other workloads.
- More efficient use of local hardware.

Trade-offs include:

- The model must be loaded again when a new request arrives after unloading.
- The first request after an idle period may experience additional loading latency.
- CPU and memory are still required during inference.
- Lower idle memory usage does not automatically reduce cloud billing if the underlying virtual machine remains running.

The optimization improves resource utilization but does not establish direct monetary savings.

### 19.7 Cost Assessment

The Ollama deployment runs locally on Minikube using existing development hardware.

| Cost Category | Unit Cost / Current Situation |
|---|---|
| Cloud compute | USD 0 billed per hour; no rented VM is used |
| Managed Kubernetes | USD 0 billed per hour; no managed cluster is used |
| Ollama software license | USD 0; open-source software |
| Local model storage | 5Gi persistent volume; monetary cost not separately measured |
| Local electricity | Cost per kWh not measured |
| Hardware depreciation | Not measured |

The verified local deployment incurs no direct rented cloud compute
or managed Kubernetes charges. This does not mean the total economic
cost is zero: electricity, hardware depreciation, and developer time
are not included because they were not measured.

The illustrative cloud estimate in Section 11 is a separate future
deployment scenario and is not the actual cost of this local deployment.

### 19.8 Limitations

- Resource measurements are point-in-time observations.
- The memory comparison represents loaded versus unloaded model states.
- Sustained inference load testing has not been performed.
- Cold-start and warm-inference latency have not yet been benchmarked.
- Local memory savings do not directly establish monetary savings.

## 20. Measured agent inference resource optimization (v1.0 workload)

The evaluation owner ran the same 32 synthetic requests before and after grounding hardening on the same RTX 5070 Ollama host. The tool result is now rendered directly, and incomplete, invalid or injection requests can be blocked without unnecessary inference.

| Qwen2.5 3B workload | Before | After | Measured change |
|---|---:|---:|---:|
| LLM calls per 32 requests | 32 | 18 | −43.8% |
| Total input + output tokens | 16,284 | 9,984 | −38.7% |
| Mean tokens per evaluated request | 508.9 | 312.0 | −38.7% |
| Direct external inference API fees per 1,000 tokens | USD 0 billed | USD 0 billed | Local inference |

Source: [original reports](evaluation/results/pre_hardening/) and [post-hardening reports](evaluation/results/post_hardening/). On this workload the LLM-case p95 increased; reduced tokens did not establish lower latency or electricity cost. The measured resource-use optimization complements the keep-alive memory experiment in Section 19. Electricity rate, energy consumption and depreciation were not measured; no total economic savings are asserted. The later v1.1/v1.2 checks strengthen acceptance and are separate measurement revisions.

### Final v1.2 model comparison (same GPU workload)

Qwen2.5 used 10,161 input+output tokens, Qwen3 used 11,804. Both passed 32/32 end-to-end tests; Qwen2.5 used 13.9% fewer tokens, two retries, and one labelled application reference. These are measured resource proxies, not actual currency savings. Both local models had no direct vendor inference API fee. See [measured comparison](docs/LLM_MODEL_SELECTION.md#final-measured-v12-comparison-and-release-candidate-choice).
