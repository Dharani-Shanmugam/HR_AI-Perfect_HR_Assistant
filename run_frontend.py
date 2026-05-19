#!/usr/bin/env python
"""Start the Streamlit frontend."""
import sys
import os
import subprocess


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
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

FRONTEND_PORT = os.getenv("FRONTEND_PORT", "8503")

if __name__ == "__main__":
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        os.path.join(project_root, "frontend", "Home.py"),
        "--server.port", FRONTEND_PORT,
    ])
