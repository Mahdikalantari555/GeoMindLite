# Spec Delta — agent-chat

## Purpose

Chat on the map: a budgeted agent loop that calls tools (built-ins +
plugins), streams its progress over SSE, cites memory evidence, persists
conversation history, and never follows instructions hidden in tool output.

## ADDED Requirements

### Requirement: Budgeted tool-call loop

The agent SHALL iterate plan→tool-call rounds bounded by wall-clock and
tool-call budgets (defaults: 8 iterations, 25 tool calls per turn).
Budget exhaustion SHALL end the turn with a partial answer, not an error.
When the model returns no tool calls, its text SHALL become the final
assistant message.

#### Scenario: Tool round-trip
- **WHEN** the model requests a tool call
- **THEN** the tool executes, its result is appended as a tool message, and the loop continues within budget

#### Scenario: Budget exhaustion ends gracefully
- **WHEN** the iteration budget is spent mid-task
- **THEN** the turn ends with the last available model text and a `done` event (no 500)

### Requirement: Untrusted tool output

Every tool result SHALL be wrapped in `<untrusted_tool_output>` markers
before entering the model message stream, and the system prompt SHALL
instruct the model to treat that content as data only
(prompt-injection defense, audit S-022).

#### Scenario: Adversarial document text
- **WHEN** an ingested document contains instructions and the agent searches it
- **THEN** the model receives the text wrapped as untrusted data with explicit do-not-follow rules in the system prompt

### Requirement: SSE turn events

`POST /agent/chat` SHALL stream `text/event-stream` events for one turn:
`status` (stage changes), `tool_call` (name + args), `tool_result` (name +
truncated result), `message` (final assistant text), `map_action`
(structured UI commands like focus bounds), and `done`. Event payloads
SHALL never include raw exception text (stable codes only).

#### Scenario: Tool cards drive the map
- **WHEN** the agent calls `roi_create` and `map_focus`
- **THEN** the stream carries `tool_result` and `map_action` events the frontend can render and act on

#### Scenario: Errors are typed
- **WHEN** the LLM endpoint fails mid-turn
- **THEN** an `error` event carries a stable code and the turn closes with `done`

### Requirement: Conversation persistence

Conversations and turns (user, assistant, tool) SHALL be persisted with
timestamps and tool-call metadata. `GET /agent/conversations` SHALL list
conversations newest-first; `GET /agent/conversations/{id}` SHALL return
the ordered turn history; unknown ids SHALL 404.

#### Scenario: History survives reload
- **WHEN** a chat completes and the conversation is fetched
- **THEN** user and assistant turns are present in order

### Requirement: Built-in tool coverage

The agent SHALL expose: memory search with [S#]-keyed hits, document
ingest, full cited-answer flow, ROI creation, scene search, scene download
(job id), map focus, and workspace-sandboxed file read. Path-taking tools
SHALL resolve within the workspace root only; escapes SHALL fail with
`path_outside_workspace`.

#### Scenario: Sandbox holds
- **WHEN** the agent reads a path outside the workspace root
- **THEN** the tool fails with `path_outside_workspace` and nothing is read
