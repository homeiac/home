# Cricket B01 readiness preflight

Date: 2026-11-28 (America/Los_Angeles). Issue: [#250](https://github.com/homeiac/home/issues/250).
Result: **readiness gaps remain; B02/B03 semantic evaluation is not admitted**.

Authority: [manager decision `16da1049`](https://github.com/homeiac/home/blob/16da1049181ee65b400561d68f4a92a3afaf1dd2/docs/reviews/cricket-g4-review-20261128.md)
conditionally accepted [G4 design](../plans/cricket-d1-g4-design-20261128.md) at
`7f741af3bef852e384d0a74718f558242de58226` and separately admitted this bounded
readiness preflight. This record does not advance implementation or full evaluation.

## Scope and observations

Owner preflight began 11:25:25 PST; operational receipts were sealed at 11:31:26 PST
(19:25:25–19:31:26 UTC), within the 30-active-minute owner cap. This elapsed interval
is an upper bound on active operational work, not a measured semantic review time.
M's receipt ends at 19:29:20 UTC; its exact active start was not recorded. Preserve
that limitation rather than invent a precise reviewer duration.

One already-exposed DEV original was selected from the existing 16-source fixture
using metadata order and duration only. Its recorded duration is 0.72 seconds;
that short source cannot establish useful delivery/aftermath coverage. No other
original, HOLD or targeted case was selected for playback. I and M each attempted
the same direct-original navigation once, serially; neither issued a successful
play command or observed played source time. No outcome labels or scoring occurred.

| Prerequisite | Actual observation | Disposition |
| --- | --- | --- |
| Current source/service access | Hostname lookup failed; the exact inventory-listed address reached the same host. Metadata-only inspection found GUI active and the historical dashboard release still selected. Direct original HEAD returned 501; a no-redirect Range 0–0 request returned 206 with `video/quicktime` and byte-range support. Header checker read/saved zero body bytes. | Route access is demonstrated for that scoped original request. HEAD failure is unsupported method, not missing media. No new access grant or service change. |
| Current source correspondence | Current server hash matches the previously saved merged-server hash. Current API hash differs from retained d5 source; current ledger-module hash matches it. Exact hashes retained privately. | Partial source mapping only; no whole-release equivalence, defect claim or named operational owner established. |
| Consistent corrected-ledger copy | Current file metadata found the known resolved ledger, about 1.99 MB, on writable ext4; both WAL and SHM files absent. No SQLite connection was opened. | **Snapshot withheld**, zero copies. Cannot establish the required absence of source-side coordination-file changes. No checkpoint, permission/remount change, immutable-live shortcut, raw main-file copy or deployment helper invocation. |
| I temporal capability | Chrome direct-original navigation aborted; resulting page was blank, then closed. No continuous motion, audio or time controls reached the evaluator. | **Not demonstrated**. Browser transfer bytes were not measured; aborted navigation does not prove zero browser transfer or identify a codec root cause. |
| M temporal capability | Independent same-source Chrome navigation also aborted and left a blank page; tab closed. Motion/audio/time controls and observed source duration all zero. | **Not demonstrated**. Independent receipt retained unchanged. Its missing exact start prevents a precise active-duration claim. |
| Synthetic masking/sealing | Typed allowlist returned only opaque asset ID, media kind, duration and evidence digest. Exact synthetic sealed bytes remained unchanged; sentinel text absent from visible output and four invalid allowed-field substitutions rejected. | V2 passes this narrow mechanical check only. No actual corrected-ledger payload was sealed; end-to-end operational blinding remains unverified. |

The browser observation APIs exposed accessibility/DOM text and still-image
mechanisms; no continuous audiovisual stream was delivered. Player availability,
screenshots, transcripts or model answers would not close this gap. No alternate
source, analytical extraction, ASR, inference, transcoding or derived export was
used to turn a failed capability check into an apparent pass.

## Masking correction and exposure accounting

KI's independent source review found that V1's synthetic checks were followed by
an unrelated structural-inspection tail. It decoded the complete existing album
receipt and the existing inputs JSON referenced by the G1 fixture, then emitted
top-level key names outside the typed allowlist. A separate handle-resolution helper
also decoded those existing metadata files and emitted field names/fixed scope
diagnostics while resolving the selected owner/member handle.

The original V1 helper/report are preserved. Its blanket
`real_proposal_payloads_read=false` assertion is **superseded**, not relied upon as
proof of isolation. The private operation record distinguishes complete file reads,
selected fields consumed and fields actually emitted. No real claim values were
observed in the recorded tool outputs, but **absence of semantic exposure cannot be
certified from key names alone**. An independent custodian must assess that file-level
read roster and source memberships before any future untouched-HOLD eligibility.
This preflight does not clear those memberships for HOLD.

V2 removes the entire unrelated file-read/key-reporting tail. It reads synthetic
fixtures plus the digest-pinned G1 DEV registration metadata only, and writes fresh
synthetic artifacts. KI's source-only recheck confirmed that narrow flaw resolved;
KI did not run the helper or certify operational snapshot/blinding safety. Further
real-payload helper reads stopped after the finding. No production claims were
displayed to finish the check or written into Git.

## Private evidence and exact digests

Private run:
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/g4-readiness/20261128T192525Z/`.
Run subdirectories are 0700, files 0600; finalizer checked the archived entries.
The manifest covers 27 evidence/script files, excluding itself. Source IDs, media
handles, infrastructure access metadata and raw receipts remain private.

| Artifact | SHA-256 |
| --- | --- |
| `readiness.json` | `f973fb6457f5b0413e6d1bda56457111c0af9decc0d664fb1b5f98bf228eafc0` |
| `manifest.json` | `fe8fc8b8a18e4f06926693505e6dae6eee79c696cf137ddbf1f00b7bd7916ba6` |
| `current-metadata.json` | `ab252b9ae400cabc99f10b9f4c2289ad8f4e907a0efcc0e267ce163e07d6764a` |
| `owner-capability.json` | `474e5ff9254f4f06345b9060f7af858ebc909d68e8cfdf02deba778b5186f749` |
| `mentor-capability.json` | `5c8e0946c0fe2fec2b457688e8a27158368c300bfba314838ff535333797900d` |
| `operations-exposure-review.json` | `9ba9a2c71d73cafc0ae30b04fb69e682ce2479d63dad2d0636aa41e4b9266c77` |
| `scripts/masking-v1.py` / `masking-test.json` | `8dbc90e45ad23b9249e215ffb2e4882c4dad3ecbd21c97d48a57cd1e81224022` / `8a0ff82af54810335d5a0dfbb053b58617cb3632cf0b8311d581f5f43fe21742` |
| `scripts/masking.py` (V2) / `masking-test-v2.json` | `e58da4dafbea4061806dfe31faca091521d39fcb25a5e3fb8dc6d14cf5dc4cf6` / `e961551bddf07216d5b48cac27f6c2af7bb58d0ed06898b676231e820c9e368d` |

The operation record is a transcription from actual tool calls/results, not an
automatic full process transcript. It preserves failed commands and the helper
revision limitation; the original patch history also remains in the chat. Original
media bytes were not hashed by this preflight; metadata digests are not source-byte
identity or semantic proof.

## Proposed next scope and unchanged gates

Keep B02/B03 and strict-query implementation closed. I coordinates these concrete
readiness dependencies for a separately named scope:

1. An acknowledged source operator supplies a consistent corrected-ledger export,
   or demonstrates a no-source-write snapshot route. Do not repair permissions,
   create live coordination files or change services just to obtain the copy.
2. An independent custodian assesses V1's file-level exposure roster and prepares
   a bounded masked copy with explicit payload sealing and source-partition history.
   V2's synthetic pass is an input, not a replacement for that assessment.
3. Inspect documented native audiovisual observation capabilities to identify a
   route that actually delivers motion/audio/time controls to both evaluators.
   Any further source playback needs a new bounded admission. A still-frame/model/
   ASR/transcoding pipeline is not an authorized substitute.

No further playback or copy attempt remains active. Preflight-local scripts were
kept outside the repository. No workload implementation, PR #301 change, schema
migration, merge, canonical publication, model/device trial or service/feed/allocation
change occurred. Protected 4 Metal / 3 RTX / CPU 0 and scheduled reservations remain
unchanged. A01–A07 and actual semantic accuracy remain open.
