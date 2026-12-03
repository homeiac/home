"""Read scheduler reservations separately from instantaneous utilization."""
import os
from pathlib import Path
import subprocess


def main() -> None:
    """Preserve configured workload floors when placing Daft pods."""
    env = {**os.environ, "KUBECONFIG": str(Path.home() / "kubeconfig")}
    result = subprocess.check_output(["kubectl", "--request-timeout=20s", "describe", "nodes",
        "k3s-vm-pumped-piglet-gpu", "k3s-vm-still-fawn"], text=True, env=env, timeout=30)
    path = Path(__file__).resolve().parent / "private/node-allocations.txt"
    path.write_text(result)
    include = False
    for line in result.splitlines():
        if line.startswith("Name:"):
            include = False
            print(line)
        if line.startswith("Allocated resources:"):
            include = True
        if line.startswith("Events:"):
            include = False
        if include:
            print(line)


if __name__ == "__main__":
    main()
