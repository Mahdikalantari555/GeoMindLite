# Spec Delta — gateway-core

## Purpose

Defines the HTTP conventions every GeoMindLite endpoint shares: the error
envelope, health reporting, background-job execution and inspection, the
server-sent event bus, and the security defaults (loopback binding, optional
bearer token, CORS, input redaction). Later capability changes add routes
that MUST follow these contracts without redefining them.

## ADDED Requirements

### Requirement: Uniform error envelope

Every failed request SHALL return a JSON body of the form
`{error: {code, message, detail?}}` with a correct HTTP status. Validation
failures (422) SHALL NOT echo submitted input values in `detail` — field
names and messages only. Unhandled exceptions SHALL become `internal_error`
with a correlation id in the envelope and full detail only in server logs.

#### Scenario: Validation error shape
- **WHEN** a request body violates the route's schema (e.g. a missing required field)
- **THEN** the response is 422 with an envelope whose `code` is `validation_error`, listing field paths and messages, and containing no submitted values

#### Scenario: Unhandled exception redaction
- **WHEN** a route raises an unexpected exception
- **THEN** the client receives 500 with `internal_error` and a correlation id, while the traceback appears only in server logs

#### Scenario: Unknown route
- **WHEN** a client requests an undefined path under /api/v1
- **THEN** the response is 404 with the same envelope shape

### Requirement: Health reporting

The gateway SHALL expose an unauthenticated health endpoint outside the API
prefix reporting process version, workspace readiness, and search-readiness
(full / degraded), so operators and the frontend can probe the stack without
touching data endpoints.

#### Scenario: Healthy stack
- **WHEN** the gateway is running with a ready workspace
- **THEN** health reports ok:true with version and readiness flags

#### Scenario: No workspace yet
- **WHEN** the gateway runs before a workspace is created
- **THEN** health still answers ok:true for the process with workspace ready:false

### Requirement: Background jobs

Long operations SHALL run as background jobs: the initiating request
returns `202` with `{job_id}` immediately, `GET /api/v1/jobs/{id}` reports
`{status, progress, result|error}`, and the registry publishes
id/status/progress events on the event bus. Terminal failure SHALL expose a
stable machine-readable `code` (never raw exception text); full exception
detail stays in server logs.

#### Scenario: Accepted job returns immediately
- **WHEN** a client submits an operation implemented as a background job
- **THEN** the response is 202 with a job_id while the operation continues

#### Scenario: Job lifecycle visible
- **WHEN** a client polls a submitted job until completion
- **THEN** status transitions observed include running and succeeded, and the final response carries the typed result

#### Scenario: Failed job hides internals
- **WHEN** a job raises an unexpected exception
- **THEN** the job record carries a stable error code and correlation id, and raw exception text is only in server logs

### Requirement: Bounded job registry

The job registry SHALL be bounded: when full it SHALL evict the OLDEST
terminal job and SHALL NEVER evict a running job. Progress updates arriving
from worker threads SHALL be synchronized with registry reads.

#### Scenario: Registry bound
- **WHEN** more jobs complete than the registry bound allows
- **THEN** the oldest terminal jobs are evicted and every running job remains inspectable

### Requirement: Server-sent event bus

The gateway SHALL expose `GET /api/v1/events` as an SSE stream. Job events
SHALL carry only job id, status, progress, and error code — never result
payloads or exception text. The stream SHALL emit heartbeats so proxies and
clients can detect liveness, and SHALL isolate subscriber failures so one
broken client cannot disrupt publishers or other subscribers.

#### Scenario: Job progress reaches subscribers
- **WHEN** a background job progresses
- **THEN** SSE subscribers receive an event with job id, status, and progress fields only

#### Scenario: Heartbeats and isolation
- **WHEN** a subscriber disconnects abruptly while another listens
- **THEN** the remaining subscriber keeps receiving events and heartbeats, and the publisher is unaffected

### Requirement: Security defaults

The gateway SHALL bind to loopback by default and SHALL accept an optional
static bearer token (`GEOMINDLITE_API_TOKEN`); when set, all `/api/v1`
routes except health REQUIRE it. CORS origins SHALL default to the local
dev origins and be overridable by environment. SSE stream SHALL enforce the
same token rule.

#### Scenario: Loopback default
- **WHEN** the server starts with no bind configuration
- **THEN** it listens on 127.0.0.1 only

#### Scenario: Token enforcement
- **WHEN** GEOMINDLITE_API_TOKEN is set and a request lacks the bearer token
- **THEN** the API responds 401 with the error envelope; health remains reachable without a token

#### Scenario: CORS override
- **WHEN** the CORS origin environment variable is set
- **THEN** responses allow exactly the configured origins and no others
