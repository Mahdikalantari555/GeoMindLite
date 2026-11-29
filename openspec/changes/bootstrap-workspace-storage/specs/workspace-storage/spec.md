# Spec Delta — workspace-storage

## Purpose

Owns the durable local knowledge container: workspace lifecycle on disk,
single-writer SQLite storage with atomic migrations, content-addressed
object storage, and governed settings including secret indirection. Every
later capability (ingest, retrieval, QA, scenes, agent) persists through
this capability's contracts.

## ADDED Requirements

### Requirement: Workspace lifecycle

The system SHALL provide exactly one active workspace, created at a user
supplied directory. The workspace directory SHALL contain the SQLite
database, a content object directory, and a settings file. Creating a
workspace in a non-empty directory without an existing GeoMindLite database
SHOULD require explicit overwrite confirmation.

#### Scenario: Initialize a fresh workspace
- **WHEN** a client requests workspace creation at `<dir>` and `<dir>` does not contain a GeoMindLite database
- **THEN** the system creates the database, object directory, and settings file, and reports workspace status as ready with the resolved path

#### Scenario: Refuse ambiguous creation
- **WHEN** the target directory already contains a GeoMindLite database and the request does not explicitly allow overwrite
- **THEN** the system fails with error code `workspace_exists` and changes nothing

#### Scenario: Status of an uninitialized root
- **WHEN** a client requests workspace status before any workspace was created
- **THEN** the system reports not-configured state without creating files on disk

### Requirement: Single-writer SQLite discipline

All writes to the workspace database SHALL be serialized behind one lock;
readers SHALL NOT block on the writer beyond SQLite's own WAL semantics.
The gateway SHALL run as a single process (single uvicorn worker) so the
invariant holds. The database SHALL run in WAL mode with foreign keys
enabled, connecting with a busy timeout.

#### Scenario: Serialized concurrent writes
- **WHEN** two write operations are issued concurrently against the workspace
- **THEN** they execute one after the other, both commit fully, and neither observes a partially applied write from the other

#### Scenario: Readers proceed during a write transaction
- **WHEN** a long write transaction is open and a read request arrives
- **THEN** the read is served from the WAL snapshot without waiting for the write to commit

### Requirement: Atomic versioned migrations

The schema SHALL be created and evolved only through versioned migrations
recorded in a metadata table. Each migration SHALL apply its DDL and its
version-bookkeeping inside ONE transaction; a failure at any statement
SHALL leave schema and version unchanged. Applying migrations SHALL be
idempotent and SHALL run before the workspace accepts requests.

#### Scenario: Fresh initialize applies all migrations
- **WHEN** a new workspace is created
- **THEN** all migrations apply in order and the recorded version equals the highest defined migration

#### Scenario: Failed migration leaves no partial state
- **WHEN** a migration statement fails mid-application
- **THEN** the transaction rolls back, the recorded version stays at the previous value, and the workspace reports storage-unavailable with the migration error

#### Scenario: Re-opening an up-to-date workspace
- **WHEN** the workspace opens with the recorded version already at the highest migration
- **THEN** no DDL executes and the workspace opens ready

### Requirement: Full-text and vector search readiness

The storage layer SHALL expose SQLite FTS5 and the sqlite-vec extension to
every connection, so later capabilities can create virtual tables without
per-feature extension plumbing. When sqlite-vec is unavailable the system
SHALL start degraded: FTS5 works, vector tables are unavailable, and status
reports the degraded fact.

#### Scenario: Extensions available
- **WHEN** a workspace opens on a build with sqlite-vec installed
- **THEN** FTS5 and vector functions both resolve and status reports search readiness as full

#### Scenario: Degraded without vector extension
- **WHEN** sqlite-vec cannot be loaded
- **THEN** the workspace still opens with FTS5 available and status reports vector search unavailable

### Requirement: Content-addressed object store

Every stored object SHALL be addressed by its SHA-256 digest and kept under
the workspace object directory as `<sha256>` with a two-level directory
prefix for filesystem comfort. Writing an object SHALL be write-once:
writing content whose digest already exists SHALL succeed by keeping the
existing object and MUST NOT rewrite bytes. Object bytes SHALL never be
modified or deleted through normal operation; deletion belongs to an
explicit maintenance contract (not defined in v1).

#### Scenario: Store new content
- **WHEN** content is stored whose digest has no existing object
- **THEN** bytes are written under the digest path and the digest is returned, and re-reading returns identical bytes

#### Scenario: Deduplicate identical content
- **WHEN** the same content is stored twice
- **THEN** the second write returns the same digest and does not duplicate bytes on disk

#### Scenario: Corrupt write detected
- **WHEN** a stored object's bytes on disk no longer hash to its digest during verification
- **THEN** the object reports as corrupt rather than silently returning wrong content

### Requirement: Settings persistence and strictness

Workspace settings SHALL persist as plain values in the settings file.
Settings SHALL reject unknown fields on both write and load. The settings
API response SHALL be produced from a whitelist model, never raw
serialization.

#### Scenario: Unknown field rejected
- **WHEN** a settings update or loaded file contains an unrecognized field
- **THEN** the operation fails with a validation error instead of silently storing it

### Requirement: Secret indirection

LLM credentials SHALL never be persisted to the database or settings file
and SHALL never appear in any API response, log line, or validation error
detail. Settings SHALL store only the NAME of the environment variable
holding the API key (default `GEOMINDLITE_LLM_API_KEY`). A runtime key
submitted via the settings API SHALL be applied to the named process
environment only, and the variable name SHALL match the allowlist pattern
`GEOMINDLITE_[A-Z0-9_]+`.

#### Scenario: Apply a runtime key
- **WHEN** a settings update supplies `llm_api_key` with a matching variable name
- **THEN** the process environment variable is set, subsequent LLM calls read it, and no response or persisted artifact contains the key value

#### Scenario: Reject disallowed env name
- **WHEN** a settings update supplies `llm_api_key_env` that does not match the allowlist pattern
- **THEN** the update fails with error code `invalid_key_env` and nothing changes

#### Scenario: Settings response is secret-free
- **WHEN** any settings response is returned
- **THEN** it contains the env-var NAME but no key value

### Requirement: Blocking calls stay off the event loop

Storage operations invoked from async request handlers SHALL run in a
worker thread, so the event loop is never blocked by SQLite I/O.

#### Scenario: Storage call during request handling
- **WHEN** an async route performs a storage operation
- **THEN** the operation executes in a threadpool and the event loop remains responsive to concurrent requests
