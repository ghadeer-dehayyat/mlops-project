#!/usr/bin/env python3
"""Choose an Ollama model and generate its Kubernetes ConfigMap."""

from pathlib import Path


def get_total_memory_gib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) / (1024 * 1024)
    raise RuntimeError("Could not detect system memory.")


def choose_model():
    memory = get_total_memory_gib()

    if memory >= 6:
        return "qwen2.5:3b", memory

    raise RuntimeError(
        "Insufficient RAM for the validated model qwen2.5:3b."
    )


if __name__ == "__main__":
    model, memory = choose_model()

    config = f"""apiVersion: v1
kind: ConfigMap
metadata:
  name: ollama-model-selection
  annotations:
    argocd.argoproj.io/sync-wave: "-1"
data:
  OLLAMA_MODEL: "{model}"
"""

    output = Path("k8s/llm/model-selection.yaml")
    output.write_text(config)

    print(f"Detected RAM: {memory:.1f} GiB")
    print(f"Selected model: {model}")
    print(f"ConfigMap generated: {output}")
