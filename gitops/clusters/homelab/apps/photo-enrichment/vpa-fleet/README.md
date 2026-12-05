# Kubernetes VPA coverage

The named `homelab-fleet` recommender handles policies generated for cluster workloads.
Current policies for Immich, Waffles, and Ollama keep their existing targets and modes.
New workloads receive recommendations by default. The Still-Fawn rough video renderer
uses in-place changes to its CPU and memory requests, subject to the bounds in its policy.
Its Deployment sets the CPU and memory limits. The updater can resize pods in
`claudecodeui` and has no eviction permission. VPA does not change GPU allocations.

Generate and review updated policies when Kubernetes workload controllers change.

```sh
python scripts/k3s/generate-vpa-coverage.py \
  --output gitops/clusters/homelab/apps/photo-enrichment/vpa-fleet/policies.yaml
```

After Flux reconciles, run the live coverage check.

```sh
python scripts/k3s/generate-vpa-coverage.py --check
```

The report counts running and pending pods. It follows ReplicaSet and Job ownership
to their workload controller when possible, and uses the supported child controller
for operator-managed workloads. CronJobs need unique pod-template labels so their
policy selects the intended workloads. Coverage and available recommendations are
reported independently. A policy can exist before VPA has usable measurements.

The recommender and updater reuse the exact VPA 1.7.3 image digests already in the cluster.
[Kubernetes VPA modes and resource policy](https://kubernetes.io/docs/concepts/workloads/autoscaling/vertical-pod-autoscale/)
