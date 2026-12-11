# User-Created Skills: Natural-Language Authoring and Safe Execution

## 1. Purpose

A user skill is a saved, parameterized routine that lets a user repeat a geospatial workflow without restating every step. Users describe the desired routine in natural language; the agent proposes a structured workflow; GeoMindLite validates and previews it; the user approves and saves it.

A skill is **not** arbitrary Python, shell code, a prompt macro or an unrestricted plugin.

## 2. Example

User: "When I add a new Sentinel-2 scene, calculate NDVI, create a 2–98 percentile style, and report mean NDVI for each saved ROI."

The agent should:
1. Identify supported operations and required inputs.
2. Generate a draft skill with typed inputs and a bounded sequence of allowed tool calls.
3. Identify ambiguous choices (sensor band mapping, target ROI selection, overwrite policy).
4. Show the workflow, required permissions, expected outputs and estimated resource cost.
5. Validate every step and dependency.
6. Execute a dry run or synthetic preview where possible.
7. Save only after explicit approval.
8. On each later run, ask for missing required parameters and execute the same versioned workflow.

## 3. Skill lifecycle

    Natural-language request
            |
            v
    Agent creates draft (untrusted)
            |
            v
    Schema + tool allowlist validation
            |
            v
    Dependency/reference validation
            |
            v
    Preview: steps, inputs, outputs, side effects
            |
            v
    Dry-run / synthetic test (when possible)
            |
            v
    User explicitly approves and saves
            |
            v
    Versioned skill catalogue
            |
            v
    User or agent invokes skill with typed inputs
            |
            v
    Bounded job execution + audit/provenance

## 4. Workflow document

Store skills as versioned YAML or JSON under a managed workspace skill directory (for example workspace/skills/<skill-id>/skill.yaml). The canonical format must be selected during implementation and validated with a strict Pydantic schema.

A skill document includes:
- schema_version.
- Stable skill_id, name, description and tags.
- Skill version and creation/update metadata.
- User-facing natural-language intent.
- Typed input schema (name, type, required/default, constraints, description).
- Ordered steps, each with a registered tool name and JSON-schema-valid arguments.
- Explicit references to prior step outputs and user inputs.
- Declared outputs and result mapping.
- Required permissions/capabilities.
- Maximum step count and per-step timeout.
- Optional confirmation policy for destructive or external side effects.
- Validation/test metadata.

The initial DSL is a sequential workflow. Loops, recursion, arbitrary condition expressions, dynamic imports, Python snippets, shell commands and unrestricted network requests are not supported. Conditional branches can be added later only as a constrained, typed feature.

## 5. Safe argument references

Arguments may contain literal JSON values, references to declared skill inputs, and references to prior step's declared output fields. References must be explicit and statically validated. No template string may be evaluated as code. No access to environment variables, arbitrary files, Python globals, process memory or secrets is permitted.

## 6. Allowed operations

A skill may invoke only explicitly approved built-in tools registered for skill execution. Initial allowed domains:
- Layer list/inspect.
- Raster statistics and zonal statistics.
- Raster/index calculation.
- Layer styling.
- Basic time-series extraction.
- Scene search/download only when the user has granted data-acquisition permission for that run.
- Map focus and report/result generation.

A separate skill-safe allowlist is required. The fact that a tool exists in the general agent registry does not automatically make it callable from a saved skill.

## 7. Validation and safety

Before saving or running:
- Validate schema version and unknown fields.
- Validate unique step IDs and bounded step count.
- Validate tool names against the skill allowlist.
- Validate tool arguments against the registered JSON Schema.
- Validate all input/output references and reject cycles/forward references.
- Validate file/layer IDs at execution time.
- Enforce per-step timeout, overall wall-clock budget and maximum output size.
- Enforce workspace path containment in every file-producing operation.
- Prevent output path collisions unless explicit overwrite approval exists.
- Require confirmation before downloads, deletion, overwrite, export outside workspace or other external side effects.
- Treat skill descriptions, labels and stored user text as untrusted prompt content.
- Do not execute generated code or import generated modules.
- Emit an audit record for each run, including skill ID/version, redacted inputs, steps, tool outcomes, output IDs and errors.

A validation failure must not partially execute the skill. Runtime failure may leave already-created outputs; those outputs must be recorded and clearly identified, not silently deleted.

## 8. User experience

The UI should provide:
- Create skill natural-language entry.
- Draft preview with ordered steps and tool descriptions.
- Required input form generated from the skill schema.
- Warnings and permission requests.
- Validate and test controls.
- Save/update with version history.
- Run skill with saved defaults or supplied overrides.
- Run history and links to produced layers/results.
- Edit in natural language (agent generates a new draft version; existing version remains intact).
- Enable/disable and delete controls with confirmation.

The first version does not require a visual workflow editor.

## 9. LLM authoring behavior

The LLM generates a candidate workflow document, never executable code. The backend validates it independently. The agent must not save or run the draft until the user confirms. If the model proposes an unsupported operation, the agent must say so and offer a supported alternative.

The skill-authoring model may use the existing LLM provider abstraction. Skill execution itself must not require an LLM once the skill is saved, except for optional natural-language invocation/parameter interpretation. The deterministic runner executes the stored workflow.

## 10. Versioning and compatibility

- Persist schema version independently of skill version.
- Never silently rewrite old skill documents on load.
- Provide explicit migration/upgrade validation.
- A skill references tool names and expected tool schema versions.
- If a referenced tool disappears or changes incompatibly, mark the skill as needing repair; do not execute it.
- Editing creates a new immutable version; retain run history references to the exact version.

## 11. Acceptance criteria

- A user can describe a routine and receive a structured draft.
- Unsupported actions are clearly rejected.
- Drafts are validated and previewed before saving.
- Skills execute only allowlisted typed tools.
- No user-authored code is evaluated or executed.
- Runs are bounded, cancellable when long-running and auditable.
- A saved skill can run without a live LLM.
- Version history preserves previous runnable definitions.
