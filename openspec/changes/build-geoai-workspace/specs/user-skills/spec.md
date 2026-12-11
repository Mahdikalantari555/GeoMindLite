# Spec Delta — user-skills

## Purpose

Allow users to create repeatable geospatial workflows through natural-language authoring while ensuring generated skills are declarative, validated, bounded and safe.

## ADDED Requirements

### Requirement: Natural-language skill drafting

The system SHALL allow a user to describe a routine in natural language and ask the agent to create a structured skill draft using supported tools.

#### Scenario: Create a skill draft
- **WHEN** a user describes a supported repeatable workflow
- **THEN** the agent SHALL produce a structured draft with a name, description, typed inputs, ordered steps, outputs and required permissions

#### Scenario: Unsupported action
- **WHEN** a requested routine requires an unsupported tool or arbitrary code
- **THEN** the agent SHALL identify the unsupported portion and SHALL NOT invent an executable step

### Requirement: Declarative skill format

A saved skill SHALL be a versioned declarative workflow document. It SHALL contain only references to registered skill-safe tools, validated JSON arguments, declared input/output references, bounded execution settings and metadata. The system SHALL NOT execute generated Python, JavaScript, shell commands or dynamic imports.

#### Scenario: Reject arbitrary code
- **WHEN** a generated or imported skill contains executable code, shell steps, dynamic imports or an unapproved tool
- **THEN** validation SHALL reject the skill before any step executes

#### Scenario: Validate output references
- **WHEN** a skill references a prior step output or user input
- **THEN** the validator SHALL confirm the reference exists, is type-compatible and does not create a cycle or forward dependency

### Requirement: Preview and explicit approval

The system SHALL show a skill draft, required inputs, ordered operations, outputs, permissions and side effects before save or execution. Saving a new skill or replacing a version SHALL require explicit user approval.

#### Scenario: Approve and save
- **WHEN** the user reviews a valid draft and explicitly chooses Save
- **THEN** the system SHALL persist a new immutable skill version and return its stable ID/version

#### Scenario: Draft not approved
- **WHEN** the user has not approved a draft
- **THEN** the system SHALL NOT save or execute it

### Requirement: Bounded skill execution

The skill runner SHALL enforce a safe-tool allowlist, maximum step count, per-step timeout, total execution budget, output-size limit, workspace path restrictions and confirmation policy for side effects.

#### Scenario: Run saved skill
- **WHEN** a user runs a valid saved skill with valid inputs
- **THEN** the deterministic runner SHALL execute referenced tools in order, record outcomes and return produced layer/result IDs

#### Scenario: Side-effect confirmation
- **WHEN** a skill run includes a download, overwrite, delete or export outside the workspace
- **THEN** the system SHALL request confirmation before performing that operation

#### Scenario: Runtime failure
- **WHEN** a step fails after prior steps have completed
- **THEN** the system SHALL stop subsequent steps and report completed outputs and the failing step without silently deleting successful artifacts

### Requirement: Skill versioning and audit

The system SHALL preserve immutable skill versions and record each run against the exact version and redacted inputs.

#### Scenario: Edit existing skill
- **WHEN** a user edits a saved skill through natural language
- **THEN** the system SHALL create a new draft/version and preserve the previous version and run history

#### Scenario: Tool compatibility changed
- **WHEN** a saved skill references a missing or incompatible tool schema
- **THEN** the system SHALL mark the skill as requiring repair and SHALL NOT execute it
