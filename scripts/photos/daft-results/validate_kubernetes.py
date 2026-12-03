"""Render the official chart with the same patches as Flux; optionally dry-run."""
import argparse
import os
import re
from pathlib import Path
import subprocess
import tempfile

import yaml

from prepare_kubernetes import DEST, HERE


def main() -> None:
    """Check storage isolation and resource validity without deployment writes."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", action="store_true")
    inventory=(HERE.parents[2]/'proxmox/inventory.txt').read_text()
    endpoints=['https://'+ip+':6443' for ip in re.findall(r'^(\d+\.\d+\.\d+\.\d+)\s+# k3s-vm-',inventory,re.M)]
    parser.add_argument('--api-server',choices=endpoints)
    args = parser.parse_args()
    documents = list(yaml.safe_load_all((DEST / "resources.yaml").read_text()))
    release = next(doc for doc in documents if doc["kind"] == "HelmRelease")
    assert release['spec']['upgrade'].get('force', False) is False, 'forced_replacement_breaks_existing_job_selectors'
    output = subprocess.check_output([
        "helm", "template", "household-video-daft", str(HERE / "private/helm/quickstart-0.1.0.tgz"),
        "--namespace", "claudecodeui", "--values", str(HERE / "private/kubernetes-values.yaml")], text=True)
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        (directory / "chart.yaml").write_text(output)
        (directory / "kustomization.yaml").write_text(yaml.safe_dump({
            "resources": ["chart.yaml"], "namespace": "claudecodeui",
            "patches": release["spec"]["postRenderers"][0]["kustomize"]["patches"]}))
        rendered = subprocess.check_output(["kubectl", "kustomize", str(directory)], text=True)
    resources = list(yaml.safe_load_all(rendered)) + [doc for doc in documents if doc["kind"] in ('Deployment','Job')]
    job = next(doc for doc in resources if doc["kind"] == "Job")
    assert job['metadata']['name'].startswith('household-video-daft-job-'), 'immutable_job_requires_revision_name'
    job_env = {item['name']: item.get('value') for item in job['spec']['template']['spec']['containers'][0]['env']}
    assert job_env['RAY_ADDRESS'].startswith('ray://'), 'standalone_driver_requires_ray_client'
    assert job["spec"].get("activeDeadlineSeconds") is None, "unrequested_total_runtime_limit"
    for resource in resources:
        if resource["kind"] not in ("Deployment", "Job"):
            continue
        pod = resource["spec"]["template"]["spec"]
        volumes = {volume["name"] for volume in pod["volumes"]}
        for container in pod["containers"]:
            assert "@sha256:" in container["image"], "unverified_image"
            assert {mount["name"] for mount in container.get("volumeMounts", [])} <= volumes
        if resource["kind"] == "Deployment" and resource['metadata']['name']!='household-video-daft-video-driver':
            assert "credentials" not in volumes, "worker_received_host_credentials"
        if any(c['image'].startswith('ghcr.io/') for c in pod['containers']):
            assert pod.get('imagePullSecrets')==[{'name':'ghcr-credentials'}], 'registry_pull_auth_missing'
    target = HERE / "private/kubernetes-rendered.yaml"
    target.write_text(rendered)
    if args.server:
        env = {**os.environ, "KUBECONFIG": str(Path.home() / "kubeconfig")}
        command=['kubectl']+(['--server',args.api_server] if args.api_server else [])
        inventory=subprocess.check_output(command+['--request-timeout=15s','get','secrets','-A','--no-headers',
            '-o','custom-columns=NS:.metadata.namespace,NAME:.metadata.name'],env=env,text=True,timeout=20)
        secrets={tuple(line.split()) for line in inventory.splitlines()}
        for path in DEST.glob('pg-*.sops.yaml'):
            secret=yaml.safe_load(path.read_text());secrets.add((secret['metadata']['namespace'],secret['metadata']['name']))
        for resource in resources:
            if resource['kind'] not in ('Deployment','Job'):continue
            namespace=resource['metadata']['namespace'];pod=resource['spec']['template']['spec']
            for container in pod['containers']:
                for entry in container.get('env',[]):
                    name=entry.get('valueFrom',{}).get('secretKeyRef',{}).get('name')
                    if name:assert (namespace,name) in secrets, 'secret_not_in_workload_namespace:'+namespace+'/'+name
        # Revision-named Jobs are created only when their bundle changes.
        # This creation dry-run checks schema, not live Helm upgrade behavior.
        validation = list(yaml.safe_load_all(rendered))
        validation += documents
        for document in validation:
            document["metadata"]["name"] += "-validation"
        check = HERE / "private/kubernetes-validation.yaml"
        check.write_text(yaml.safe_dump_all(validation, sort_keys=False))
        subprocess.run(command+["--request-timeout=20s", "create", "--dry-run=server",
                        "-f", str(check)], check=True, env=env, timeout=60)
    print(f"Validated {len(resources)} rendered resources: {target}")


if __name__ == "__main__":
    main()
