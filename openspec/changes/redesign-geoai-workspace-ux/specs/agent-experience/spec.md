# agent-experience Specification

## Purpose

Define streaming, observable and recoverable Agent runs using Vercel AI SDK UI with the existing Python/FastAPI execution plane.

## ADDED Requirements

### Requirement: SDK-compatible streaming

The React chat SHALL use Vercel AI SDK UI for message and stream lifecycle management. FastAPI SHALL adapt Python Agent events to the SDK UI message stream protocol. Agent orchestration and GIS tools SHALL remain in Python.

#### Scenario: Stream assistant output

- **WHEN** the Agent produces text and activity events
- **THEN** the UI incrementally renders assistant text and typed activity data through the SDK client

#### Scenario: Provider failure

- **WHEN** the model provider fails
- **THEN** the stream terminates with a stable error code and the UI renders a recoverable failed state

### Requirement: Per-message activity timeline

Every Agent run SHALL expose a collapsible Timeline associated with its assistant response. Timeline items SHALL include safe tool summaries, state, timestamps, duration and actual progress when available.

#### Scenario: Tool lifecycle

- **WHEN** a tool starts, reports progress and completes
- **THEN** the same timeline item updates through those states and preserves event order

#### Scenario: No measurable progress

- **WHEN** an operation has no measurable workload progress
- **THEN** the UI shows current stage and elapsed time but no fabricated percentage or ETA

### Requirement: Durable Agent runs

The system SHALL persist run identity, lifecycle state and ordered activity events. Client disconnect or page refresh SHALL NOT terminate a running Agent operation.

#### Scenario: Restore after refresh

- **WHEN** a user refreshes while a run is executing
- **THEN** the UI can discover the run, restore its status and replay events from the last acknowledged sequence

#### Scenario: Reconnect without gaps

- **WHEN** a client reconnects with a run ID and last event sequence
- **THEN** the server replays all later persisted events in order before switching to live events

#### Scenario: Server restart during run

- **WHEN** the server restarts while a non-resumable run is active
- **THEN** startup reconciliation marks it interrupted with a stable reason and does not leave it falsely running

### Requirement: Real cancellation

The UI SHALL offer Stop for active runs and the API SHALL propagate cancellation to the owning run/task and any cancellable child job.

#### Scenario: Stop an active run

- **WHEN** the user stops an active Agent run
- **THEN** the backend cancels execution, persists a cancelled terminal state and emits the terminal event

### Requirement: Conversation and activity restoration

The UI SHALL restore persisted conversation messages and associate historical activity with the corresponding run. Existing conversations without run metadata SHALL remain readable.

#### Scenario: Open an older conversation

- **WHEN** a user opens a conversation created before the run model
- **THEN** user and assistant messages render normally and the timeline is absent or marked unavailable without error
