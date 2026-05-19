"""
Celery tasks for HR.ai.

Tasks:
  - send_meeting_confirmation   : Email candidate immediately when meeting scheduled
  - send_meeting_reminder       : Email candidate 24h before meeting (ETA task)
  - generate_screening_report   : Build CSV report of screening results in background
  - send_test_email             : Send a Gmail/SMTP verification email
  - cleanup_expired_notifications: Periodic cleanup of old Redis notifications
"""
from __future__ import annotations

import csv
import io
import logging
import mimetypes
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

import requests

from backend.celery_app import celery_app

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Email helper
# ---------------------------------------------------------------------------

def _send_email(
  to_email: str,
  subject: str,
  html_body: str,
  attachment_name: str = None,
  attachment_bytes: bytes = None,
) -> bool:
  """Send email via configured provider. Returns True on success, False on failure."""
  from backend.config import settings

  if settings.email_provider.lower() == "mailtrap":
    if not settings.has_mailtrap_config():
      logger.warning("Mailtrap not configured — skipping email send.")
      return False

    payload = {
      "from": {
        "email": settings.mailtrap_sender_email,
        "name": settings.mailtrap_sender_name,
      },
      "to": [{"email": to_email}],
      "subject": subject,
      "html": html_body,
      "text": "HR.ai notification",
      "category": "HR.ai",
    }

    if attachment_name and attachment_bytes:
      import base64

      mime_type = mimetypes.guess_type(attachment_name)[0] or "application/octet-stream"
      payload["attachments"] = [
        {
          "filename": attachment_name,
          "content": base64.b64encode(attachment_bytes).decode("utf-8"),
          "type": mime_type,
          "disposition": "attachment",
        }
      ]

    try:
      response = requests.post(
        "https://send.api.mailtrap.io/api/send",
        headers={
          "Authorization": f"Bearer {settings.mailtrap_api_token}",
          "Content-Type": "application/json",
        },
        json=payload,
        timeout=20,
      )
      response.raise_for_status()
      logger.info(f"Mailtrap email sent to {to_email}: {subject}")
      return True
    except Exception as e:
      logger.error(f"Mailtrap email send failed to {to_email}: {e}")
      return False

  if not settings.has_smtp_config():
    logger.warning("SMTP not configured — skipping email send.")
    return False

  try:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_user}>"
    msg["To"] = to_email

    msg.attach(MIMEText(html_body, "html"))

    if attachment_name and attachment_bytes:
      part = MIMEBase("application", "octet-stream")
      part.set_payload(attachment_bytes)
      encoders.encode_base64(part)
      part.add_header("Content-Disposition", f'attachment; filename="{attachment_name}"')
      msg.attach(part)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
      server.ehlo()
      server.starttls()
      server.login(settings.smtp_user, settings.smtp_pass)
      server.sendmail(settings.smtp_user, to_email, msg.as_string())

    logger.info(f"Email sent to {to_email}: {subject}")
    return True
  except Exception as e:
    logger.error(f"Email send failed to {to_email}: {e}")
    return False


@celery_app.task(name="backend.tasks.send_test_email", bind=True, max_retries=1, default_retry_delay=30)
def send_test_email(self, recipient_email: str, sender_name: str = "Admin"):
    """Send a test email to validate the configured email provider."""
    try:
        html = f"""
        <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
          <div style="background:#10B981;padding:20px;border-radius:8px 8px 0 0;">
            <h2 style="color:white;margin:0;">SMTP Test Successful</h2>
          </div>
          <div style="border:1px solid #e2e8f0;padding:24px;border-radius:0 0 8px 8px;">
            <p>Hi,</p>
            <p>This is a test email from <strong>HR.ai</strong>.</p>
            <p>If you received this, email delivery is configured correctly and meeting emails will be delivered.</p>
            <p><strong>Triggered by:</strong> {sender_name}</p>
            <p><strong>Sent at:</strong> {datetime.utcnow().strftime('%d %b %Y, %I:%M %p UTC')}</p>
          </div>
        </body></html>
        """
        return _send_email(recipient_email, "HR.ai SMTP Test Email", html)
    except Exception as exc:
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Task 1 — Meeting Confirmation Email (sent immediately on scheduling)
# ---------------------------------------------------------------------------

