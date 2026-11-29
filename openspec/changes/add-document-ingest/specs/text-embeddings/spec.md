# Spec Delta — text-embeddings

## Purpose

Local, free text embedding for retrieval: one ONNX provider by default with
a deterministic zero-network fallback, strict space identity so indexes are
never silently mixed across models.

## ADDED Requirements

### Requirement: Provider selection and space identity

The active embedding provider SHALL be selected from workspace settings
(`onnx` default, `hashing` fallback). Every embedding SHALL record its
`space_id` — provider + model + dimension (e.g. `text.onnx.all-MiniLM-L6-v2.384`).
Vectors from different spaces SHALL never be mixed in one query space.

#### Scenario: Default provider
- **WHEN** a fresh workspace ingests with default settings and the ONNX model is available
- **THEN** embeddings carry the ONNX space id with dimension 384

### Requirement: Space mismatch fails loudly

If the configured provider/model changes such that the space differs from
existing vectors, ingest and query SHALL fail with
`embedding_space_mismatch` (explicit reindex required) rather than
combining incompatible vectors.

#### Scenario: Model change requires explicit migration
- **WHEN** the workspace embedding model is changed after segments exist
- **THEN** the next ingest/query fails with `embedding_space_mismatch` until a reindex is performed

### Requirement: Offline and degraded behavior

With `offline: true`, the ONNX provider SHALL work only from the local
model cache and SHALL fall back to the hashing provider when no cached
model exists (reporting degraded in workspace status). Network fetch of
model weights SHALL only happen when not offline.

#### Scenario: Offline without cache
- **WHEN** offline is true and no ONNX model is cached
- **THEN** ingest proceeds with hashing embeddings and status reports degraded search readiness

#### Scenario: Offline with cache
- **WHEN** offline is true and the model was previously downloaded
- **THEN** ONNX embeddings are produced with no network access

### Requirement: Deterministic fallback

The hashing provider SHALL be a pure function of text: same input text
SHAL always produce the same vector (fixed dimension, L2-normalized) across
processes and platforms, making tests reproducible and zero-network
operation possible.

#### Scenario: Hashing determinism
- **WHEN** the same text is embedded twice by the hashing provider in different processes
- **THEN** both vectors are identical

### Requirement: Embedding persistence and reuse

Persisted embeddings SHALL store the vector (float32), model id, dimension,
and a content checksum. Re-embedding identical text within the same space
SHALL reuse the stored vector (checksum match) rather than recomputing.

#### Scenario: Identical segment reuses vector
- **WHEN** two ingests produce segments with identical text in the same space
- **THEN** the second segment references the stored vector without a second model call
