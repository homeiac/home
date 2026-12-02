# Piglet household dispatch

Still-fawn owns preparation, native claims, retries, acceptance and indexing.
Piglet VM105 uses its existing qualified CUDA runtime and the existing guest-agent
transport. The Mac is an optional executor and is not required by this backend.

`scripts/photos/server-dispatch/enable_piglet.py` verifies the original two-chunk
GPU qualification, all retained runtime hashes and a freshly reproduced execution
profile before preparing configuration. `--activate` gracefully replaces only the
Still dispatcher, takes its existing journal lock, preserves every parent and child,
and adds Piglet's backend/profile to the configuration binding. Remote model units
receive no signals. The initial offer is the two concurrent workers already tested;
it is not a measured maximum capacity.

The actual activation receipt is stored on Still under
`piglet-runtime/dispatch-d79ef3d5be420da3/activation-1796231492339878672`.
Generated qualification and activation do not count as household computation.
`status.py` reports current assignments and service selection separately.

The optional Mac fetch command now supplies the same pinned Python dependency path
as its server service. Nine actual household chunk processes were independently
observed decoding or running person detection at epoch1796231531.621314.

The photo-enrichment Kustomization failed because source recovery was listed under
`configMapGenerator` instead of `resources`. The corrected complete manifest builds
successfully. The index installer Job has a new immutable name so its ConfigMap
reference can change without attempting to mutate a completed Job template.
