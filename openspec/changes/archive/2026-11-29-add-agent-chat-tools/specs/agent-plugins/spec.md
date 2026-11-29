# Spec Delta — agent-plugins

## Purpose

User-extensible agent tools via declarative manifests — safe by
construction: no arbitrary code execution without an explicit integrity pin
(replaces GeoMind's audit S-021 hole).

## ADDED Requirements

### Requirement: Declarative manifests

Plugin tools SHALL be defined in `workspace/tools/*.yaml` with: unique
kebab-case name, description, JSON-schema parameter spec, and one exec
block:
- `http`: templated URL (GET), JSON responses, truncated at 4000 chars;
- `cli`: argv template whose first element MUST be an absolute executable
  path, substituted args only, no shell interpolation;
- `module`: a python file under `workspace/plugins/` imported ONLY when the
  manifest records its sha256 `hash` and the file matches at load time.

Manifests failing validation SHALL be skipped with a logged warning; the
gateway SHALL still start. `GET /agent/tools` SHALL list built-ins and
loaded plugins; `POST /agent/tools/reload` SHALL re-scan the directory.

#### Scenario: HTTP plugin executes
- **WHEN** the agent calls an http-typed plugin tool with valid params
- **THEN** the templated URL is fetched and the JSON result is returned truncated

#### Scenario: Invalid manifest does not break startup
- **WHEN** a tool manifest has a bad schema
- **THEN** it is skipped with a warning and the rest of the gateway works

### Requirement: Module integrity gate

`module` exec requires a matching sha256 `hash` of the plugin file; a
missing or mismatched hash SHALL reject the tool (`module_hash_mismatch`)
and MUST NOT import the file. Hash pinning makes plugin approval explicit:
the operator inspects the file, pins its hash, and only then is it loaded.

#### Scenario: Unpinned module rejected
- **WHEN** a module-type manifest lacks a hash
- **THEN** the tool is rejected and the file is never imported

#### Scenario: Pinned module loads
- **WHEN** a module manifest's hash matches the file
- **THEN** the module's registered function is callable as an agent tool
