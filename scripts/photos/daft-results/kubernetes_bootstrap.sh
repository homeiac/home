#!/usr/bin/env bash
# The immutable image supplies matching Ray/Python and all dependencies.
set -euo pipefail
test "${DAFT_IMAGE_PREINSTALLED:-}" = 1
export PYTHONPATH="/bundle${PYTHONPATH:+:$PYTHONPATH}"
exec python /bundle/video_job.py "$@"
