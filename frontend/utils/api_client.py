from __future__ import annotations

import os
import requests
from typing import Optional

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8004/api")


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _raise_with_detail(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        detail = ""
        try:
            payload = response.json()
            detail = payload.get("detail") or payload.get("message") or ""
        except ValueError:
            detail = response.text.strip()

        if detail:
            raise RuntimeError(detail) from exc
        raise


# --- Auth ---
def login(email: str, password: str) -> dict:
    r = requests.post(f"{API_BASE}/auth/login", json={"email": email, "password": password}, timeout=30)
    r.raise_for_status()
    return r.json()


def register(data: dict) -> dict:
    r = requests.post(f"{API_BASE}/auth/register", json=data, timeout=30)
    r.raise_for_status()
    return r.json()


def register_with_resume(form_data: dict, resume_file=None) -> dict:
    files = {}
    if resume_file:
        resume_file.seek(0)
        files["resume"] = (resume_file.name, resume_file, "application/octet-stream")
    r = requests.post(f"{API_BASE}/auth/register-with-resume", data=form_data, files=files if files else None, timeout=60)
    r.raise_for_status()
    return r.json()


def parse_resume_profile(resume_file) -> dict:
    resume_file.seek(0)
    files = {"resume": (resume_file.name, resume_file, "application/octet-stream")}
    r = requests.post(f"{API_BASE}/auth/parse-resume-profile", files=files, timeout=120)
    r.raise_for_status()
    return r.json()


def get_me(token: str) -> dict:
    r = requests.get(f"{API_BASE}/auth/me", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


# --- Documents ---
def upload_document(token: str, file, document_type: str = "other") -> dict:
    files = {"file": (file.name, file, "application/octet-stream")}
    data = {"document_type": document_type}
    r = requests.post(f"{API_BASE}/documents/upload", headers=_headers(token), files=files, data=data, timeout=120)
    r.raise_for_status()
    return r.json()


def list_documents(token: str) -> list:
    r = requests.get(f"{API_BASE}/documents/list", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def delete_document(token: str, doc_id: int) -> dict:
    r = requests.delete(f"{API_BASE}/documents/{doc_id}", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


# --- Chat ---
def send_message(token: str, message: str, session_id: Optional[int] = None) -> dict:
    payload = {"message": message}
    if session_id:
        payload["session_id"] = session_id
    r = requests.post(f"{API_BASE}/agent/chat", headers=_headers(token), json=payload, timeout=120)
    r.raise_for_status()
    return r.json()


def transcribe_chat_audio(token: str, audio_file) -> dict:
    audio_file.seek(0)
    filename = getattr(audio_file, "name", None) or "voice_prompt.wav"
    content_type = getattr(audio_file, "type", None) or "audio/wav"
    files = {"file": (filename, audio_file, content_type)}
    r = requests.post(f"{API_BASE}/agent/transcribe", headers=_headers(token), files=files, timeout=180)
    r.raise_for_status()
    return r.json()


def list_sessions(token: str) -> list:
    r = requests.get(f"{API_BASE}/chat/sessions", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def get_session_messages(token: str, session_id: int) -> list:
    r = requests.get(f"{API_BASE}/chat/sessions/{session_id}/messages", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def delete_session(token: str, session_id: int) -> dict:
    r = requests.delete(f"{API_BASE}/chat/sessions/{session_id}", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


# --- Admin ---
def get_candidates(token: str) -> list:
    r = requests.get(f"{API_BASE}/admin/candidates", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def get_email_status(token: str) -> dict:
    r = requests.get(f"{API_BASE}/admin/email/status", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def send_test_email(token: str, email: Optional[str] = None) -> dict:
    params = {"email": email} if email else None
    r = requests.post(f"{API_BASE}/admin/email/test", headers=_headers(token), params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def get_candidate_detail(token: str, candidate_id: int) -> dict:
    r = requests.get(f"{API_BASE}/admin/candidate/{candidate_id}", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def screen_candidates(token: str, candidate_ids: list[int], jd_text: str = "", jd_document_id: int = None) -> list:
    payload = {"candidate_ids": candidate_ids}
    if jd_text:
        payload["jd_text"] = jd_text
    if jd_document_id:
        payload["jd_document_id"] = jd_document_id
    r = requests.post(f"{API_BASE}/admin/screen", headers=_headers(token), json=payload, timeout=180)
    r.raise_for_status()
    return r.json()


def analyze_candidate(token: str, candidate_id: int) -> dict:
    r = requests.post(
        f"{API_BASE}/admin/analyze-candidate",
        headers=_headers(token),
        params={"candidate_id": candidate_id},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def generate_interview_questions(token: str, candidate_id: int, round_type: str, difficulty: str = "medium", num_questions: int = 10) -> dict:
    payload = {
        "candidate_id": candidate_id,
        "round_type": round_type,
        "difficulty": difficulty,
        "num_questions": num_questions,
    }
    r = requests.post(f"{API_BASE}/admin/interview-questions", headers=_headers(token), json=payload, timeout=120)
    r.raise_for_status()
    return r.json()


def generate_interview_workbench(
    token: str,
    candidate_name: str,
    resume_text: str,
    jd_text: str,
    round_type: str,
    difficulty: str = "medium",
    job_question_count: int = 10,
    candidate_question_count: int = 10,
    ats_threshold: float = 65.0,
    force_generate: bool = False,
) -> dict:
    payload = {
        "candidate_name": candidate_name,
        "resume_text": resume_text,
        "jd_text": jd_text,
        "round_type": round_type,
        "difficulty": difficulty,
        "job_question_count": job_question_count,
        "candidate_question_count": candidate_question_count,
        "ats_threshold": ats_threshold,
        "force_generate": force_generate,
    }
    r = requests.post(f"{API_BASE}/admin/interview-workbench", headers=_headers(token), json=payload, timeout=180)
    r.raise_for_status()
    return r.json()


def delete_candidate(token: str, candidate_id: int) -> dict:
    """Delete a candidate user (admin only)"""
    r = requests.delete(f"{API_BASE}/admin/candidate/{candidate_id}", headers=_headers(token), timeout=30)
    r.raise_for_status()
    return r.json()


# --- Meetings ---
def schedule_meeting(token: str, title: str, candidate_name: str, candidate_email: str, scheduled_at: str, notes: str = "") -> dict:
    payload = {
        "title": title,
        "candidate_name": candidate_name,
        "candidate_email": candidate_email,
        "scheduled_at": scheduled_at,
        "notes": notes,
    }
    r = requests.post(f"{API_BASE}/meetings/schedule", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def get_my_meetings(token: str) -> list:
    r = requests.get(f"{API_BASE}/meetings/my", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def get_all_meetings(token: str) -> list:
    r = requests.get(f"{API_BASE}/meetings/all", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def cancel_meeting(token: str, meeting_id: int) -> dict:
    r = requests.patch(f"{API_BASE}/meetings/{meeting_id}/cancel", headers=_headers(token), timeout=10)
    r.raise_for_status()
    return r.json()


def get_notifications(token: str) -> dict:
    """Fetch pending Redis notifications for the current user."""
    try:
        r = requests.get(f"{API_BASE}/meetings/notifications", headers=_headers(token), timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception:
        return {"notifications": [], "count": 0}


def dismiss_notification(token: str, notification_id: str) -> dict:
    """Dismiss (mark read) a notification."""
    try:
        r = requests.delete(f"{API_BASE}/meetings/notifications/{notification_id}", headers=_headers(token), timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception:
        return {"success": False}


# --- HR Operations ---
def get_my_profile(token: str) -> dict:
    r = requests.get(f"{API_BASE}/hr/profile/me", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def update_my_profile(token: str, payload: dict) -> dict:
    r = requests.put(f"{API_BASE}/hr/profile/me", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def attendance_check_in(token: str, payload: dict) -> dict:
    r = requests.post(f"{API_BASE}/hr/attendance/check-in", headers=_headers(token), json=payload, timeout=30)
    _raise_with_detail(r)
    return r.json()


def attendance_check_out(token: str, payload: dict | None = None) -> dict:
    r = requests.post(f"{API_BASE}/hr/attendance/check-out", headers=_headers(token), json=payload or {}, timeout=30)
    _raise_with_detail(r)
    return r.json()


def get_my_attendance_records(token: str, days: int = 14) -> list:
    r = requests.get(f"{API_BASE}/hr/attendance/me", headers=_headers(token), params={"days": days}, timeout=20)
    r.raise_for_status()
    return r.json()


def get_team_attendance(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/attendance/team", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def create_leave_request(token: str, payload: dict) -> dict:
    r = requests.post(f"{API_BASE}/hr/leaves", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def get_my_leaves(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/leaves/me", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def get_leave_balance(token: str) -> dict:
    r = requests.get(f"{API_BASE}/hr/leaves/balance", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def get_pending_leaves(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/leaves/pending", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def review_leave_request(token: str, leave_id: int, payload: dict) -> dict:
    r = requests.patch(f"{API_BASE}/hr/leaves/{leave_id}/review", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def create_payroll_record(token: str, payload: dict) -> dict:
    r = requests.post(f"{API_BASE}/hr/payroll", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def get_my_payroll(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/payroll/me", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def get_all_payroll(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/payroll/all", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def submit_self_review(token: str, payload: dict) -> dict:
    r = requests.post(f"{API_BASE}/hr/performance/self-review", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def finalize_performance_review(token: str, payload: dict) -> dict:
    r = requests.post(f"{API_BASE}/hr/performance/review", headers=_headers(token), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def get_my_reviews(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/performance/me", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def get_all_reviews(token: str) -> list:
    r = requests.get(f"{API_BASE}/hr/performance/all", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()


def get_hr_summary(token: str) -> dict:
    r = requests.get(f"{API_BASE}/hr/analytics/summary", headers=_headers(token), timeout=20)
    r.raise_for_status()
    return r.json()
