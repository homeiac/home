"""Check variable expansion in the actual code Grafana's sidecar executes."""
import re
import runpy
from pathlib import Path


def test_numeric_replacement_groups_survive_named_dashboard_interpolation():
    module = runpy.run_path(str(Path(__file__).with_name("read-workload-dashboard.py")))
    variables = {"instance": "pve", "__interval": "1m"}
    select = 'label_replace(rate(metric{instance=~"${instance:regex}"}[$__interval]),"label","$1-${2}","name","(.+)-(.+)")'
    assert re.sub(module["TEMPLATE_VARIABLE"], lambda m: variables[m[1] or m[2]], select) == (
        'label_replace(rate(metric{instance=~"pve"}[1m]),"label","$1-${2}","name","(.+)-(.+)")'
    )
