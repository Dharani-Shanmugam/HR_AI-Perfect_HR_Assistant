#!/usr/bin/env python
"""Start the FastAPI backend server."""
import sys
import os


def _ensure_project_python() -> None:
    project_root = os.path.dirname(os.path.abspath(__file__))
    if os.name == "nt":
        venv_python = os.path.join(project_root, ".venv", "Scripts", "python.exe")
    else:
        venv_python = os.path.join(project_root, ".venv", "bin", "python")

    current_python = os.path.abspath(sys.executable)
    expected_python = os.path.abspath(venv_python)
    if os.path.exists(expected_python) and current_python != expected_python:
        os.execv(expected_python, [expected_python, os.path.abspath(__file__), *sys.argv[1:]])


_ensure_project_python()

# Ensure the project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn

BACKEND_PORT = int(os.getenv("BACKEND_PORT", "8003"))
BACKEND_RELOAD = os.getenv("BACKEND_RELOAD", "false").lower() == "true"

if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="0.0.0.0", port=BACKEND_PORT, reload=BACKEND_RELOAD)