@celery_app.task(name="backend.tasks.send_meeting_confirmation", bind=True, max_retries=3, default_retry_delay=60)
def send_meeting_confirmation(self, candidate_email: str, candidate_name: str,
                               meeting_title: str, meeting_url: str,
                               scheduled_at_iso: str, notes: str = ""):
    """Send an immediate confirmation email to the candidate when meeting is created."""
    try:
        meeting_dt = datetime.fromisoformat(scheduled_at_iso)
        meeting_str = meeting_dt.strftime("%A, %d %B %Y at %I:%M %p UTC")

        html = f"""
        <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
          <div style="background:#6366F1;padding:20px;border-radius:8px 8px 0 0;">
            <h2 style="color:white;margin:0;">📅 Interview Scheduled</h2>
          </div>
          <div style="border:1px solid #e2e8f0;padding:24px;border-radius:0 0 8px 8px;">
            <p>Hi <strong>{candidate_name}</strong>,</p>
            <p>Your interview has been scheduled. Here are the details:</p>
            <table style="width:100%;border-collapse:collapse;margin:16px 0;">
              <tr><td style="padding:8px;color:#64748b;width:140px;">Title</td>
                  <td style="padding:8px;font-weight:600;">{meeting_title}</td></tr>
              <tr style="background:#f8fafc;">
                  <td style="padding:8px;color:#64748b;">Date & Time</td>
                  <td style="padding:8px;font-weight:600;">{meeting_str}</td></tr>
              {"<tr><td style='padding:8px;color:#64748b;'>Agenda</td><td style='padding:8px;'>" + notes + "</td></tr>" if notes else ""}
            </table>
            <div style="text-align:center;margin:24px 0;">
              <a href="{meeting_url}" style="background:#6366F1;color:white;padding:12px 28px;
                 border-radius:8px;text-decoration:none;font-weight:600;font-size:16px;">
                Join Meeting (Jitsi Meet)
              </a>
            </div>
            <p style="color:#64748b;font-size:13px;">
              You will receive a reminder 24 hours before the meeting.<br>
              Save this link: <a href="{meeting_url}">{meeting_url}</a>
            </p>
            <hr style="border-color:#e2e8f0;">
            <p style="color:#94a3b8;font-size:12px;">HR.ai — Automated HR Platform</p>
          </div>
        </body></html>
        """
        return _send_email(candidate_email, f"Interview Scheduled: {meeting_title}", html)
    except Exception as exc:
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Task 2 — Meeting Reminder (scheduled with ETA = meeting_time - 24h)
# ---------------------------------------------------------------------------

@celery_app.task(name="backend.tasks.send_meeting_reminder", bind=True, max_retries=3, default_retry_delay=300)
def send_meeting_reminder(self, candidate_email: str, candidate_name: str,
                           meeting_title: str, meeting_url: str,
                           scheduled_at_iso: str):
    """Email reminder sent 24 hours before the meeting. Triggered with ETA."""
    try:
        meeting_dt = datetime.fromisoformat(scheduled_at_iso)
        meeting_str = meeting_dt.strftime("%A, %d %B %Y at %I:%M %p UTC")

        html = f"""
        <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
          <div style="background:#F59E0B;padding:20px;border-radius:8px 8px 0 0;">
            <h2 style="color:white;margin:0;">🔔 Interview Tomorrow!</h2>
          </div>
          <div style="border:1px solid #e2e8f0;padding:24px;border-radius:0 0 8px 8px;">
            <p>Hi <strong>{candidate_name}</strong>,</p>
            <p>This is your <strong>24-hour reminder</strong> for your upcoming interview.</p>
            <div style="background:#FEF3C7;border:1px solid #F59E0B;border-radius:8px;padding:16px;margin:16px 0;">
              <p style="margin:0;font-size:18px;font-weight:700;">{meeting_title}</p>
              <p style="margin:4px 0 0;color:#92400E;">{meeting_str}</p>
            </div>
            <div style="text-align:center;margin:24px 0;">
              <a href="{meeting_url}" style="background:#F59E0B;color:white;padding:12px 28px;
                 border-radius:8px;text-decoration:none;font-weight:600;font-size:16px;">
                Join Meeting Now
              </a>
            </div>
            <p style="color:#64748b;font-size:13px;">
              Tips: Test your camera/mic before joining. Be ready 5 minutes early.
            </p>
            <hr style="border-color:#e2e8f0;">
            <p style="color:#94a3b8;font-size:12px;">HR.ai — Automated HR Platform</p>
          </div>
        </body></html>
        """
        return _send_email(candidate_email, f"Reminder: Interview Tomorrow — {meeting_title}", html)
    except Exception as exc:
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Task 3 — Generate Screening Report CSV (background)
# ---------------------------------------------------------------------------

