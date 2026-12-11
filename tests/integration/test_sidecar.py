from __future__ import annotations

import json
import os
import select
import subprocess
import sys
from typing import Any

import httpx


def test_desktop_sidecar_emits_ephemeral_ready_handshake() -> None:
    env = os.environ.copy()
    env.pop("GEOMINDLITE_API_TOKEN", None)
    env.pop("GEOMINDLITE_WORKSPACE", None)
    binary = os.environ.get("GEOMINDLITE_SIDECAR_BINARY")
    command = [binary] if binary else [sys.executable, "-m", "geomindlite.server.sidecar"]
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=env,
    )
    try:
        assert process.stdout is not None
        readable, _, _ = select.select([process.stdout], [], [], 20)
        assert readable, "sidecar did not emit a readiness handshake"
        line = process.stdout.readline()
        bootstrap: dict[str, Any] = json.loads(line)
        assert bootstrap["mode"] == "desktop"
        assert bootstrap["apiBaseUrl"].startswith("http://127.0.0.1:")
        assert len(bootstrap["sessionToken"]) >= 32

        with httpx.Client(timeout=3) as client:
            health = client.get(bootstrap["apiBaseUrl"] + "/api/health")
            assert health.status_code == 200
            denied = client.get(bootstrap["apiBaseUrl"] + "/api/v1/workspace")
            assert denied.status_code == 401
            allowed = client.get(
                bootstrap["apiBaseUrl"] + "/api/v1/workspace",
                headers={"Authorization": "Bearer " + bootstrap["sessionToken"]},
            )
            assert allowed.status_code == 200
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
