"""
Celery application factory.

Broker priority:
  1. REDIS_URL = redis://...  or  rediss://...  → real Redis (production)
  2. REDIS_URL = memory://                       → in-process, tasks run sync (dev/demo)

To use Upstash (free cloud Redis, no local install):
  1. Sign up at https://console.upstash.com  (free)
  2. Create a Redis database → copy the "Redis URL"
  3. Set REDIS_URL=rediss://default:<pwd>@<host>.upstash.io:6379 in .env
  4. Restart the backend AND start the worker:  python run_worker.py
"""
from __future__ import annotations

import os

from celery import Celery
from dotenv import load_dotenv

load_dotenv()

_redis_url = os.getenv("REDIS_URL", "memory://")

# For memory:// broker the backend must also be in-memory
if _redis_url == "memory://":
    _backend_url = "cache+memory://"
else:
    _backend_url = _redis_url

celery_app = Celery(
    "hr_ai",
    broker=_redis_url,
    backend=_backend_url,
    include=["backend.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Run tasks synchronously (in the same process) when using memory broker.
    # With real Redis set this to False so tasks run in the worker.
    task_always_eager=(_redis_url == "memory://"),
    task_eager_propagates=True,
    # Retry policy
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Beat schedule (periodic tasks)
    beat_schedule={
        "cleanup-sent-notifications-daily": {
            "task": "backend.tasks.cleanup_expired_notifications",
            "schedule": 86400.0,  # every 24 hours
        },
    },
)
