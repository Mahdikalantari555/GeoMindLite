# Proposal — add-hybrid-search-qa

## Why

Ingested knowledge is inert until it can be queried. This change delivers the
product spine's payoff: hybrid retrieval (FTS5 sparse + sqlite-vec dense,
RRF-fused) and cited answers — every claim maps to a real segment or the
system abstains. Ported from GeoMind's hardened retrieval/qa modules
(fusion.py incl. the M-059 relevance fix, citation.py machine enforcement).

## What Changes

- Migration 0003: `answer` and `citation` tables (provenance tail:
  answer → citation → segment).
- Retrieval service: sparse (FTS5 bm25, rank-ordered) + dense (vec KNN,
  cosine derived from L2 on normalized vectors) + RRF fusion; deleted
  assets excluded; fused hits carry provenance (asset, revision, locator).
- `POST /api/v1/search` `{query, k?}` → fused hits with relevance on a
  documented [0,1] scale.
- QA service: `POST /api/v1/ask` `{question}` → retrieves, packs context as
  [S#] blocks wrapped in untrusted markers, calls the configured
  OpenAI-compatible LLM, enforces citations (unknown/out-of-range keys are
  dropped; zero valid citations ⇒ abstain `citation_required`), persists
  answer + citations. No LLM configured ⇒ abstain `llm_unconfigured`
  (evidence still returned); no hits ⇒ abstain `no_evidence`.
- LLM backend: httpx client over `llm_api_base_url` + `llm_model_id`,
  key read at call time from `os.environ[llm_api_key_env]` (never logged).
- `GET /api/v1/answers/{id}` for persisted answers with citations.

## Capabilities

### New Capabilities

- `hybrid-retrieval`: sparse+dense fusion, relevance scale, deleted-asset
  exclusion, provenance-bearing hits.
- `cited-qa`: ask flow, citation enforcement, abstention modes, answer
  persistence.

### Modified Capabilities

(none)

## Impact

- Code: `src/geomindlite/retrieval/`, `src/geomindlite/qa/`, routers
  `search.py`, `ask.py`; migration 0003; settings already carry LLM fields.
- Dependencies: none added (httpx present).

## Non-goals

- No streaming token responses (SSE chat comes with the agent change).
- No reranker models, no query rewriting, no conversation memory in /ask
  (single-turn; agent chat owns multi-turn later).
- No hybrid weight tuning surface; fixed RRF k=60.
