#!/usr/bin/env python3
"""Generate the built-in household-video Canvas dashboard for the existing sidecar."""
import json
from video_observability.flow_dashboard import build


def main() -> None:
    dashboard = build()
    print('apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: grafana-dashboard-household-video-flow\n  namespace: monitoring\n  labels:\n    grafana_dashboard: "1"\n  annotations:\n    grafana_folder: Homelab\ndata:\n  household-video-flow.json: |')
    for line in json.dumps(dashboard,indent=2).splitlines():print('    '+line)


if __name__ == '__main__':main()
