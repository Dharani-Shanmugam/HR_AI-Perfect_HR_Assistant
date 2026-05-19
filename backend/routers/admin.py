from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth import get_admin_user
from backend.config import settings
from backend.database import Document, ScheduledMeeting, ScreeningResult, User, get_db
from backend.models import (
    CandidateAnalysis,
    InterviewRequest,
    InterviewResponse,
    InterviewWorkbenchRequest,
    InterviewWorkbenchResponse,
    ScreeningRequest,
    ScreeningResultResponse,
)
from backend.services.interview_service import generate_interview_questions
from backend.tasks import send_test_email
from backend.services.screening_service import (
    analyze_candidate,
    get_resume_text_for_user,
    screen_resume_against_jd,
)

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/email/status")
async def get_email_status(
    admin: User = Depends(get_admin_user),
):
    provider = settings.email_provider.lower()
    configured = settings.has_mailtrap_config() if provider == "mailtrap" else settings.has_smtp_config()
    return {
        "provider": provider,
        "configured": configured,
        "smtp_host": settings.smtp_host,
        "smtp_port": settings.smtp_port,
        "smtp_user": settings.smtp_user,
        "smtp_from_name": settings.smtp_from_name,
        "mailtrap_sender_email": settings.mailtrap_sender_email,
    }


@router.post("/email/test")
async def trigger_test_email(
    email: Optional[str] = None,
    admin: User = Depends(get_admin_user),
):
    provider = settings.email_provider.lower()
    if provider == "mailtrap":
        if not settings.has_mailtrap_config():
            raise HTTPException(status_code=400, detail="Mailtrap is not configured. Set a real MAILTRAP_API_TOKEN first.")
    elif not settings.has_smtp_config():
        raise HTTPException(status_code=400, detail="SMTP is not configured. Set SMTP_USER and SMTP_PASS first.")

    recipient = email or admin.email
    result = send_test_email.delay(recipient_email=recipient, sender_name=admin.full_name)
    return {"success": True, "recipient": recipient, "task_id": str(result)}


@router.get("/candidates")
async def list_candidates(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    candidates = db.query(User).filter(User.role == "user").order_by(User.created_at.desc()).all()
    result = []
    for c in candidates:
        doc_count = db.query(Document).filter(Document.user_id == c.id).count()
        has_resume = db.query(Document).filter(
            Document.user_id == c.id,
            Document.document_type == "resume",
        ).first() is not None

        # Check if already screened
        screening = db.query(ScreeningResult).filter(
            ScreeningResult.candidate_id == c.id,
        ).order_by(ScreeningResult.created_at.desc()).first()

        result.append({
            "id": c.id,
            "email": c.email,
            "full_name": c.full_name,
            "phone": c.phone,
            "experience_years": c.experience_years,
            "skills": c.skills_list,
            "department": c.department,
            "position_applied": c.position_applied,
            "document_count": doc_count,
            "has_resume": has_resume or c.resume_path is not None,
            "created_at": c.created_at.isoformat(),
            "screening_status": screening.recommendation if screening else "not_screened",
            "ats_score": screening.ats_score if screening else None,
            "experience_level": screening.experience_level if screening else None,
        })
    return result


@router.get("/candidate/{candidate_id}")
async def get_candidate_detail(
    candidate_id: int,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    candidate = db.query(User).filter(User.id == candidate_id, User.role == "user").first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    documents = db.query(Document).filter(Document.user_id == candidate_id).all()
    screenings = (
        db.query(ScreeningResult)
        .filter(ScreeningResult.candidate_id == candidate_id)
        .order_by(ScreeningResult.created_at.desc())
        .all()
    )

    return {
        "id": candidate.id,
        "email": candidate.email,
        "full_name": candidate.full_name,
        "phone": candidate.phone,
        "experience_years": candidate.experience_years,
        "skills": candidate.skills_list,
        "department": candidate.department,
        "position_applied": candidate.position_applied,
        "created_at": candidate.created_at.isoformat(),
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "document_type": d.document_type,
                "status": d.status,
                "created_at": d.created_at.isoformat(),
            }
            for d in documents
        ],
        "screening_results": [
            {
                "id": s.id,
                "ats_score": s.ats_score,
                "experience_level": s.experience_level,
                "recommendation": s.recommendation,
                "strengths": json.loads(s.strengths) if s.strengths else [],
                "weaknesses": json.loads(s.weaknesses) if s.weaknesses else [],
                "missing_skills": json.loads(s.missing_skills) if s.missing_skills else [],
                "detailed_analysis": s.detailed_analysis,
                "created_at": s.created_at.isoformat(),
            }
            for s in screenings
        ],
    }


