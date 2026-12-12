from __future__ import annotations

import os
from pathlib import Path

from geomindlite.workspace import create_workspace


def main() -> None:
    root = Path(os.environ["GEOMINDLITE_WORKSPACE"])
    llm_url = os.environ.get(
        "GEOMINDLITE_E2E_LLM_URL", "http://127.0.0.1:8001/v1"
    )
    workspace = create_workspace(root)
    workspace.settings = workspace.settings.model_copy(
        update={
            "llm_api_base_url": llm_url,
            "llm_model_id": "geomindlite-e2e-mock",
            "embedding_provider": "hashing",
            "offline": True,
        }
    )
    workspace.persist_settings()
    workspace.db.close()


if __name__ == "__main__":
    main()
