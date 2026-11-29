# Tasks — add-hybrid-search-qa

## 1. Migration + retrieval core

- [x] 1.1 Migration 0003: `answer`, `citation` tables.
- [x] 1.2 `retrieval/fusion.py`: port `rrf_fuse` + relevance components.
- [x] 1.3 `retrieval/search.py`: `hybrid_search(workspace, query, k,
      embedder)` — sparse FTS, dense KNN (space-filtered), fusion,
      deleted-asset exclusion, provenance join; degraded sparse-only path.
- [x] 1.4 Tests: RRF math, relevance scale, deleted exclusion, degraded
      fallback, provenance resolvability (fixture corpus via pipeline).

## 2. QA service + LLM backend

- [x] 2.1 `qa/llm.py`: OpenAI-compat backend (httpx, env key, 30s timeout),
      `llm_configured(settings)`, `LLMUnavailable`.
- [x] 2.2 `qa/prompts.py`: system prompt (untrusted markers, [S#] rules) +
      context packing.
- [x] 2.3 `qa/service.py`: `ask(...)` — retrieve → abstain gates
      (no_evidence, llm_unconfigured) → call LLM → parse/map/validate
      citations → persist answer+citations in one txn → AskResult.
- [x] 2.4 Tests: fake LLM (monkeypatched backend) grounded answer with
      citations; no-citation → citation_required; no hits → no_evidence;
      no LLM → llm_unconfigured with evidence; LLM failure →
      llm_unavailable; fabricated keys dropped; answer/citation persistence
      resolvable.

## 3. Routes

- [x] 3.1 `POST /api/v1/search` (query, k) → hits; `POST /api/v1/ask`
      (question) → AskResult; `GET /api/v1/answers/{id}` (+404).
- [x] 3.2 Integration tests: search route on seeded corpus; ask flow with
      fake LLM via app state; 404 envelopes.

## 4. Verification

- [x] 4.1 `uv run pytest` green; ruff clean; README updated.
- [x] 4.2 Machine check: every persisted citation resolves to a segment
      with locator (dedicated test, like GeoMind's benchmark invariant).
