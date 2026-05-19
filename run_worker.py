"""
HR.ai Celery Worker

Usage:
  python run_worker.py

Requires Redis running if REDIS_URL is set to redis:// or rediss://.
With REDIS_URL=memory:// tasks run synchronously in the FastAPI process — no worker needed.

To get free cloud Redis (Upstash):
  1. Go to https://console.upstash.com and sign up (free)
  2. Create a Redis database
  3. Copy the "Redis URL" (starts with rediss://)
  4. Set REDIS_URL=rediss://default:<pwd>@<host>.upstash.io:6379 in .env
  5. Restart FastAPI backend AND run this worker in a separate terminal
"""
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

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ".")

from backend.celery_app import celery_app

if __name__ == "__main__":
    redis_url = os.getenv("REDIS_URL", "memory://")
    if redis_url == "memory://":
        print("=" * 60)
        print("REDIS_URL=memory://  →  Tasks run synchronously in FastAPI.")
        print("No worker needed in this mode.")
        print()
        print("To enable async background tasks:")
        print("  1. Get free Redis at https://console.upstash.com")
        print("  2. Set REDIS_URL=rediss://... in .env")
        print("  3. Run: python run_worker.py   (in a separate terminal)")
        print("=" * 60)
        sys.exit(0)

    print(f"Starting Celery worker — broker: {redis_url[:30]}...")
    celery_app.worker_main(
        argv=[
            "worker",
            "--loglevel=info",
            "--concurrency=2",
            "--queues=default,notifications,reports",
            "--hostname=hr-ai-worker@%h",
        ]
    )
