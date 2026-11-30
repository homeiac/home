# Hardware latency, locality and data gravity

Use this model during workload architecture and design, before selecting placement,
batching or concurrency. Data has gravity: existing sources, models, indexes and
derived artifacts make some placements cheaper than others. Adding idle processors
does not remove the cost of supplying them. Keep qualified production running while
improving the design; this reference is not a new per-batch approval gate.

## Know which boundary an access crosses

These are teaching scales, not measurements or limits for this fleet. Record the
actual processor, device, topology, operation size, cache state and measurement
boundary before making a deployment claim.

| Location | Typical scale to keep in mind | Design consequence |
| --- | --- | --- |
| Registers and L1/L2/L3 CPU caches | Cache accesses are on the nanosecond to tens-of-nanoseconds scale; registers are instruction-dependent | Keep hot structures compact; use contiguous or tiled access and avoid needless copies. Capacity and locality matter as well as CPU count. |
| Local RAM | Often around the hundred-nanosecond order; architecture and NUMA placement matter | Keep bounded hot metadata, parsed indexes and models resident. More threads can saturate memory bandwidth without increasing useful work. |
| Local SSD | Representative small uncached accesses are tens to hundreds of microseconds; queue depth and tails matter | Reuse RAM/page-cache data and batch small operations. Random I/O latency and sequential bandwidth are different properties. |
| HDD | Random positioning costs milliseconds | Prefer sequential access and staging; avoid repeatedly seeking or scanning unchanged files. |
| Another machine or service | Wire, transport, queueing, software and remote processing costs all contribute | Amortize round trips and process launches. Network is not universally slower than disk; measure the actual route and service. |

