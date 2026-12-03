#!/usr/bin/env bash
# Retain the published official chart locally for review and reproducible rendering.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$SCRIPT_DIR/private/helm"
helm pull oci://ghcr.io/eventual-inc/daft/quickstart --version 0.1.0 \
  --destination "$SCRIPT_DIR/private/helm"
shasum -a 256 "$SCRIPT_DIR/private/helm/quickstart-0.1.0.tgz"
tar -xzf "$SCRIPT_DIR/private/helm/quickstart-0.1.0.tgz" -C "$SCRIPT_DIR/private/helm"
helm show chart "$SCRIPT_DIR/private/helm/quickstart-0.1.0.tgz"