@celery_app.task(name="backend.tasks.generate_screening_report", bind=True, max_retries=2)
def generate_screening_report(self, screening_results: list[dict], admin_email: str, job_title: str = "Position"):
    """
    Generate a CSV screening report and email it to the admin.
    Runs in the background so the admin doesn't wait.
    """
    try:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Rank", "Candidate Name", "Email", "ATS Score", "Experience Level",
            "Recommendation", "Strengths", "Missing Skills", "Interview Eligible"
        ])

        sorted_results = sorted(screening_results, key=lambda x: x.get("ats_score", 0), reverse=True)
        for rank, r in enumerate(sorted_results, 1):
            writer.writerow([
                rank,
                r.get("candidate_name", ""),
                r.get("candidate_email", ""),
                f"{r.get('ats_score', 0):.1f}%",
                r.get("experience_level", ""),
                r.get("recommendation", "").replace("_", " ").title(),
                "; ".join(r.get("strengths", [])[:3]),
                "; ".join(r.get("missing_skills", [])[:3]),
                "Yes" if r.get("ats_score", 0) >= 65 else "No",
            ])

        csv_bytes = output.getvalue().encode("utf-8")
        filename = f"screening_report_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.csv"

        shortlisted = sum(1 for r in sorted_results if r.get("ats_score", 0) >= 65)
        avg_score = sum(r.get("ats_score", 0) for r in sorted_results) / len(sorted_results) if sorted_results else 0

        html = f"""
        <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
          <div style="background:#6366F1;padding:20px;border-radius:8px 8px 0 0;">
            <h2 style="color:white;margin:0;">📊 Screening Report Ready</h2>
          </div>
          <div style="border:1px solid #e2e8f0;padding:24px;border-radius:0 0 8px 8px;">
            <p>Your screening report for <strong>{job_title}</strong> is attached.</p>
            <table style="width:100%;border-collapse:collapse;margin:16px 0;">
              <tr><td style="padding:8px;color:#64748b;">Total Screened</td>
                  <td style="padding:8px;font-weight:600;">{len(sorted_results)}</td></tr>
              <tr style="background:#f8fafc;">
                  <td style="padding:8px;color:#64748b;">Shortlisted (≥65%)</td>
                  <td style="padding:8px;font-weight:600;color:#10B981;">{shortlisted}</td></tr>
              <tr><td style="padding:8px;color:#64748b;">Average ATS Score</td>
                  <td style="padding:8px;font-weight:600;">{avg_score:.1f}%</td></tr>
            </table>
            <p style="color:#64748b;font-size:13px;">Full details in the attached CSV file.</p>
            <hr style="border-color:#e2e8f0;">
            <p style="color:#94a3b8;font-size:12px;">HR.ai — Automated HR Platform</p>
          </div>
        </body></html>
        """
        return _send_email(
            admin_email,
            f"Screening Report: {job_title} ({len(sorted_results)} candidates)",
            html,
            attachment_name=filename,
            attachment_bytes=csv_bytes,
        )
    except Exception as exc:
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Task 4 — Periodic cleanup of expired Redis notifications
# ---------------------------------------------------------------------------

@celery_app.task(name="backend.tasks.cleanup_expired_notifications")
def cleanup_expired_notifications():
    """Remove Redis notifications for meetings that already happened (> 2 days ago)."""
    try:
        import time
        from backend.services.notifications import get_redis

        r = get_redis()
        cutoff = time.time() - (2 * 86400)  # 2 days ago
        # Scan all notification keys and remove expired ones
        for key in r.scan_iter("notifications:*"):
            r.zremrangebyscore(key, "-inf", cutoff)
        logger.info("Cleaned up expired Redis notifications.")
    except Exception as e:
        logger.warning(f"Notification cleanup failed: {e}")
