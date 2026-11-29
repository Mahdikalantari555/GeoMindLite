"""Workspace settings: strict model, secret indirection, YAML persistence.

Secrets (workspace-storage spec, "Secret indirection"): only the NAME of the
environment variable holding the LLM API key is persisted. A runtime key may
be applied to the process environment via the settings API — it is never
written to disk, never returned by any response.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

LLM_KEY_ENV_RE = re.compile(r"^GEOMINDLITE_[A-Z0-9_]+$")
DEFAULT_LLM_KEY_ENV = "GEOMINDLITE_LLM_API_KEY"
DEFAULT_EMBEDDING_MODEL = "Xenova/all-MiniLM-L6-v2"

SETTINGS_FILENAME = "workspace.yaml"


class WorkspaceSettings(BaseModel):
    """Full settings model — including the runtime-only secret field.

    ``llm_api_key`` is ``exclude=True``: it never serializes into YAML or
    logs. It exists so the settings API can accept a runtime key, apply it
    to ``os.environ[llm_api_key_env]``, and drop it.
    """

    model_config = ConfigDict(extra="forbid")

    llm_provider: str = "api"
    llm_model_id: str = ""
    llm_api_base_url: str = ""
    llm_api_key_env: str = DEFAULT_LLM_KEY_ENV
    embedding_provider: str = "onnx"
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    offline: bool = False

    # runtime only — never persisted, never returned
    llm_api_key: str | None = Field(default=None, exclude=True)

    @field_validator("llm_api_key_env")
    @classmethod
    def _key_env_allowlist(cls, value: str) -> str:
        if not LLM_KEY_ENV_RE.match(value):
            raise ValueError(
                "llm_api_key_env must match GEOMINDLITE_[A-Z0-9_]+ "
                "(operator env allowlist)"
            )
        return value

    def apply_runtime_key(self) -> None:
        """Set os.environ[llm_api_key_env] from the runtime key, if given."""
        if self.llm_api_key:
            os.environ[self.llm_api_key_env] = self.llm_api_key


class SettingsPublic(BaseModel):
    """Whitelist model for API responses — structurally secret-free."""

    model_config = ConfigDict(extra="forbid")

    llm_provider: str
    llm_model_id: str
    llm_api_base_url: str
    llm_api_key_env: str
    embedding_provider: str
    embedding_model: str
    offline: bool


def public_settings(settings: WorkspaceSettings) -> SettingsPublic:
    """Project full settings onto the public response model."""
    return SettingsPublic.model_validate(
        settings.model_dump(exclude={"llm_api_key"})
    )


# Fields a settings update may set. ``llm_api_key`` is handled separately
# (applied to env, then discarded).
EDITABLE_SETTINGS: frozenset[str] = frozenset(
    {
        "llm_provider",
        "llm_model_id",
        "llm_api_base_url",
        "llm_api_key_env",
        "embedding_provider",
        "embedding_model",
        "offline",
    }
)


def load_settings(root: Path) -> WorkspaceSettings:
    """Load settings from ``<root>/workspace.yaml``; unknown keys rejected."""
    path = root / SETTINGS_FILENAME
    if not path.is_file():
        return WorkspaceSettings()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: settings file must be a mapping")
    return WorkspaceSettings.model_validate(raw)


def save_settings(settings: WorkspaceSettings, root: Path) -> None:
    """Persist settings (secret excluded by model config) with mode 0600."""
    path = root / SETTINGS_FILENAME
    payload = settings.model_dump(exclude_none=True)
    text = yaml.safe_dump(payload, default_flow_style=False, sort_keys=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


def settings_update_from_payload(
    payload: dict[str, Any], current: WorkspaceSettings
) -> WorkspaceSettings:
    """Build the next settings from an update payload.

    Unknown fields raise (extra=forbid via model_validate of the merged dict);
    ``llm_api_key`` is consumed and applied to the environment, never stored.
    """
    unknown = set(payload) - EDITABLE_SETTINGS - {"llm_api_key"}
    if unknown:
        raise ValueError(f"unknown setting fields: {sorted(unknown)}")
    updates = {k: v for k, v in payload.items() if k in EDITABLE_SETTINGS}
    merged = current.model_dump() | updates
    next_settings = WorkspaceSettings.model_validate(merged)
    # Runtime key: accept ONLY alongside a valid env name (already validated
    # by the model), apply to process env, then drop.
    runtime_key = payload.get("llm_api_key")
    if isinstance(runtime_key, str) and runtime_key:
        next_settings.llm_api_key = runtime_key
        next_settings.apply_runtime_key()
        next_settings.llm_api_key = None
    return next_settings
