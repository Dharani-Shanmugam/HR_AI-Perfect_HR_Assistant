from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import ScheduledMeeting, User, get_db
from backend.models import MeetingResponse, ScheduleMeetingRequest
from backend.tasks import send_meeting_confirmation, send_meeting_reminder

router = APIRouter(prefix="/api/meetings", tags=["Meetings"])


def _generate_jitsi_url() -> tuple[str, str]:
    """Generate a unique Jitsi Meet room name and URL."""
    room_name = f"HRAi-{uuid.uuid4().hex[:12].upper()}"
    url = f"https://meet.jit.si/{room_name}"
    return room_name, url


@router.post("/schedule", response_model=MeetingResponse)
def schedule_meeting(
    request: ScheduleMeetingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can schedule meetings.")

    # Try to link to a registered candidate by email
    candidate_user = db.query(User).filter(User.email == request.candidate_email).first()

    room_name, meeting_url = _generate_jitsi_url()

    meeting = ScheduledMeeting(
        title=request.title,
        candidate_name=request.candidate_name,
        candidate_email=request.candidate_email,
        candidate_user_id=candidate_user.id if candidate_user else None,
        scheduled_by_id=current_user.id,
        meeting_url=meeting_url,
        room_name=room_name,
        scheduled_at=request.scheduled_at,
        notes=request.notes,
        status="scheduled",
    )
    db.add(meeting)
    db.commit()
    db.refresh(meeting)

    # ── Celery tasks ──────────────────────────────────────────────
    try:
        scheduled_at_iso = meeting.scheduled_at.isoformat()
        # Task 1: send confirmation email immediately
        send_meeting_confirmation.delay(
            candidate_email=meeting.candidate_email,
            candidate_name=meeting.candidate_name,
            meeting_title=meeting.title,
            meeting_url=meeting.meeting_url,
            scheduled_at_iso=scheduled_at_iso,
            notes=meeting.notes or "",
        )
        # Task 2: send reminder 24h before the meeting (ETA-based)
        reminder_eta = meeting.scheduled_at - timedelta(hours=24)
        send_meeting_reminder.apply_async(
            kwargs=dict(
                candidate_email=meeting.candidate_email,
                candidate_name=meeting.candidate_name,
                meeting_title=meeting.title,
                meeting_url=meeting.meeting_url,
                scheduled_at_iso=scheduled_at_iso,
            ),
            eta=reminder_eta,
        )
    except Exception as task_err:
        # Non-fatal: log and continue. Meeting was already saved.
        import logging
        logging.getLogger(__name__).warning(f"Celery task dispatch failed: {task_err}")

    return meeting


@router.get("/my", response_model=list[MeetingResponse])
def get_my_meetings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return scheduled meetings for the current candidate visible today or one day ahead."""
    now = datetime.utcnow()
    tomorrow = now + timedelta(days=1)
    day_after_tomorrow = now + timedelta(days=2)
    visible_until = day_after_tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)

    meetings = (
        db.query(ScheduledMeeting)
        .filter(
            (ScheduledMeeting.candidate_user_id == current_user.id)
            | (ScheduledMeeting.candidate_email == current_user.email),
            ScheduledMeeting.scheduled_at >= now,
            ScheduledMeeting.scheduled_at < visible_until,
            ScheduledMeeting.status == "scheduled",
        )
        .order_by(ScheduledMeeting.scheduled_at)
        .all()
    )
    return meetings


@router.get("/all", response_model=list[MeetingResponse])
def get_all_meetings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Admin: return all scheduled meetings."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can view all meetings.")
    meetings = (
        db.query(ScheduledMeeting)
        .order_by(ScheduledMeeting.scheduled_at)
        .all()
    )
    return meetings


@router.patch("/{meeting_id}/cancel", response_model=MeetingResponse)
def cancel_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can cancel meetings.")
    meeting = db.query(ScheduledMeeting).filter(ScheduledMeeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    meeting.status = "cancelled"
    db.commit()
    db.refresh(meeting)
    return meeting


# ---------------------------------------------------------------------------
# Redis-backed notification endpoint
# ---------------------------------------------------------------------------

@router.get("/notifications")
def get_notifications(
    current_user: User = Depends(get_current_user),
):
    """
    Return pending Redis notifications for the current user.
    Notifications are delivered when meeting is ≤ 24 hours away
    (scheduled via Redis sorted set at auto-screening time).
    """
    try:
        from backend.services.notifications import get_pending_notifications
        notifications = get_pending_notifications(current_user.id)
        return {"notifications": notifications, "count": len(notifications)}
    except Exception as e:
        return {"notifications": [], "count": 0, "error": str(e)}


@router.delete("/notifications/{notification_id}")
def dismiss_notification(
    notification_id: str,
    current_user: User = Depends(get_current_user),
):
    """Mark a notification as read (removes from Redis queue)."""
    try:
        from backend.services.notifications import mark_notification_read
        removed = mark_notification_read(current_user.id, notification_id)
        return {"success": removed}
    except Exception as e:
        return {"success": False, "error": str(e)}
