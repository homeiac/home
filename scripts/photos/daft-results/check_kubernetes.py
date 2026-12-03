"""Read cluster capacity, storage and Flux ownership before Daft deployment."""
import json
import os
from pathlib import Path
import subprocess


def main() -> None:
    """Retain a private read-only cluster snapshot without reading secrets."""
    env = {**os.environ, "KUBECONFIG": str(Path.home() / "kubeconfig")}
    queries = {
        "nodes": ["get", "nodes", "-o", "json"],
        "usage": ["top", "nodes"],
        "storage": ["get", "pv,pvc", "-A", "-o", "json"],
        "flux": ["get", "helmrelease,ocirepository,kustomization", "-A", "-o", "json"],
        "pods": ["get", "pods", "-A", "-o", "json"],
    }
    result = {}
    for name, arguments in queries.items():
        proc = subprocess.run(["kubectl", "--request-timeout=20s", *arguments],
                              env=env, capture_output=True, text=True, timeout=30)
        result[name] = {"returncode": proc.returncode, "stderr": proc.stderr,
                        "data": json.loads(proc.stdout) if proc.returncode == 0 and name != "usage" else proc.stdout}
    target = Path(__file__).resolve().parent / "private" / "kubernetes.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(result, indent=2))
    print(json.dumps({"receipt": str(target), "usage": result["usage"],
                      "checks": {key: value["returncode"] for key, value in result.items()}}))


if __name__ == "__main__":
    main()
