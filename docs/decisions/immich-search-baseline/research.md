# Immich v3.4.2 native-search baseline

Use Immich's existing metadata search as the first execution backend for the
query registry. Save validated structured requests, resolved identifiers and
explicit execution semantics. Native smart search is a separate, best-effort
visual-ranking backend; it is not a deterministic substitute for metadata
predicates or saved enrichment evidence.

This is source inspection, not a live benchmark. The implementation owner owns
live probes. No production changes or private media reads were performed by this
researcher. Scope is [the confirmed outcome record](scope.md). Public upstream
files and SHA-256 retrieval receipts are archived in
[evidence/primary-sources.json](evidence/primary-sources.json).

## Capability matrix

| Requested capability | v3.4.2 coverage and qualification | Evidence |
| --- | --- | --- |
| List videos using metadata | `POST /api/search/metadata`; `filter.type.eq = VIDEO` | [OpenAPI](https://github.com/immich-app/immich/blob/v3.4.2/open-api/immich-openapi-specs.json) |
| Exact filename / partial filename | `originalFileName.eq` is equality; `like`, `startsWith`, `endsWith` use unaccented ILIKE patterns. `%` and `_` have pattern semantics; do not describe them as literal substring escaping. | [SQL builder](https://github.com/immich-app/immich/blob/v3.4.2/server/src/utils/database.ts) |
| Capture time and place | `takenAt` compares `asset.fileCreatedAt`; resolve natural-language date boundaries/timezones explicitly. City/state/country compare stored EXIF fields, not inferred travel intent or an arbitrary map radius. | [SQL builder](https://github.com/immich-app/immich/blob/v3.4.2/server/src/utils/database.ts) |
| People, tags, albums | ID filters provide `any`, `all`, `none`; resolve names first and preserve ambiguity. Name lookup is not identity proof. | [DTO](https://github.com/immich-app/immich/blob/v3.4.2/server/src/dtos/search.dto.ts) |
| Boolean conditions | Top-level conditions are ANDed with one OR list of conjunctive branches. No nested Boolean tree or general NOT node. Field negations and relationship `none` exist. Bound any DNF expansion; do not silently drop unrepresentable clauses. | [DTO](https://github.com/immich-app/immich/blob/v3.4.2/server/src/dtos/search.dto.ts), [SQL builder](https://github.com/immich-app/immich/blob/v3.4.2/server/src/utils/database.ts) |
| OCR text | `ocr.matches` uses normalized token text with trigram word similarity over existing OCR rows; not an exact transcript predicate. | [SQL builder](https://github.com/immich-app/immich/blob/v3.4.2/server/src/utils/database.ts) |
| Description, rating, file size, flags | Native structured filters exist; description is Immich's stored description, not automatically the custom publication summary. | [DTO](https://github.com/immich-app/immich/blob/v3.4.2/server/src/dtos/search.dto.ts) |
| Natural-language visual search | `POST /api/search/smart`, `query`, optional `language`, plus metadata `filter`; asset embeddings rank by distance. No score threshold or distance is returned by this search response. | [Repository](https://github.com/immich-app/immich/blob/v3.4.2/server/src/repositories/search.repository.ts) |
| Video temporal/audio reasoning | Smart indexing encodes a selected preview image per asset. It does not establish coverage of every video frame, action sequence, speech or audio. | [Smart-info service](https://github.com/immich-app/immich/blob/v3.4.2/server/src/services/smart-info.service.ts) |
| Query-time model calls | Metadata uses database retrieval. Smart text queries call text encoding on cache miss; cache is only a 100-entry in-process LRU. An existing `queryAssetId` reuses that asset's embedding, but is not arbitrary natural-language search. | [Search service](https://github.com/immich-app/immich/blob/v3.4.2/server/src/services/search.service.ts) |
| Complete enumeration | Metadata has `assets.nextCursor`; structured smart is bounded top-K without cursor pagination. `assets.total` is the current result length, not a corpus-wide count. | [Search service](https://github.com/immich-app/immich/blob/v3.4.2/server/src/services/search.service.ts) |
| Saved summaries / transcripts / poses / receipts | Native filter schema has no custom enrichment-stage, transcript-span, pose-joint or source-bound receipt predicates. Indexing those records remains a separate enrichment gap; do not flatten missing evidence into false. | [OpenAPI](https://github.com/immich-app/immich/blob/v3.4.2/open-api/immich-openapi-specs.json) |

Negative comparisons on nullable SQL columns do not include NULL automatically.
For example, “not in city X, including missing city” needs an explicit OR with
`city.eq = null`; do not equate missing metadata with negative evidence.
[SQL semantics](https://github.com/immich-app/immich/blob/v3.4.2/server/src/utils/database.ts).

## Reusable native request contract

Synthetic metadata example, with no household data:

```json
{
  "filter": {
    "type": {"eq": "VIDEO"},
    "takenAt": {
      "gte": "2026-01-01T00:00:00Z",
      "lt": "2027-01-01T00:00:00Z"
    },
    "or": [
      {"city": {"eq": "Example City"}},
      {"originalFileName": {"startsWith": "EXAMPLE_"}}
    ]
  },
  "orderBy": {"field": "fileCreatedAt", "direction": "desc"},
  "size": 50,
  "withExif": true
}
```

Send to `/api/search/metadata`; supply its opaque `assets.nextCursor` as `cursor`
for another page. `size` allows 1–1000. Structured requests cannot mix `filter`,
`orderBy` or `cursor` with deprecated flat fields such as `type`, `takenAfter` or
`page`. Smart example: `{"query":"a dog on a beach","filter":{"type":{"eq":"VIDEO"}},"size":50}`.
[Versioned DTO](https://github.com/immich-app/immich/blob/v3.4.2/server/src/dtos/search.dto.ts).

The registry should retain backend/version, exact normalized request, original
language, resolved name→ID mapping, timezone/date anchors, parameters, revision,
unsupported clauses and approximation reasons. Return `supported` for represented
metadata conditions, `best_effort` for semantic visual ranking or explicit
approved relaxation, and `not_possible` when required evidence has no executor.
An empty valid result is still supported. Deterministic reuse means stable query
meaning, not an immutable result set as the library changes. A strict no-model
execution route must not invoke native smart text search; its cache is not a
durable guarantee. These are integration recommendations, not native Immich
registry features.

## Least-privilege authentication

Use header `x-api-key`. `asset.read` permits metadata and smart search; there is
no narrower search-only permission in these controllers. It remains account
scoped, not a household-global grant. Search scope includes own assets and
eligible partner assets, or access-checked albums. Locked visibility needs an
elevated session; an ordinary API key must not widen that scope.
[Search controller](https://github.com/immich-app/immich/blob/v3.4.2/server/src/controllers/search.controller.ts),
[visibility policy](https://github.com/immich-app/immich/blob/v3.4.2/server/src/utils/search-filter.ts).

Add only the permissions needed by enabled helpers:

| Helper | Route | Permission |
| --- | --- | --- |
| Resolve person names | `GET /api/search/person?name=...` | `person.read` |
| Resolve tag names | `GET /api/tags` | `tag.read` |
| Count metadata matches | `POST /api/search/statistics` | `asset.statistics` |
| Resolve albums / album-confined access | album APIs / album filters | `album.read` where required |
| Inspect own active key | `GET /api/api-keys/me` | Authenticated API key; no additional permission |

These permissions come from the [OpenAPI contract](https://github.com/immich-app/immich/blob/v3.4.2/open-api/immich-openapi-specs.json),
[tag controller](https://github.com/immich-app/immich/blob/v3.4.2/server/src/controllers/tag.controller.ts)
and [search controller](https://github.com/immich-app/immich/blob/v3.4.2/server/src/controllers/search.controller.ts).

Creating a dedicated key is `POST /api/api-keys` with
`{"name":"video-query-reader","permissions":["asset.read"]}`. The caller needs
`apiKey.create` (or an authorized user session). An API key caller can only grant
permissions it already holds; therefore bootstrap requires `apiKey.create` plus
every requested child permission. Do not grant create/update/rotate permissions
to the runtime reader. Creation returns the secret once; provision it outside Git
and redact bodies/logs. This research did not create any keys.
[Key controller](https://github.com/immich-app/immich/blob/v3.4.2/server/src/controllers/api-key.controller.ts),
[delegation enforcement](https://github.com/immich-app/immich/blob/v3.4.2/server/src/services/api-key.service.ts),
[key DTO](https://github.com/immich-app/immich/blob/v3.4.2/server/src/dtos/api-key.dto.ts).

## PostgreSQL and DuckDB gaps

The implementation owner reported source selection of 4,017 rows at ~1.461 s,
latest-publication selection of 4,017 rows at ~2.423 s, and full custom projection
exceeding its 20 s timeout. These are individual observed stages, not a comparable
native-search benchmark and not evidence that PostgreSQL is generally slow.
Native latency, selectivity and recall still require the owner's live probes.

For custom summary/transcript/pose conditions, first measure the enrichment
projection plan and row expansion separately. Candidate improvements are a
source/version-keyed searchable projection, typed frequently-filtered columns,
appropriate latest-publication/source indexes, and GIN full-text or JSONB indexes
for demonstrated predicates. Preserve source checksum, publication identity,
evidence coverage and refresh watermark. Avoid adding indexes to vendor-owned
Immich tables or requiring the reader to write. PostgreSQL supports indexed
`tsvector` search and JSONB predicates; these facilities do not automatically
accelerate arbitrary computed JSONPath projections.
[PG 17 text indexes](https://www.postgresql.org/docs/17/textsearch-indexes.html),
[PG 17 JSONB indexing](https://www.postgresql.org/docs/17/datatype-json.html#JSON-INDEXING).

DuckDB is a candidate for reproducible offline columnar projections and analytical
comparison, not a measured winner here. A snapshot adds freshness, access-scope
and provenance duties. Current DuckDB 2.0 documentation describes embedded
single-process writers, read-only multi-process use, and separate remote/catalog
options. Its FTS extension supports BM25 and optional incremental maintenance;
default indexes do not update automatically. Do not repeat the outdated blanket
claim that all DuckDB FTS indexes require manual rebuild. Pin the actual engine
and extension version before a trial.
[DuckDB concurrency](https://duckdb.org/docs/2.0/connect/concurrency),
[DuckDB FTS](https://duckdb.org/docs/2.0/core_extensions/full_text_search).

Recommendation: qualify the thin Immich metadata adapter first, preserve an
explicit semantic-search mode, and defer another search index until a concrete
custom-evidence predicate and measured plan justify it. The implementation owner
must include this evidence in the separate framework evaluation gate; this report
does not itself claim that gate passed or that native live acceptance passed.

## Implementation evidence and remaining qualification

The service exposes a strict subset of the native filter schema, validated before
registration. It escapes `%`, `_` and backslash for literal pattern parameters;
this is adapter behavior, not native Immich's default pattern behavior. It excludes
trash and preserves Immich account access checks. Locked visibility is rejected
because the dedicated API key cannot satisfy its elevated-session requirement.

Four synthetic Bonsai requests passed after simplifying its output to a concrete
native query and extracting reusable parameters deterministically in Python.
See [the recorded results](evidence/compiler-synthetic.jsonl). These test translation
mechanics and selected meanings, not household retrieval recall. PostgreSQL registry
verification covers exact-text reuse, immutable history, stale-update rejection,
parameter replay without compilation, and no librarian mutation grant on media
schemas: [live synthetic readback](evidence/registry-live.json).

Independent review found unsupported Boolean/ID operators, overly permissive wire
formats, contradictory supported/omission status and stale replay explanations.
All four have regression checks. The runtime media-projection experiment was moved
out of the image; no new media index was created. The public source archive can be
recreated with `evidence/fetch_primary_sources.py` and checked with
`evidence/verify_primary_sources.py`; its manifest is committed, downloaded copies
are ignored to avoid vendoring the full upstream repository contract.

The owner subsequently authorized an account-scoped `asset.read`-only key. Direct
live native qualification passed all six private filename memberships (0.074–0.119 s),
a ten-video metadata page (0.236 s, cursor available), and a ten-video visual page
(21.778 s, bounded and unpaginated): [redacted native receipt](evidence/native-live.json).
An earlier operator-only visual probe timed out at 45 seconds. These timings are
individual observations, not a latency SLO or relevance/recall evaluation.
There is no measured Immich-versus-PostgreSQL or DuckDB comparison. First compare the actual native subset with required saved
summary/transcript predicates; only then benchmark a source/version-keyed PG
projection and an equivalent DuckDB snapshot. Preserve missingness, provenance,
refresh watermarks and account scope in both candidates. Do not change producer
workers or vendor-owned Immich indexes for this trial.

Formal process evidence remains partial: the native-scope framework evaluation
record was assembled after adapter work began, the independent-review assignment
was not sealed as a separate SMART goal before work, and no new service dashboard
or trace readback is claimed. These are open qualification items, not proof of
functional failure and not permission to stop existing services.
