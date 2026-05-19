from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from backend.config import settings

engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(50), default="user")  # "user" or "admin"
    phone = Column(String(50), nullable=True)
    experience_years = Column(Float, default=0)
    skills = Column(Text, nullable=True)  # JSON list
    resume_path = Column(String(500), nullable=True)
    department = Column(String(255), nullable=True)
    position_applied = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    documents = relationship("Document", back_populates="owner")
    chat_sessions = relationship("ChatSession", back_populates="user")
    screening_results = relationship(
        "ScreeningResult", foreign_keys="ScreeningResult.candidate_id", back_populates="candidate"
    )

    @property
    def skills_list(self) -> list[str]:
        if self.skills:
            return json.loads(self.skills)
        return []

    @skills_list.setter
    def skills_list(self, value: list[str]):
        self.skills = json.dumps(value)


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False)  # pdf, docx, txt
    file_path = Column(String(500), nullable=False)
    document_type = Column(String(100), default="other")  # resume, jd, policy, handbook, offer_letter, other
    status = Column(String(50), default="processing")  # processing, ready, error
    chunk_count = Column(Integer, default=0)
    file_size = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="documents")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(500), default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", order_by="ChatMessage.created_at")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String(50), nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    sources = Column(Text, nullable=True)  # JSON list of source citations
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("ChatSession", back_populates="messages")


class ScreeningResult(Base):
    __tablename__ = "screening_results"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    candidate_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    jd_document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    ats_score = Column(Float, default=0.0)
    experience_level = Column(String(50), nullable=True)  # fresher, intermediate, experienced
    strengths = Column(Text, nullable=True)  # JSON
    weaknesses = Column(Text, nullable=True)  # JSON
    missing_skills = Column(Text, nullable=True)  # JSON
    recommendation = Column(String(100), nullable=True)  # shortlisted, not_shortlisted, review
    detailed_analysis = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    candidate = relationship("User", foreign_keys=[candidate_id], back_populates="screening_results")


class ScheduledMeeting(Base):
    __tablename__ = "scheduled_meetings"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    candidate_name = Column(String(255), nullable=False)
    candidate_email = Column(String(255), nullable=False)
    candidate_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    scheduled_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    meeting_url = Column(String(1000), nullable=False)
    room_name = Column(String(255), nullable=False)
    scheduled_at = Column(DateTime, nullable=False)
    notes = Column(Text, nullable=True)
    status = Column(String(50), default="scheduled")  # scheduled, completed, cancelled
    created_at = Column(DateTime, default=datetime.utcnow)

    candidate_user = relationship("User", foreign_keys=[candidate_user_id])
    scheduled_by = relationship("User", foreign_keys=[scheduled_by_id])


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    attendance_date = Column(Date, nullable=False, index=True)
    check_in_time = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)
    status = Column(String(50), default="present")  # present, late, absent, on_leave, wfh
    work_mode = Column(String(50), default="office")  # office, wfh, hybrid
    shift_name = Column(String(100), default="General")
    location = Column(String(255), nullable=True)
    late_minutes = Column(Integer, default=0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    leave_type = Column(String(50), default="annual")  # annual, sick, casual, unpaid
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    days_count = Column(Float, default=1.0)
    reason = Column(Text, nullable=True)
    status = Column(String(50), default="pending")  # pending, approved, rejected
    manager_comment = Column(Text, nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id])


class PayrollRecord(Base):
    __tablename__ = "payroll_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    pay_period = Column(String(20), nullable=False, index=True)  # YYYY-MM
    base_pay = Column(Float, default=0.0)
    bonus = Column(Float, default=0.0)
    deductions = Column(Float, default=0.0)
    overtime_hours = Column(Float, default=0.0)
    overtime_rate = Column(Float, default=0.0)
    overtime_pay = Column(Float, default=0.0)
    tax_amount = Column(Float, default=0.0)
    pf_amount = Column(Float, default=0.0)
    net_pay = Column(Float, default=0.0)
    payslip_note = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])
    created_by = relationship("User", foreign_keys=[created_by_id])


class PerformanceReview(Base):
    __tablename__ = "performance_reviews"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    review_cycle = Column(String(50), nullable=False)  # e.g. 2026-Q2
    self_review = Column(Text, nullable=True)
    manager_feedback = Column(Text, nullable=True)
    hr_feedback = Column(Text, nullable=True)
    employee_rating = Column(Float, nullable=True)
    manager_rating = Column(Float, nullable=True)
    final_rating = Column(Float, nullable=True)
    goals = Column(Text, nullable=True)  # JSON list
    promotion_recommendation = Column(String(100), nullable=True)
    status = Column(String(50), default="self_review_pending")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])
    reviewer = relationship("User", foreign_keys=[reviewer_id])


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session() -> Session:
    return SessionLocal()
