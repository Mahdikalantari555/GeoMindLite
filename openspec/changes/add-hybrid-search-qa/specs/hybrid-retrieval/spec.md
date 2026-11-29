# Spec Delta — hybrid-retrieval

## Purpose

Answer-relevant knowledge access: fuse full-text and vector retrieval into
one ranked, provenance-bearing hit list over live (non-deleted) content.

## ADDED Requirements

### Requirement: Hybrid fusion

Search SHALL query FTS5 (sparse) and the vector index (dense) independently,
then fuse by Reciprocal Rank Fusion (k=60). The fused list SHALL union hits
from both channels; each hit SHALL carry its per-channel similarity
components when present (BM25-derived sparse score mapped by s/(1+s);
dense cosine derived from normalized-vector L2, clamped to [0,1]).

#### Scenario: Lexical match reaches sparse channel
- **WHEN** a query shares distinctive words with a segment
- **THEN** that segment appears in the fused results even without semantic proximity

#### Scenario: Semantic match reaches dense channel
- **WHEN** a query is phrased differently but semantically close to a segment
- **THEN** that segment appears in the fused results when a vector index exists

#### Scenario: Degraded mode falls back to sparse
- **WHEN** the vector index is unavailable and a search runs
- **THEN** results come from FTS5 alone without error

### Requirement: Relevance scale

Every hit SHALL expose `relevance` on a documented [0,1] scale derived from
its similarity components — never from the raw fused rank value, which is
a small constant-scale number (~1/61 for a top single-list hit). Threshold
semantics (abstention, filters) SHALL compare against this relevance only.

#### Scenario: Relevance comparable across queries
- **WHEN** two queries return their top hits
- **THEN** both relevance values lie in [0,1] and a fixed threshold (e.g. 0.5) behaves consistently across them

### Requirement: Live-content only with provenance

Search SHALL exclude soft-deleted assets. Each hit SHALL carry the full
provenance pointer set: segment id, revision id, digest, asset id and
title, source path, segment type, and locator.

#### Scenario: Deleted content not searchable
- **WHEN** an asset is soft-deleted and a query matches its segments
- **THEN** those segments do not appear in results

#### Scenario: Provenance chain resolvable
- **WHEN** any hit is returned
- **THEN** its segment id, revision id, and digest resolve to real rows (machine-checkable)
