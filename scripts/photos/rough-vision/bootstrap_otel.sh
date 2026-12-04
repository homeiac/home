#!/bin/bash
# Install telemetry in an isolated overlay; never mutate the qualified MPS venv.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STATE="$HERE/../daft-results/private/rough-vision/rollout"
PYTHON="$HERE/../daft-results/private/mac-mps/venv/bin/python"
mkdir -p "$STATE"
if [[ ! -f "$STATE/otel-site/installation-complete" ]]; then
  uv pip install --python "$PYTHON" --target "$STATE/otel-site" \
    opentelemetry-sdk==1.45.2 opentelemetry-exporter-otlp-proto-http==1.45.2
  uv pip list --python "$PYTHON" --target "$STATE/otel-site" --format=json > "$STATE/otel-installed.json"
  touch "$STATE/otel-site/installation-complete"
fi
PYTHONPATH="$STATE/otel-site" "$PYTHON" -c 'import torch,daft; from opentelemetry.sdk.trace import TracerProvider; print({"torch":torch.__version__,"daft":daft.__version__,"otel_sdk":True})'
