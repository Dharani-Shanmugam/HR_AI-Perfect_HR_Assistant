"""
Redis-based notification service.

Uses real Redis if REDIS_URL is set in environment, otherwise falls back to
fakeredis (in-process, no server needed) — suitable for local dev/demo.

Pattern: sorted set per user, score = UNIX timestamp of when to deliver.
- schedule_notification()  → ZADD with future timestamp
- get_pending()            → ZRANGEBYSCORE up to now
- mark_read()              → ZREM

In production swap fakeredis for redis.Redis(url=REDIS_URL).
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Redis client — real or fake
# ---------------------------------------------------------------------------

def _make_client():
    redis_url = os.getenv("REDIS_URL", "")
    if redis_url:
        try:
            import redis
            client = redis.Redis.from_url(redis_url, decode_responses=True)
            client.ping()
            logger.info(f"Connected to Redis at {redis_url}")
            return client
        except Exception as e:
            logger.warning(f"Redis connection failed ({e}), falling back to fakeredis.")

    try:
        import fakeredis
        logger.info("Using fakeredis (in-process) — no Redis server required.")
        return fakeredis.FakeRedis(decode_responses=True)
    except ImportError:
        raise RuntimeError("Neither redis (reachable) nor fakeredis is available.")


_redis_client = None


def get_redis():
    global _redis_client
    if _redis_client is None:
        _redis_client = _make_client()
    return _redis_client


# ---------------------------------------------------------------------------
# Notification helpers
# ---------------------------------------------------------------------------

def _user_key(user_id: int) -> str:
    return f"notifications:{user_id}"


def schedule_notification(
    user_id: int,
    meeting_id: int,
    notify_at: datetime,
    title: str,
    message: str,
    meeting_url: str,
    scheduled_at: datetime,
) -> str:
    """
    Store a meeting notification in Redis to be delivered at `notify_at`.
    Returns the notification ID.
    """
    notif_id = str(uuid.uuid4())
    payload = json.dumps(
        {
            "id": notif_id,
            "meeting_id": meeting_id,
            "title": title,
            "message": message,
            "meeting_url": meeting_url,
            "scheduled_at": scheduled_at.isoformat(),
            "notify_at": notify_at.isoformat(),
            "read": False,
        }
    )
    score = notify_at.timestamp()  # UNIX epoch — Sorted Set score
    get_redis().zadd(_user_key(user_id), {payload: score})
    logger.info(
        f"Notification scheduled for user {user_id}, meeting {meeting_id}, "
        f"deliver at {notify_at.isoformat()}"
    )
    return notif_id


def get_pending_notifications(user_id: int) -> list[dict]:
    """
    Return all notifications whose deliver-time has arrived (score ≤ now).
    """
    now_score = time.time()
    raw_items = get_redis().zrangebyscore(_user_key(user_id), "-inf", now_score)
    results = []
    for item in raw_items:
        try:
            results.append(json.loads(item))
        except json.JSONDecodeError:
            pass
    return results


def mark_notification_read(user_id: int, notification_id: str) -> bool:
    """Remove a specific notification from Redis after the user reads it."""
    key = _user_key(user_id)
    all_items = get_redis().zrange(key, 0, -1, withscores=True)
    for raw, score in all_items:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if data.get("id") == notification_id:
            get_redis().zrem(key, raw)
            return True
    return False


def get_all_scheduled(user_id: int) -> list[dict]:
    """Return ALL notifications for a user, including future ones (for admin view)."""
    raw_items = get_redis().zrange(_user_key(user_id), 0, -1)
    results = []
    for item in raw_items:
        try:
            results.append(json.loads(item))
        except json.JSONDecodeError:
            pass
    return results
