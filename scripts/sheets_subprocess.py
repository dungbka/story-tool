"""Run sheets_client.py via .venv-sheets (avoids googleapiclient in main .venv)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent


def _sheets_python() -> Path:
    venv_py = REPO_ROOT / ".venv-sheets" / "bin" / "python"
    return venv_py if venv_py.is_file() else Path(sys.executable)


def run_sheets_cli(*args: str) -> str:
    cmd = [str(_sheets_python()), str(SCRIPT_DIR / "sheets_client.py"), *args]
    result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(err or f"sheets_client failed: {' '.join(args)}")
    return result.stdout


def get_task(task_id: str) -> dict:
    return json.loads(run_sheets_cli("get", task_id))


def set_status(task_id: str, status: str) -> dict:
    return json.loads(run_sheets_cli("status", task_id, status))


def write_caption(task_id: str, caption: str) -> dict:
    return json.loads(run_sheets_cli("write-caption", task_id, caption))
