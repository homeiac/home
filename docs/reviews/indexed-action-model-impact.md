# Existing-model qualification impact

The pre-implementation framework evaluation remains the original recorded decision.
The following runtime qualification selects an installed model variant within that
same existing-service design, rather than adding a framework or service.

- Initial qwen3.5:4b warmup timed out; qwen3:4b loaded on CUDA but its first prompt
  timed out. Both requests were observed cancelled, with the runner idle afterward.
- A bounded qwen3:4b probe with per-request `num_batch=32`, `num_thread=2` completed
  in 13.83 seconds, including 12.93 seconds load. JSON-schema response was valid.
  `/api/ps` reported `size_vram=4912547102`, matching the loaded model size.
- This establishes that the selected request can execute on the GPU; it does not
  establish the cause of the previous stall or semantic classification accuracy.
- Selected installed model: `qwen3:4b`, digest
  `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
  No model weights were trained locally. Exact pretraining membership is unknown.
- Probe receipt is retained on Piglet in
  `/var/lib/household-video/coordinator-v1/action-slice-probes/00418c94131ae94796bd774abfcda59a5cbc87898ee609232a82b496111bc46d/result.json`.

All input preparation reads existing indexed observations and their existing
source-bound manifests. It reads no media pixels, decodes no video, and does not
reindex or rerun face/pose extraction. Scene summaries remain whole-video machine
context; they are neither per-track scene bindings nor independent action truth.
