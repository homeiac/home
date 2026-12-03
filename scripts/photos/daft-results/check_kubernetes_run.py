"""Read the selected Flux release and actual Daft pod/job execution evidence."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import time
from check_api import kubectl_command


def main() -> None:
    """Retain compact live observations; pod presence alone is not completion."""
    env = {**os.environ, "KUBECONFIG": str(Path.home() / "kubeconfig")}
    def call(argv: list[str]) -> dict:
        result = subprocess.run(kubectl_command()+["--request-timeout=20s", *argv], env=env,
                                capture_output=True, text=True, timeout=30)
        return {"exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    queries = {
        "release": ["-n", "claudecodeui", "get", "helmrelease", "household-video-daft", "-o", "json"],
        "pods": ["-n", "claudecodeui", "get", "pods", "-l", "app.kubernetes.io/instance=household-video-daft", "-o", "json"],
        'deployments':['-n','claudecodeui','get','deployment','household-video-daft-head','household-video-daft-worker','household-video-daft-gpu-worker','household-video-daft-video-driver','-o','json'],
        "job": ["-n", "claudecodeui", "logs", "-l", "app.kubernetes.io/instance=household-video-daft,app.kubernetes.io/component=job", "-c", "main", "--tail=25"],
        "gpu_allocations": ["get", "pods", "-A", "-o", "json"],
        "events": ["-n", "claudecodeui", "get", "events", "-o", "json"],
        "gpu_node": ["get", "node", "k3s-vm-pumped-piglet-gpu", "-o", "json"],
        "gpu_policy": ["get", "clusterpolicies.nvidia.com", "-o", "json"],
    }
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        result = dict(zip(queries, pool.map(call, queries.values())))
    for name in ("release", "pods", "deployments", "gpu_allocations", "events", "gpu_node", "gpu_policy"):
        if result[name]["exit"] == 0:
            result[name]["data"] = json.loads(result[name].pop("stdout"))
    drivers=[pod for pod in result.get('pods',{}).get('data',{}).get('items',[])
        if pod['metadata']['labels'].get('app.kubernetes.io/component')=='video-driver'
        and not pod['metadata'].get('deletionTimestamp')]
    if drivers:
        latest=max(drivers,key=lambda pod:pod['metadata']['creationTimestamp'])
        result['video_driver']=call(['-n','claudecodeui','logs',latest['metadata']['name'],'-c','driver','--tail=15'])
        result['video_driver']['pod']=latest['metadata']['name']
    if "data" in result["gpu_node"]:
        node = result["gpu_node"]["data"]
        result["gpu_node"]["data"] = {"slots": node["status"]["allocatable"].get("nvidia.com/gpu"),
            "replicas_label": node["metadata"]["labels"].get("nvidia.com/gpu.replicas")}
    if "data" in result["gpu_policy"]:
        result["gpu_policy"]["data"] = [{"name": policy["metadata"]["name"], "config": policy["spec"].get("devicePlugin", {}).get("config"), "status": policy.get("status")}
            for policy in result["gpu_policy"]["data"]["items"]]
    if "data" in result["events"]:
        result["events"]["data"] = [{"object": event["involvedObject"]["name"], "reason": event["reason"], "message": event["message"]}
            for event in result["events"]["data"]["items"] if event["involvedObject"]["name"].startswith("household-video-daft")]
    if "data" in result["gpu_allocations"]:
        result["gpu_allocations"]["data"] = [
            {"namespace": pod["metadata"]["namespace"], "pod": pod["metadata"]["name"],
             "uid": pod["metadata"]["uid"],
             "restarts": {container["name"]: container["restartCount"] for container in pod["status"].get("containerStatuses", [])},
             "node": pod["spec"].get("nodeName"), "phase": pod["status"].get("phase"),
             "gpus": [(container["name"], container.get("resources", {}).get("limits", {}).get("nvidia.com/gpu"))
                      for container in pod["spec"]["containers"]]}
            for pod in result["gpu_allocations"]["data"]["items"]
            if any("nvidia.com/gpu" in container.get("resources", {}).get("limits", {}) for container in pod["spec"]["containers"])]
    folder = Path(__file__).resolve().parent / "private"
    (folder / "kubernetes-run.json").write_text(json.dumps({"observed": time.time(), **result}, indent=2))
    if "data" in result["pods"]:
        result["pods"]["data"] = [{"name": pod["metadata"]["name"], "node": pod["spec"].get("nodeName"),
            "phase": pod["status"].get("phase"), "containers": [{"name": container["name"], "state": container["state"], "restarts": container["restartCount"],
                'ready':container.get('ready'),'image':container.get('image'),'image_id':container.get('imageID')}
                for container in pod["status"].get("containerStatuses", [])]} for pod in result["pods"]["data"]["items"]]
    if "data" in result["release"]:
        result["release"]["data"] = result["release"]["data"].get("status", {})
        for condition in result['release']['data'].get('conditions',[]):condition['message']=condition.get('message','')[:400]
    if 'data' in result['deployments']:
        result['deployments']['data']=[{'name':item['metadata']['name'],'generation':item['metadata']['generation'],
            'images':[container['image'] for container in item['spec']['template']['spec']['containers']],
            'status':item.get('status')} for item in result['deployments']['data']['items']]
    if 'data' in result['events']:result['events']['data']=[{**event,'message':event['message'][:400]} for event in result['events']['data'][-5:]]
    if 'data' in result['gpu_allocations']:result['gpu_allocations']['data']=[p for p in result['gpu_allocations']['data'] if p['phase']=='Running']
    print(json.dumps(result))


if __name__ == "__main__":
    main()
