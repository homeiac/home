# Finishing a Face Backfill with Daft

Late in a video face backfill, one long video still had thousands of retained frames to process. The dispatcher had 12 batch slots, but its one-batch-per-video policy gave that video only one slot. Other unfinished videos were on retry cooldown. Grafana showed more than two hours of runnable work at the recent save rate.

## Give the long video more than one batch

The dispatcher still owns one attempt per video. Within that attempt, it can now start several Daft subprocesses over disjoint ranges of up to 12 retained frames. Each batch has its own receipt and publishes its results as soon as Immich has provided the required evidence. The dispatcher reserves a slot for each unfinished video when capacity permits. It uses spare capacity for videos that are ready to run and accounts for batches still in flight before starting more. Future runs make this allocation automatically.

Batch boundaries are fixed to the retained-frame manifest. On retry, the dispatcher reads the current source and its saved evidence, skips verified frames, and reuses native frame identities. A batch that is still waiting on Immich goes on cooldown independently. The same video can keep making progress in other ranges.

## Measure saves at the end of the pipeline

We changed the batch admission layer while the existing dispatcher kept running. Across matched two-minute windows, source-current saves went from 24 frames to 81, or from 12 to 40.5 frames per minute. When more videos became runnable, we redistributed the extra slots across three of them. In a separate pair of matched windows, saves rose from 66 to 77 frames per minute. Both checks verified that the extra batches produced native receipts. The rate depends on how many batches are runnable and how quickly Immich serves them.

The run also exposed a backlog with a different cause. Some old Immich detection jobs were marked complete in the queue while the corresponding assets had no native detection marker. We replayed a small set through Immich's native queue and verified that the markers appeared. The normal backfill then picked up recognition and verification. A dashboard can show steady progress on runnable frames while held frames still need attention. Keeping those counts visible makes the estimate easier to interpret.

The run finished with all 320,943 retained frames in scope verified and zero held. A separate PostgreSQL check confirmed that every retained frame on the last two videos had a current completion receipt.

The rollout and verification steps are in the [backfill fleet runbook](../runbooks/video-backfill-fleet.md).
