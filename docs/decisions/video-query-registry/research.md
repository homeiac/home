# Natural-language video query registry: reuse evaluation

Evaluated 2026-12-06 for the user's clarified contract: clients send natural language;
the service returns results (supported, best effort with omissions, or not possible),
a stable query ID/revision and parameters. A separate execution endpoint reuses a
registered definition without inference. Keep existing lookup/catalog endpoints
model-free and media database access read-only.

Capability searches covered natural-language structured output, deterministic nested
predicates, durable versioned definitions, and source-current saved-media joins.

- PostgreSQL 16's official JSON documentation describes SQL/JSON paths, boolean
  predicates, variables and `jsonb_path_exists`. Use the native parser and evaluator
  with bound parameters and a read-only transaction; do not accept generated SQL.
  PostgreSQL transactions, unique constraints and compare-and-swap updates provide
  the registry's persistence and revision control. Existing deployment already uses
  PostgreSQL, JSONB and psycopg.
  <https://www.postgresql.org/docs/16/functions-json.html>
- llama.cpp's official server documentation provides OpenAI-compatible chat and
  schema-constrained JSON response formats. The existing Bonsai client in the
  private working checkout (`rough-vision/bonsai_scope.py`) already sends this format
  to `photo-bonsai` as `bonsai-27b`, temperature zero, thinking disabled. Reuse that
  wire contract and existing runtime; add no model deployment or worker changes.
  <https://github.com/ggml-org/llama.cpp/tree/master/tools/server>
- LangChain's official query-construction guide covers natural-language translation
  to structured metadata filters and SQL. It is a maintained alternative for the
  compiler layer. Its generic adapters still require application-owned source joins
  and registry policy; direct integration with the already deployed constrained
  model and native PostgreSQL evaluator needs fewer adapters here. This is an
  adoption/operational choice, not a claim that LangChain cannot be extended.
  <https://www.langchain.com/blog/query-construction>
- The existing reader binds publications to source SHA and binding digest, and
  attaches saved context. Reuse those joins for a lightweight searchable projection;
  no second canonical media store. Recorded/saved evidence must not be presented as
  new visual verification or current Immich metadata when only snapshots are read.

Selected integration: existing reader/source joins + llama.cpp constrained output +
PostgreSQL JSONPath, transactions and versioned rows. Application glue binds these
existing capabilities to the API and validates parameters. No custom predicate
engine, arbitrary-SQL generator, vector store, queue or model scheduler is needed.
Revisit if required semantic recall needs embeddings or source relations absent
from retained evidence. Unknown/unobservable conditions return best effort with
explicit omissions or not possible, never an unfiltered fallback.

Validation must include a native PostgreSQL boolean/parameter probe; malicious
parameter literals; invalid paths and missing fields; registry reuse/update and
concurrent revision conflicts; model abstention; real Bonsai compilation; actual
private corpus results; and continued model-free exact lookup parity.