@router.post("/screen", response_model=list[ScreeningResultResponse])
async def screen_candidates(
    request: ScreeningRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    # Get JD text
    jd_text = request.jd_text or ""
    if request.jd_document_id and not jd_text:
        jd_doc = db.query(Document).filter(Document.id == request.jd_document_id).first()
        if jd_doc:
            from backend.services.ingestion import extract_text
            try:
                jd_text = extract_text(jd_doc.file_path)
            except Exception:
                raise HTTPException(status_code=400, detail="Could not read JD document")

    if not jd_text:
        raise HTTPException(status_code=400, detail="Job description text or document is required")

    results = []
    for candidate_id in request.candidate_ids:
        candidate = db.query(User).filter(User.id == candidate_id, User.role == "user").first()
        if not candidate:
            continue

        resume_text = get_resume_text_for_user(candidate_id)
        if not resume_text:
            results.append(
                ScreeningResultResponse(
                    candidate_id=candidate_id,
                    candidate_name=candidate.full_name,
                    candidate_email=candidate.email,
                    ats_score=0,
                    experience_level="unknown",
                    strengths=[],
                    weaknesses=["No resume found in the system"],
                    missing_skills=[],
                    recommendation="not_shortlisted",
                    detailed_analysis="Cannot screen candidate: no resume document found.",
                )
            )
            continue

        screening = screen_resume_against_jd(
            resume_text=resume_text,
            jd_text=jd_text,
            candidate_name=candidate.full_name,
            candidate_skills=candidate.skills_list,
            experience_years=candidate.experience_years,
        )

        # Save screening result
        sr = ScreeningResult(
            admin_id=admin.id,
            candidate_id=candidate_id,
            jd_document_id=request.jd_document_id,
            ats_score=screening.get("ats_score", 0),
            experience_level=screening.get("experience_level", "unknown"),
            strengths=json.dumps(screening.get("strengths", [])),
            weaknesses=json.dumps(screening.get("weaknesses", [])),
            missing_skills=json.dumps(screening.get("missing_skills", [])),
            recommendation=screening.get("recommendation", "review"),
            detailed_analysis=screening.get("detailed_analysis", ""),
        )
        db.add(sr)
        db.commit()

        # ── Auto-schedule interview meeting if ATS ≥ 65% ──────────────────
        auto_meeting_url = None
        auto_meeting_scheduled_at = None
        ats_score_val = screening.get("ats_score", 0)

        if ats_score_val >= 65:
            # Skip if meeting already exists for this candidate (avoid duplicates)
            existing = (
                db.query(ScheduledMeeting)
                .filter(
                    ScheduledMeeting.candidate_email == candidate.email,
                    ScheduledMeeting.status == "scheduled",
                )
                .first()
            )
            if not existing:
                room_name = f"HRAi-{uuid.uuid4().hex[:12].upper()}"
                meeting_url = f"https://meet.jit.si/{room_name}"
                # Schedule 5 calendar days from now at 10:00 AM UTC
                meeting_time = (datetime.utcnow() + timedelta(days=5)).replace(
                    hour=10, minute=0, second=0, microsecond=0
                )
                auto_meeting = ScheduledMeeting(
                    title=f"Interview – {candidate.full_name}",
                    candidate_name=candidate.full_name,
                    candidate_email=candidate.email,
                    candidate_user_id=candidate.id,
                    scheduled_by_id=admin.id,
                    meeting_url=meeting_url,
                    room_name=room_name,
                    scheduled_at=meeting_time,
                    notes=(
                        f"Auto-scheduled: ATS score {ats_score_val:.1f}% ≥ 65% threshold. "
                        "Candidate will be notified 24 hours before the meeting."
                    ),
                    status="scheduled",
                )
                db.add(auto_meeting)
                db.commit()
                db.refresh(auto_meeting)
                auto_meeting_url = meeting_url
                auto_meeting_scheduled_at = meeting_time.isoformat()

                # ── Schedule Redis in-app notification + Celery email tasks ────
                try:
                    from backend.services.notifications import schedule_notification
                    from backend.tasks import send_meeting_confirmation, send_meeting_reminder
                    notify_at = meeting_time - timedelta(days=1)
                    # In-app Redis notification (1 day before)
                    schedule_notification(
                        user_id=candidate.id,
                        meeting_id=auto_meeting.id,
                        notify_at=notify_at,
                        title="Interview Scheduled 🎉",
                        message=(
                            f"Your interview is tomorrow at 10:00 AM. "
                            f"Position: {candidate.position_applied or 'Role'}"
                        ),
                        meeting_url=meeting_url,
                        scheduled_at=meeting_time,
                    )
                    # Email: immediate confirmation
                    send_meeting_confirmation.delay(
                        candidate_email=candidate.email,
                        candidate_name=candidate.full_name,
                        meeting_title=f"Interview – {candidate.full_name}",
                        meeting_url=meeting_url,
                        scheduled_at_iso=meeting_time.isoformat(),
                        notes=f"ATS Score: {ats_score_val:.1f}%",
                    )
                    # Email: 24h reminder (ETA task)
                    send_meeting_reminder.apply_async(
                        kwargs=dict(
                            candidate_email=candidate.email,
                            candidate_name=candidate.full_name,
                            meeting_title=f"Interview – {candidate.full_name}",
                            meeting_url=meeting_url,
                            scheduled_at_iso=meeting_time.isoformat(),
                        ),
                        eta=notify_at,
                    )
                except Exception as notif_err:
                    # Non-critical — meeting is saved, notification scheduling failed
                    import logging
                    logging.getLogger(__name__).warning(
                        f"Notification scheduling failed: {notif_err}"
                    )
            else:
                auto_meeting_url = existing.meeting_url
                auto_meeting_scheduled_at = existing.scheduled_at.isoformat()

        results.append(
            ScreeningResultResponse(
                candidate_id=candidate_id,
                candidate_name=candidate.full_name,
                candidate_email=candidate.email,
                ats_score=ats_score_val,
                experience_level=screening.get("experience_level", "unknown"),
                strengths=screening.get("strengths", []),
                weaknesses=screening.get("weaknesses", []),
                missing_skills=screening.get("missing_skills", []),
                recommendation=screening.get("recommendation", "review"),
                detailed_analysis=screening.get("detailed_analysis", ""),
                meeting_auto_scheduled=auto_meeting_url is not None,
                meeting_url=auto_meeting_url,
                meeting_scheduled_at=auto_meeting_scheduled_at,
            )
        )

    # ── Background: generate CSV report and email to admin ────────────────
    try:
        from backend.tasks import generate_screening_report
        report_payload = [
            {
                "candidate_name": r.candidate_name,
                "candidate_email": r.candidate_email,
                "ats_score": r.ats_score,
                "experience_level": r.experience_level,
                "recommendation": r.recommendation,
                "strengths": r.strengths,
                "missing_skills": r.missing_skills,
            }
            for r in results
        ]
        generate_screening_report.delay(
            screening_results=report_payload,
            admin_email=admin.email,
            job_title=(request.jd_text or "")[:60] if request.jd_text else "Position",
        )
    except Exception as report_err:
        import logging
        logging.getLogger(__name__).warning(f"Screening report task failed: {report_err}")

    return results


@router.post("/analyze-candidate", response_model=CandidateAnalysis)
async def analyze_candidate_endpoint(
    candidate_id: int,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    candidate = db.query(User).filter(User.id == candidate_id, User.role == "user").first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    resume_text = get_resume_text_for_user(candidate_id)
    if not resume_text:
        raise HTTPException(status_code=400, detail="No resume found for this candidate")

    analysis = analyze_candidate(
        resume_text=resume_text,
        candidate_name=candidate.full_name,
        experience_years=candidate.experience_years,
        skills=candidate.skills_list,
    )

    return CandidateAnalysis(
        candidate_id=candidate_id,
        full_name=candidate.full_name,
        email=candidate.email,
        experience_level=analysis.get("experience_level", "unknown"),
        experience_years=candidate.experience_years,
        skills=analysis.get("core_competencies", candidate.skills_list),
        resume_summary=analysis.get("resume_summary", ""),
        strengths=analysis.get("strengths", []),
        areas_of_improvement=analysis.get("areas_of_improvement", []),
    )


@router.post("/interview-questions", response_model=InterviewResponse)
async def generate_interview(
    request: InterviewRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    candidate = db.query(User).filter(User.id == request.candidate_id, User.role == "user").first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    resume_text = get_resume_text_for_user(request.candidate_id)

    # Get latest screening for experience level
    screening = (
        db.query(ScreeningResult)
        .filter(ScreeningResult.candidate_id == request.candidate_id)
        .order_by(ScreeningResult.created_at.desc())
        .first()
    )
    experience_level = screening.experience_level if screening else "intermediate"

    # Get JD text if available
    jd_text = ""
    if screening and screening.jd_document_id:
        jd_doc = db.query(Document).filter(Document.id == screening.jd_document_id).first()
        if jd_doc:
            from backend.services.ingestion import extract_text
            try:
                jd_text = extract_text(jd_doc.file_path)
            except Exception:
                pass

    questions = generate_interview_questions(
        candidate_name=candidate.full_name,
        experience_level=experience_level,
        resume_text=resume_text or "No resume available",
        round_type=request.round_type,
        difficulty=request.difficulty or "medium",
        num_questions=request.num_questions or 10,
        jd_text=jd_text,
    )

    return InterviewResponse(
        candidate_name=candidate.full_name,
        experience_level=experience_level,
        round_type=request.round_type,
        questions=questions,
    )


@router.post("/interview-workbench", response_model=InterviewWorkbenchResponse)
async def generate_interview_workbench(
    request: InterviewWorkbenchRequest,
    admin: User = Depends(get_admin_user),
):
    if not request.resume_text.strip():
        raise HTTPException(status_code=400, detail="Resume text is required")
    if not request.jd_text.strip():
        raise HTTPException(status_code=400, detail="Job description text is required")

    candidate_name = (request.candidate_name or "Candidate").strip() or "Candidate"
    screening = screen_resume_against_jd(
        resume_text=request.resume_text,
        jd_text=request.jd_text,
        candidate_name=candidate_name,
    )

    ats_score = float(screening.get("ats_score", 0) or 0)
    ats_threshold = float(request.ats_threshold or 65.0)
    eligible = ats_score >= ats_threshold
    recommendation = screening.get("recommendation", "review")
    experience_level = screening.get("experience_level", "intermediate")

    if eligible:
        eligibility_message = f"Eligible for interview rounds. ATS score {ats_score:.1f}% is above the {ats_threshold:.0f}% threshold."
    else:
        eligibility_message = f"Not eligible for interview rounds. ATS score {ats_score:.1f}% is below the {ats_threshold:.0f}% threshold."

    job_questions = []
    candidate_questions = []
    if eligible or request.force_generate:
        job_questions = generate_interview_questions(
            candidate_name=candidate_name,
            experience_level=experience_level,
            resume_text=request.resume_text,
            round_type=request.round_type,
            difficulty=request.difficulty or "medium",
            num_questions=request.job_question_count or 10,
            jd_text=request.jd_text,
            focus="job",
        )
        candidate_questions = generate_interview_questions(
            candidate_name=candidate_name,
            experience_level=experience_level,
            resume_text=request.resume_text,
            round_type=request.round_type,
            difficulty=request.difficulty or "medium",
            num_questions=request.candidate_question_count or 10,
            jd_text=request.jd_text,
            focus="candidate",
        )

    return InterviewWorkbenchResponse(
        candidate_name=candidate_name,
        experience_level=experience_level,
        round_type=request.round_type,
        ats_score=ats_score,
        ats_threshold=ats_threshold,
        eligible=eligible,
        eligibility_message=eligibility_message,
        recommendation=recommendation,
        strengths=screening.get("strengths", []),
        weaknesses=screening.get("weaknesses", []),
        missing_skills=screening.get("missing_skills", []),
        detailed_analysis=screening.get("detailed_analysis", ""),
        job_questions=job_questions,
        candidate_questions=candidate_questions,
    )


@router.delete("/candidate/{candidate_id}")
async def delete_candidate(
    candidate_id: int,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Delete a candidate user and all their associated data (admin only)"""
    candidate = db.query(User).filter(User.id == candidate_id, User.role == "user").first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    
    # Prevent deleting admin users
    if candidate.role == "admin":
        raise HTTPException(status_code=403, detail="Cannot delete admin users")
    
    # Delete associated data
    import os
    from backend.vector_store.chroma_store import delete_by_metadata
    
    # Delete from vector store
    try:
        delete_by_metadata({"user_id": candidate_id})
    except Exception as e:
        # Log but continue - vector store deletion is not critical
        print(f"Warning: Could not delete vector store data for user {candidate_id}: {e}")
    
    # Delete documents
    documents = db.query(Document).filter(Document.user_id == candidate_id).all()
    for doc in documents:
        # Delete physical file
        if os.path.exists(doc.file_path):
            try:
                os.remove(doc.file_path)
            except Exception as e:
                print(f"Warning: Could not delete file {doc.file_path}: {e}")
        db.delete(doc)
    
    # Delete chat sessions and messages
    from backend.database import ChatSession, ChatMessage
    sessions = db.query(ChatSession).filter(ChatSession.user_id == candidate_id).all()
    for session in sessions:
        db.query(ChatMessage).filter(ChatMessage.session_id == session.id).delete()
        db.delete(session)
    
    # Delete screening results
    db.query(ScreeningResult).filter(ScreeningResult.candidate_id == candidate_id).delete()
    
    # Delete user folder
    user_dir = os.path.join(settings.upload_dir, str(candidate_id))
    if os.path.exists(user_dir):
        try:
            import shutil
            shutil.rmtree(user_dir)
        except Exception as e:
            print(f"Warning: Could not delete user directory {user_dir}: {e}")
    
    # Finally, delete the user
    db.delete(candidate)
    db.commit()
    
    return {"message": f"Candidate {candidate.full_name} deleted successfully", "deleted_user_id": candidate_id}
