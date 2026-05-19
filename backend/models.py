from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, EmailStr


# --- Auth ---
class UserRegister(BaseModel):
    email: str
    password: str
    full_name: str
    phone: Optional[str] = None
    experience_years: Optional[float] = 0
    skills: Optional[list[str]] = []
    department: Optional[str] = None
    position_applied: Optional[str] = None


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    phone: Optional[str] = None
    experience_years: Optional[float] = 0
    skills: Optional[list[str]] = []
    department: Optional[str] = None
    position_applied: Optional[str] = None
    resume_path: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Documents ---
class DocumentResponse(BaseModel):
    id: int
    filename: str
    file_type: str
    document_type: str
    status: str
    chunk_count: int
    file_size: int
    created_at: datetime

    class Config:
        from_attributes = True


# --- Chat ---
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[int] = None


class ChatMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    sources: Optional[list[dict]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatResponse(BaseModel):
    session_id: int
    message: ChatMessageResponse
    sources: Optional[list[dict]] = None


class ChatSessionResponse(BaseModel):
    id: int
    title: str
    created_at: datetime
    message_count: int = 0

    class Config:
        from_attributes = True


# --- Screening ---
class ScreeningRequest(BaseModel):
    candidate_ids: list[int]
    jd_document_id: Optional[int] = None
    jd_text: Optional[str] = None


class ScreeningResultResponse(BaseModel):
    candidate_id: int
    candidate_name: str
    candidate_email: str
    ats_score: float
    experience_level: str
    strengths: list[str]
    weaknesses: list[str]
    missing_skills: list[str]
    recommendation: str
    detailed_analysis: str
    # Auto-meeting fields (populated when ATS >= 65%)
    meeting_auto_scheduled: bool = False
    meeting_url: Optional[str] = None
    meeting_scheduled_at: Optional[str] = None


class CandidateAnalysis(BaseModel):
    candidate_id: int
    full_name: str
    email: str
    experience_level: str
    experience_years: float
    skills: list[str]
    resume_summary: str
    strengths: list[str]
    areas_of_improvement: list[str]


# --- Interview ---
class InterviewRequest(BaseModel):
    candidate_id: int
    round_type: str  # technical, hr, managerial, behavioral
    difficulty: Optional[str] = "medium"  # easy, medium, hard
    num_questions: Optional[int] = 10


class InterviewWorkbenchRequest(BaseModel):
    candidate_name: Optional[str] = "Candidate"
    resume_text: str
    jd_text: str
    round_type: str  # technical, hr, managerial, behavioral
    difficulty: Optional[str] = "medium"
    job_question_count: Optional[int] = 10
    candidate_question_count: Optional[int] = 10
    ats_threshold: Optional[float] = 65.0
    force_generate: bool = False


class InterviewQuestion(BaseModel):
    question: str
    category: str
    difficulty: str
    evaluation_criteria: str
    expected_answer_points: list[str]


class InterviewResponse(BaseModel):
    candidate_name: str
    experience_level: str
    round_type: str
    questions: list[InterviewQuestion]


class InterviewWorkbenchResponse(BaseModel):
    candidate_name: str
    experience_level: str
    round_type: str
    ats_score: float
    ats_threshold: float
    eligible: bool
    eligibility_message: str
    recommendation: str
    strengths: list[str]
    weaknesses: list[str]
    missing_skills: list[str]
    detailed_analysis: str
    job_questions: list[InterviewQuestion]
    candidate_questions: list[InterviewQuestion]


# --- Meetings ---
class ScheduleMeetingRequest(BaseModel):
    title: str
    candidate_name: str
    candidate_email: str
    scheduled_at: datetime
    notes: Optional[str] = None


class MeetingResponse(BaseModel):
    id: int
    title: str
    candidate_name: str
    candidate_email: str
    candidate_user_id: Optional[int] = None
    scheduled_by_id: int
    meeting_url: str
    room_name: str
    scheduled_at: datetime
    notes: Optional[str] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- HR Operations ---
class UserProfileUpdate(BaseModel):
    full_name: str
    phone: Optional[str] = None
    department: Optional[str] = None
    position_applied: Optional[str] = None
    experience_years: Optional[float] = 0
    skills: Optional[list[str]] = []


class AttendanceCheckInRequest(BaseModel):
    work_mode: Optional[str] = "office"
    shift_name: Optional[str] = "General"
    location: Optional[str] = None
    notes: Optional[str] = None


class AttendanceCheckOutRequest(BaseModel):
    notes: Optional[str] = None


class AttendanceResponse(BaseModel):
    id: int
    user_id: int
    attendance_date: date
    check_in_time: Optional[datetime] = None
    check_out_time: Optional[datetime] = None
    status: str
    work_mode: str
    shift_name: Optional[str] = None
    location: Optional[str] = None
    late_minutes: int = 0
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class LeaveCreateRequest(BaseModel):
    leave_type: str
    start_date: date
    end_date: date
    reason: Optional[str] = None


class LeaveReviewRequest(BaseModel):
    status: str
    manager_comment: Optional[str] = None


class LeaveResponse(BaseModel):
    id: int
    user_id: int
    employee_name: str
    leave_type: str
    start_date: date
    end_date: date
    days_count: float
    reason: Optional[str] = None
    status: str
    manager_comment: Optional[str] = None
    reviewed_by_id: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class LeaveBalanceResponse(BaseModel):
    annual_total: float
    annual_used: float
    annual_remaining: float
    sick_total: float
    sick_used: float
    sick_remaining: float
    casual_total: float
    casual_used: float
    casual_remaining: float


class PayrollCreateRequest(BaseModel):
    user_id: int
    pay_period: str
    base_pay: float
    bonus: Optional[float] = 0
    deductions: Optional[float] = 0
    overtime_hours: Optional[float] = 0
    overtime_rate: Optional[float] = 0
    tax_percent: Optional[float] = 10
    pf_percent: Optional[float] = 12
    payslip_note: Optional[str] = None


class PayrollResponse(BaseModel):
    id: int
    user_id: int
    employee_name: str
    pay_period: str
    base_pay: float
    bonus: float
    deductions: float
    overtime_hours: float
    overtime_rate: float
    overtime_pay: float
    tax_amount: float
    pf_amount: float
    net_pay: float
    payslip_note: Optional[str] = None
    created_at: datetime


class PerformanceSelfReviewRequest(BaseModel):
    review_cycle: str
    self_review: str
    employee_rating: Optional[float] = None
    goals: Optional[list[str]] = []


class PerformanceManagerReviewRequest(BaseModel):
    user_id: int
    review_cycle: str
    manager_feedback: Optional[str] = None
    hr_feedback: Optional[str] = None
    manager_rating: Optional[float] = None
    final_rating: Optional[float] = None
    goals: Optional[list[str]] = []
    promotion_recommendation: Optional[str] = None
    status: Optional[str] = "finalized"


class PerformanceReviewResponse(BaseModel):
    id: int
    user_id: int
    employee_name: str
    review_cycle: str
    self_review: Optional[str] = None
    manager_feedback: Optional[str] = None
    hr_feedback: Optional[str] = None
    employee_rating: Optional[float] = None
    manager_rating: Optional[float] = None
    final_rating: Optional[float] = None
    goals: list[str] = []
    promotion_recommendation: Optional[str] = None
    status: str
    updated_at: datetime


class HRDashboardSummaryResponse(BaseModel):
    total_employees: int
    present_today: int
    late_today: int
    on_leave_today: int
    remote_today: int
    pending_leaves: int
    finalized_reviews: int
    payroll_runs_this_month: int
    weekly_attendance_trend: list[dict]

