#!/usr/bin/env python3
"""Check the pinned public Job image and locate Bash/SSH in its amd64 layers."""

import json
import tarfile
from urllib.request import Request, urlopen


def main() -> None:
    """Read the registry without Docker or printing its short-lived pull token."""
    repo = "dtzar/helm-kubectl"
    tag = "3.19.1"
    auth_url = (
        "https://auth.docker.io/token?service=registry.docker.io"
        f"&scope=repository:{repo}:pull"
    )
    with urlopen(auth_url, timeout=30) as response:
        token = json.load(response)["token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": ", ".join(
            [
                "application/vnd.oci.image.index.v1+json",
                "application/vnd.docker.distribution.manifest.list.v2+json",
                "application/vnd.oci.image.manifest.v1+json",
                "application/vnd.docker.distribution.manifest.v2+json",
            ]
        ),
    }
    base = f"https://registry-1.docker.io/v2/{repo}"

    def manifest(reference: str) -> dict:
        request = Request(f"{base}/manifests/{reference}", headers=headers)
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    doc = manifest(tag)
    if "manifests" in doc:
        digest = next(
            m["digest"] for m in doc["manifests"]
            if m.get("platform", {}).get("os") == "linux"
            and m["platform"].get("architecture") == "amd64"
        )
        doc = manifest(digest)
    else:
        digest = tag
    found = set()
    needed = {"bin/bash", "usr/bin/ssh"}
    for layer in doc["layers"]:
        request = Request(f"{base}/blobs/{layer['digest']}", headers=headers)
        with urlopen(request, timeout=30) as response:
            with tarfile.open(fileobj=response, mode="r|gz") as archive:
                for member in archive:
                    name = member.name.removeprefix("./")
                    if name in needed and member.isfile():
                        found.add(name)
                    # Account for OCI whiteouts in later layers.
                    for binary in needed:
                        parent, leaf = binary.rsplit("/", 1)
                        if name in (f"{parent}/.wh.{leaf}", f"{parent}/.wh..wh..opq"):
                            found.discard(binary)
    if found != needed:
        raise SystemExit(f"Image missing required binaries: {needed - found}")
    print(f"Verified {repo}:{tag} linux/amd64 {digest}")
    print("Image contains executable files: /bin/bash and /usr/bin/ssh")


if __name__ == "__main__":
    main()
