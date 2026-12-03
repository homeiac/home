"""Resolve the official Ray image tag to an immutable Docker manifest digest."""
import json
from pathlib import Path
import urllib.request


def main() -> None:
    """Verify tag availability without starting or publishing containers."""
    repository = "rayproject/ray"
    tag = "2.59.2-py311-cpu"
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
    path = Path(__file__).resolve().parent / "private" / "ray-image.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
