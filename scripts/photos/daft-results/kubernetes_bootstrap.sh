#!/usr/bin/env bash
# The official chart image supplies matching Ray/Python on driver and workers.
set -euo pipefail
python -m pip install --target /tmp/daft-site \
  'daft==0.7.26' 'pyarrow==25.0.1' 'numpy==2.3.5' 'pillow==12.2.0' 'paramiko==3.5.1'
export PYTHONPATH="/tmp/daft-site:/bundle${PYTHONPATH:+:$PYTHONPATH}"
exec python /bundle/kubernetes_job.py "$@"
