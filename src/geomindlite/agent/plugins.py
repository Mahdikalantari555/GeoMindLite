"""Declarative plugin tools from workspace/tools/*.yaml (agent-plugins spec).

Safe-by-construction extensibility:
- http: templated GET, https or localhost only, JSON, truncated;
- cli: argv template, absolute executable, no shell;
- module: python file under workspace/plugins/ imported ONLY with a
  matching sha256 hash pin in the manifest (audit S-021 fix).

Invalid manifests are skipped with warnings — never crash the gateway.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import logging
import urllib.parse
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from geomindlite.agent.tools import AgentContext, ToolSpec
from geomindlite.errors import GeoLiteError

log = logging.getLogger("geomindlite.agent.plugins")

_MAX_RESULT_CHARS = 4000
_CLI_TIMEOUT = 30.0


class ExecSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str  # http | cli | module
    url: str | None = None
    command: list[str] | None = None
    file: str | None = None  # plugins/<file> for module type
    hash: str | None = None  # sha256 pin for module type


class PluginManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    description: str = Field(min_length=3)
    params: dict
    exec: ExecSpec


def _truncate(value: Any) -> Any:
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= _MAX_RESULT_CHARS:
        return value
    return {"truncated": text[:_MAX_RESULT_CHARS] + "…"}


def _load_module_fn(path: Path, expected_hash: str | None) -> Any:
    """Import a plugin module only under a matching sha256 pin."""
    if not expected_hash:
        raise GeoLiteError(
            "module_hash_mismatch",
            "module-type plugins require a sha256 hash pin in the manifest.",
            http_status=400,
        )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected_hash:
        raise GeoLiteError(
            "module_hash_mismatch",
            f"Plugin file hash {digest[:12]}… does not match the pinned hash.",
            http_status=400,
        )
    spec = importlib.util.spec_from_file_location(f"gml_plugin_{digest[:8]}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    tool = getattr(module, "TOOL", None)
    if not isinstance(tool, dict) or not callable(tool.get("function")):
        raise GeoLiteError(
            "invalid_plugin_module",
            "Plugin module must define TOOL = {name, description, params, function}.",
            http_status=400,
        )
    return tool


def _make_http_fn(url_template: str):
    async def fn(ctx: AgentContext, args: dict) -> Any:
        import httpx

        quoted = {k: urllib.parse.quote(str(v), safe="") for k, v in args.items()}
        url = url_template.format(**quoted)
        if not (url.startswith("https://") or url.startswith("http://localhost") or url.startswith("http://127.0.0.1")):
            raise GeoLiteError(
                "invalid_plugin_url",
                "http plugins must target https:// or localhost.",
                http_status=400,
            )
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url)
        if response.status_code >= 400:
            return {"http_status": response.status_code, "error": "upstream error"}
        try:
            return _truncate(response.json())
        except ValueError:
            return _truncate({"text": response.text[:2000]})

    return fn


def _make_cli_fn(command_template: list[str]):
    async def fn(ctx: AgentContext, args: dict) -> Any:
        argv = []
        for part in command_template:
            if part.startswith("{") and part.endswith("}"):
                argv.append(str(args.get(part[1:-1], "")))
            else:
                argv.append(part)
        executable = argv[0]
        if not executable.startswith("/") or not Path(executable).is_file():
            raise GeoLiteError(
                "invalid_plugin_command",
                "cli plugins require an absolute executable path.",
                http_status=400,
            )

        def run() -> dict:
            import subprocess

            completed = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=_CLI_TIMEOUT,
                cwd=str(ctx.workspace.root),
            )
            return {
                "code": completed.returncode,
                "stdout": completed.stdout[:_MAX_RESULT_CHARS],
                "stderr": completed.stderr[:500],
            }

        return await asyncio.to_thread(run)

    return fn


def _make_module_fn(tool: dict):
    async def fn(ctx: AgentContext, args: dict) -> Any:
        function = tool["function"]
        result = function(args)
        if asyncio.iscoroutine(result):
            result = await result
        return _truncate(result)

    return fn


def load_plugin_tools(workspace: Any) -> list[ToolSpec]:
    """Scan workspace/tools/*.yaml → validated ToolSpec list."""
    tools_dir = workspace.root / "tools"
    plugins_dir = workspace.root / "plugins"
    specs: list[ToolSpec] = []
    if not tools_dir.is_dir():
        return specs
    for manifest_path in sorted(tools_dir.glob("*.yaml")):
        try:
            raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
            manifest = PluginManifest.model_validate(raw)
            if manifest.name in {t.name for t in specs}:
                raise ValueError("duplicate tool name")
            if manifest.exec.type == "http":
                if not manifest.exec.url:
                    raise ValueError("http exec requires url")
                fn = _make_http_fn(manifest.exec.url)
            elif manifest.exec.type == "cli":
                if not manifest.exec.command:
                    raise ValueError("cli exec requires command")
                fn = _make_cli_fn(manifest.exec.command)
            elif manifest.exec.type == "module":
                if not manifest.exec.file:
                    raise ValueError("module exec requires file")
                plugin_file = (plugins_dir / manifest.exec.file).resolve()
                if plugins_dir.resolve() not in plugin_file.parents:
                    raise ValueError("module file must live under plugins/")
                tool = _load_module_fn(plugin_file, manifest.exec.hash)
                fn = _make_module_fn(tool)
            else:
                raise ValueError(f"unknown exec type {manifest.exec.type}")
            specs.append(
                ToolSpec(
                    name=manifest.name,
                    description=manifest.description,
                    parameters=manifest.params,
                    fn=fn,
                    kind="plugin",
                )
            )
        except (ValidationError, ValueError, GeoLiteError, OSError, yaml.YAMLError) as exc:
            log.warning(
                "plugin manifest %s skipped: %s", manifest_path.name, exc
            )
    return specs


def plugin_manifest_error(workspace: Any, manifest_path: Path) -> str | None:
    """Return the validation error for a single manifest (debug helper)."""
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        PluginManifest.model_validate(raw)
        return None
    except Exception as exc:  # noqa: BLE001 — debug helper
        return str(exc)
