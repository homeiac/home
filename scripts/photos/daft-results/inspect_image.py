"""Resolve the official Ray image tag to an immutable Docker manifest digest."""
import json
import argparse
from pathlib import Path
import urllib.request


def main() -> None:
    """Verify tag availability without starting or publishing containers."""
    repository = "rayproject/ray"
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="2.59.2-py311-cpu")
    args = parser.parse_args()
    tag = args.tag
    auth_url = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:" + repository + ":pull"
    with urllib.request.urlopen(auth_url, timeout=30) as response:
        token = json.load(response)["token"]
    request = urllib.request.Request(
        "https://registry-1.docker.io/v2/" + repository + "/manifests/" + tag,
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        result = {"image": repository + ":" + tag,
                  "digest": response.headers["Docker-Content-Digest"],
                  "manifest": json.load(response)}
    selected = next(item for item in result["manifest"]["manifests"] if item["platform"]["architecture"] == "amd64")
    def fetch(path: str) -> dict:
        query = urllib.request.Request("https://registry-1.docker.io/v2/" + repository + path,
            headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.docker.distribution.manifest.v2+json"})
        with urllib.request.urlopen(query, timeout=30) as response:
            return json.load(response)
    manifest = fetch("/manifests/" + selected["digest"])
    config = fetch("/blobs/" + manifest["config"]["digest"])
    result["accelerator_environment"] = [entry for entry in config["config"].get("Env", []) if entry.startswith(("CUDA", "NVIDIA", "LD_LIBRARY_PATH"))]
    result["compressed_layer_bytes"] = sum(layer["size"] for layer in manifest["layers"])
    path = Path(__file__).resolve().parent / "private" / ("ray-image-" + tag + ".json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
