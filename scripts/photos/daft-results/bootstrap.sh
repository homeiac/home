#!/usr/bin/env bash
# Run through mise; no credentials or global Python packages are changed.
set -euo pipefail
cd "$(dirname "$0")"
DAFT_VENV="${DAFT_VENV:-.venv}"
python -m venv "$DAFT_VENV"
if [[ "${1:-}" == --frozen ]]; then
  "$DAFT_VENV/bin/python" -m pip install -r requirements-linux.txt
else
  "$DAFT_VENV/bin/python" -m pip install -U "daft[postgres,audio,video]"
fi
