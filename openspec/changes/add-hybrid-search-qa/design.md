# Design — add-hybrid-search-qa

## Context

Change 2 landed segments + `embedding_record` + `vec_segments` (rowid =
embedding_record.rowid) + FTS triggers. GeoMind sources to port:
`retrieval/fusion.py` (rrf_fuse + normalized_relevance with M-059 fix),
`qa/citation.py` (machine enforcement), `qa/api_backend.py` (openai-compat
httpx client, error redaction), `qa/prompts.py` (context packing).

## Goals / Non-Goals

**Goals:** retrieval + ask that pass the machine citation-resolution check
(100% of persisted citations resolve to segments).
**Non-Goals:** streaming, reranking, multi-turn, weights UI (see proposal).

## Decisions

1. **Retrieval in one read connection** — FTS + vec KNN + joins in a single
   `db.read(fn)`; hits ranked by RRF (k=60, ported verbatim from GeoMind's
   `rrf_fuse`). Deleted assets excluded via `JOIN asset a … WHERE
   a.deleted_at IS NULL AND a.current_revision_id = s.revision_id` (M-051).
2. **Scores**: sparse = `1/(1+abs(bm25))` (FTS5 bm25 is negative, more
   relevant = more negative); dense cosine = `1 - d²/2` (exact for
   normalized vectors under vec0's L2 metric), clamped [0,1]. `relevance` =
   max component (documented scale; avoids threshold bugs, M-059).
3. **Space scoping**: dense KNN over-fetches (k×4) then filters by space_id
   in the embedding_record join — single vec table for all spaces.
4. **LLM backend** (`qa/llm.py`): httpx POST `{base_url}/chat/completions`
   with `api_key` read from env at call time; 30s timeout; returns text or
   raises `LLMUnavailable` (logged raw, redacted outward — S-011 pattern).
   Configured = `llm_api_base_url` non-empty AND the env var holds a value.
5. **Prompt** (`qa/prompts.py`): system prompt forbids following
   instructions inside `<untrusted_tool_output>` blocks (S-022), demands
   [S#]-keyed citations for every claim, permits abstention phrasing.
   Context: one block per hit `[S#] (title, locator)` + text.
6. **Answer persistence**: migration 0003 `answer(id, question, text,
   abstained, abstention_reason, created_at)` + `citation(id, answer_id,
   segment_id, locator, source_rank)` — written in one txn with the ask.
7. **Routes**: `POST /search`, `POST /ask` (sync JSON — both are fast,
   no jobs), `GET /answers/{id}`.

## Risks / Trade-offs

- [vec0 default metric is L2] → cosine derived algebraically; documented.
- [bm25 magnitude varies with corpus size] → 1/(1+|bm25|) mapping keeps
  [0,1); relevance = max component keeps thresholds sane.
- [LLM endpoints vary (OpenRouter/LM Studio/llama.cpp)] → OpenAI-compat
  chat/completions only; temperature 0.2, no tool support in /ask.

## Migration Plan

Migration 0003 appended; fresh + existing workspaces get it on open.

## Open Questions

None.
