"""Settings: strictness, secret indirection, YAML persistence, env apply."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from geomindlite.config import (
    DEFAULT_LLM_KEY_ENV,
    SettingsPublic,
    WorkspaceSettings,
    load_settings,
    public_settings,
    save_settings,
    settings_update_from_payload,
)


def test_unknown_field_rejected() -> None:
    with pytest.raises(ValidationError):
        WorkspaceSettings.model_validate({"nope": 1})


def test_runtime_key_excluded_from_serialization() -> None:
    s = WorkspaceSettings(llm_api_key="sk-secret")
    dumped = s.model_dump()
    assert "llm_api_key" not in dumped
    import json

    as_json = json.loads(s.model_dump_json())
    assert "llm_api_key" not in as_json
    assert "sk-secret" not in s.model_dump_json()
    public: SettingsPublic = public_settings(s)
    assert not hasattr(public, "llm_api_key")
    assert public.llm_api_key_env == DEFAULT_LLM_KEY_ENV


def test_key_env_allowlist() -> None:
    with pytest.raises(ValidationError):
        WorkspaceSettings(llm_api_key_env="PATH")
    with pytest.raises(ValidationError):
        WorkspaceSettings(llm_api_key_env="MY_PROVIDER_KEY")
    WorkspaceSettings(llm_api_key_env="GEOMINDLITE_OPENROUTER_KEY")  # ok


def test_yaml_round_trip_is_secret_free(tmp_path: Path) -> None:
    s = WorkspaceSettings(llm_api_key="sk-secret", llm_model_id="m1")
    save_settings(s, tmp_path)
    text = (tmp_path / "workspace.yaml").read_text(encoding="utf-8")
    assert "sk-secret" not in text
    loaded = load_settings(tmp_path)
    assert loaded.llm_model_id == "m1"
    assert loaded.llm_api_key is None


def test_load_rejects_unknown_keys(tmp_path: Path) -> None:
    (tmp_path / "workspace.yaml").write_text("bogus_key: 1\n")
    with pytest.raises(ValidationError):
        load_settings(tmp_path)


def test_settings_update_applies_runtime_key(monkeypatch) -> None:
    monkeypatch.delenv("GEOMINDLITE_TEST_KEY", raising=False)
    current = WorkspaceSettings()
    updated = settings_update_from_payload(
        {"llm_api_key": "sk-abc", "llm_api_key_env": "GEOMINDLITE_TEST_KEY"},
        current,
    )
    assert os.environ["GEOMINDLITE_TEST_KEY"] == "sk-abc"
    # key not persisted anywhere on the model
    assert updated.llm_api_key is None
    assert "llm_api_key" not in updated.model_dump()
    assert updated.llm_api_key_env == "GEOMINDLITE_TEST_KEY"
    # model_dump never carries the secret back to the yaml writer
    save_settings(updated, Path(os.environ.get("TMPDIR", "/tmp")))
    monkeypatch.delenv("GEOMINDLITE_TEST_KEY")


def test_settings_update_rejects_unknown_fields() -> None:
    with pytest.raises(ValueError, match="unknown setting fields"):
        settings_update_from_payload({"evil": "x"}, WorkspaceSettings())


def test_settings_update_rejects_bad_env_name() -> None:
    with pytest.raises(ValidationError):
        settings_update_from_payload(
            {"llm_api_key_env": "PATH"}, WorkspaceSettings()
        )