For historical perspective only, Intel's 2016 illustration gives roughly 1 ns L1,
4 ns L2, 40 ns L3 and 80 ns DRAM. These are **not Apple Silicon constants or current
fleet benchmarks**. See [Intel's memory hierarchy explanation](https://www.intel.com/content/www/us/en/developer/articles/technical/memory-performance-in-a-nutshell.html)
and its [Memory Latency Checker](https://www.intel.com/content/www/us/en/developer/articles/tool/intelr-memory-latency-checker.html)
for latency, loaded bandwidth and NUMA distinctions.

Storage examples also require their conditions: Samsung reports 83.1 microseconds
for one NVMe random-read experiment versus 15.3 for its specialized Z-SSD; Micron's
SATA 5400 figure of 170 microseconds is **p99.9 at 4 KB/QD1**, not mean latency.
The cited Seagate HDD has 4.16 ms rotational latency plus seek time. Sources:
[Samsung experiment](https://download.semiconductor.samsung.com/resources/white-paper/A%20Real-time-Low%20Latency-Key-Value%20Solution%20Combining%20Samsung%20Z-SSDand%20Levyx%20Helium%20Data%20Store.pdf),
[Micron specification](https://assets.micron.com/adobe/assets/urn%3Aaaid%3Aaem%3Ad00647cb-0962-4d1b-8e5f-736143fcfacb/original/as/5400-ssd-tech-prod-spec.pdf),
[Seagate manual](https://www.seagate.com/content/dam/seagate/migrated-assets/www-content/product-content/barracuda-fam/barracuda-new/en-us/docs/100804841d.pdf).

Do not hardcode a total ordering with network last. Specialized systems such as
[RAMCloud](https://research.google/pubs/the-ramcloud-storage-system/) demonstrate that
remote memory can be faster than local device access. That does not establish the
latency of this LAN, SSH, Kubernetes exec, HTTP service or storage path.

## Separate latency from bandwidth

For an intentionally simple serialized estimate:

```text
estimated time = request count × fixed mean cost per request + transferred bytes / payload bandwidth
wire serialization lower bound = bytes × 8 / link bits per second
```

This is a model, not measured elapsed time. Do not multiply a p99 value and call it
mean execution time, add overlapping spans as wall time, or combine CPU-seconds and
elapsed seconds. Include setup, queueing and server work where the measurement
boundary includes them. [Cornell's latency/bandwidth model](https://www.cs.cornell.edu/courses/cs5220/2020fa/lec/2020-10-06-intro.html)
explains the separate fixed and per-byte terms.

A 2.5 Gbit/s link is 312.5 MB/s, approximately 298.0 MiB/s. One MiB needs at least
3.355 ms of wire serialization, before overhead. A 2 MiB/s application pacer makes
the same payload take 500 ms. Removing the pacer cannot eliminate repeated remote
authentication, metadata checks, process startup or device waits. Use measured
payload throughput for forecasts; link speed is a hardware ceiling, not a result.

## Design for data gravity and reuse

Compare both placements: move the computation to an existing data copy, or stage a
compatible copy near available compute and reuse it. Include initial transfer,
model/runtime setup, repeated accesses, result return and retention costs. A busy
source host can make a reusable remote replica worthwhile; locality does not mean
putting every worker on the source host.

- Keep node affinity for reusable source/model data. Transfer an original once per
  needed placement, then process its chunks locally rather than shipping it again
  for every chunk. Return the required evidence and summaries, not unnecessary
  intermediates. Account for retained artifacts needed by downstream consumers.
- Distinguish CPU cache, application RAM cache, OS page cache and durable artifact
  reuse. A warm file read may avoid physical disk I/O but still pays for parsing,
  hashing, allocation and copying. Rebuilding an entire index per new item remains
  repeated work even if every byte comes from RAM.
- Keep models and bounded hot indexes resident when compatible. Use incremental
  updates and durable checkpoints. Bind reuse to content, source version, profile,
  transforms and interpretation dependencies; retain current access checks and
  explicit invalidation. A cache hit cannot manufacture current authority.
- Amortize expensive crossings with persistent clients/processes and safe batching.
  Remove redundant remote calls only when equivalent source/version/access guarantees
  remain. Feed independent ready inputs into compute and overlap bounded transfer,
  compute and publication rather than waiting for an entire batch.

[Apple's CPU bottleneck guidance](https://developer.apple.com/documentation/xcode/addressing-cpu-bottlenecks.md)
helps distinguish execution work from stalls; [NVIDIA's transfer guidance](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html#data-transfer-between-host-and-device)
illustrates minimizing transfers, amortizing small operations and overlapping
independent work. Neither implies that a particular accelerator or hardware route
should be selected for an unrelated workload.

## Required architecture/design record

Add a small locality/cost model to the existing design record, not a second workflow:

1. Map each stage's input, hot working set, source and destination tiers, physical
   node, expected reuse and cache/invalidation identity. Working-set bytes are not
   necessarily transferred bytes. Map virtual/container views to physical resources.
2. State request count, payload bytes, access pattern, cache state, queue depth,
   latency statistic, bandwidth units and observation boundary. Mark estimates,
   historical examples and unavailable measurements explicitly.
3. Compare data-local execution with reusable staging. Name repeated fetch/decode/
   rebuild work, whole-batch barriers and process/RPC crossings that can be removed.
   Explain any retained repetition or barrier with a real correctness dependency.
4. Name the predicted limiter and the smallest discriminating check. Measure actual
   useful throughput and peer outcomes after adoption. Do not infer a CPU, disk or
   network bottleneck merely from one busy or idle graph.

## Enforce at the earliest useful layer

Prefer **static fitness checks, then compile/type checks, then focused implementation
tests, then runtime measurement**. These layers answer different questions; an early
pass does not certify a later one. Compilation may be not applicable with a concrete
reason, while static checks still apply to interpreted workloads.

Use `workload.py check-locality-fitness` on the source/config-bound design model.
It checks typed units, cache/measurement assumptions, placement/reuse declarations
and regression bindings. See [the locality fitness contract](locality-fitness-contract.md).
The repository's [Workload Fitness CI](../../.github/workflows/workload-fitness.yml)
runs static correctness checks before compilation, then offline counterexamples and
CLI regressions. Both new contract modules require 100% statement/branch coverage.
This exercises the checkers; each implementation still needs the actual-path tests
below and must not claim a deployed performance pass from this CI result.
Use `check-production-limits` for actual limiter evidence and `source_wait_report.py`
for explicitly timed intervals without overlap double-counting.

Implementation owners must add focused counterexamples to their actual paths:
appending one compatible result must not reread all prior frame bytes; unchanged
reuse must make no decode/model calls; independent ready input must not wait for a
full batch; per-chunk execution must reuse the staged original/model; changed source
or profile must invalidate the affected cache. Test the behavior, not a string in
the documentation. Static manifests and referenced tests do not prove those tests
ran or that a deployment adopted the checked code.

Runtime checks are reserved for remaining facts: actual cache hit/miss behavior,
disk/network/service latency, effective throughput, peer impact and deployment
identity. Do not reboot, drop a protected baseline, rerun expensive extraction or
launch an unneeded benchmark merely to produce a receipt. Preserve the running
baseline and measure useful new work while adopting the improvement.
