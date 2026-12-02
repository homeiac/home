# Native server indexing activation

Registered 2026-12-02 after direct user instruction to start native work before pod-agent maintenance. Earlier pod-agent work did not start indexing and is not credited here.

## Outcomes and current evidence

- IDX-START (required, root owner): boot-enabled server index owner processes actual native accepted partitions and exposes a coherent queryable revision. Baseline: no index service/head/projection on Still, 2775 pending outbox events, 41 descriptor files present and 2734 absent. Verify PID/service plus indexed event, query row/partition and frame hash; installation alone fails acceptance.
- IDX-COVERAGE (required, open): preserve all 3974 accepted/reused jobs and missing historical evidence, migrate retained artifacts to durable server storage, drain eligible outbox and verify full coverage. No missing artifact is treated as zero or completed indexing. Mac is an optional one-time artifact source, never the controller.
- VIDEO-78 (required, open): retain the frozen 78 identities and recover through native ownership/version/cleanup fences; not closed by indexing setup.

## Bounded reuse/design admission

Reuse deployed acceptance_index/bootstrap/apply_one/resolve_revision without changing data contracts, native source authorization, positive cleanup or per-source content verification. Existing migration positively reaped old writers; server has no legacy projection files or index head. Initial empty server projection does not replace the retained Mac projection. Existing outbox and jobs remain intact; missing descriptors become explicit native held events, not discarded results. The 1199 historical pre-outbox accepted records still require artifact migration and verified index registration; starting this service does not claim their coverage.

One native index owner consumes already prepared per-source deltas, publishes each revision atomically and retains sole-owner/publication fencing. Existing extraction/source/adopter services remain untouched. Boot-persistent systemd service, exact source hash, unit and idempotent installer are delivered by a Flux-managed Job and reconcile CronJob. Installer does not restart a matching active release. No namespace/agent-policy workaround is involved.

## Verification and gates

Focused wrapper tests must cover refusal to bootstrap over existing legacy files and native validation/missing-artifact behavior; independent PR review covers final code before activation. Native readback must show a committed index revision, indexed event, real query partition and matching retained frame hash. Mark missing files, first-run failures and remaining coverage explicitly. Rollback stops only the new index service and preserves all queue/history/revision files; no worker cancellation or queue reset.
