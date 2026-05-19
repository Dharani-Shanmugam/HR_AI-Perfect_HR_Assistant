from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.config import settings
from backend.database import AttendanceRecord, LeaveRequest, PayrollRecord, PerformanceReview, User, get_db
from backend.models import (
    AttendanceCheckInRequest,
    AttendanceCheckOutRequest,
    AttendanceResponse,
    HRDashboardSummaryResponse,
    LeaveBalanceResponse,
    LeaveCreateRequest,
    LeaveResponse,
    LeaveReviewRequest,
    PayrollCreateRequest,
    PayrollResponse,
    PerformanceManagerReviewRequest,
    PerformanceReviewResponse,
    PerformanceSelfReviewRequest,
    UserProfileUpdate,
    UserResponse,
)

router = APIRouter(prefix="/api/hr", tags=["HR Operations"])

ANNUAL_LEAVE_TOTAL = 24.0
SICK_LEAVE_TOTAL = 12.0
CASUAL_LEAVE_TOTAL = 8.0
SHIFT_START_HOUR = 9
SHIFT_START_MINUTE = 30
SHIFT_END_HOUR = 18
SHIFT_END_MINUTE = 30
LATE_THRESHOLD_HOUR = 9
LATE_THRESHOLD_MINUTE = 50
DEFAULT_SHIFT_NAME = "9:30 AM - 6:30 PM"
APP_TZ = ZoneInfo(settings.app_timezone)


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _local_now() -> datetime:
    return datetime.now(APP_TZ)


def _local_today() -> date:
    return _local_now().date()


def _utc_naive_to_local(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).astimezone(APP_TZ)


def _calculate_attendance_status(record: AttendanceRecord) -> tuple[str, int]:
    if not record.check_in_time:
        return record.status, record.late_minutes or 0

    if record.work_mode == "leave" or record.status == "on_leave":
        return "on_leave", 0

    if record.work_mode == "wfh":
        return "wfh", 0

    local_check_in = _utc_naive_to_local(record.check_in_time)
    if local_check_in is None:
        return record.status, record.late_minutes or 0

    late_cutoff = datetime.combine(
        record.attendance_date,
        time(hour=LATE_THRESHOLD_HOUR, minute=LATE_THRESHOLD_MINUTE),
        tzinfo=APP_TZ,
    )
    late_minutes = max(0, int((local_check_in - late_cutoff).total_seconds() // 60)) if local_check_in > late_cutoff else 0
    status = "late" if late_minutes > 0 else "present"

    return status, late_minutes


def _normalize_attendance_record(record: AttendanceRecord) -> bool:
    status, late_minutes = _calculate_attendance_status(record)

    changed = record.status != status or record.late_minutes != late_minutes
    record.status = status
    record.late_minutes = late_minutes
    return changed


def _serialize_attendance(record: AttendanceRecord) -> AttendanceResponse:
    status, late_minutes = _calculate_attendance_status(record)
    return AttendanceResponse(
        id=record.id,
        user_id=record.user_id,
        attendance_date=record.attendance_date,
        check_in_time=record.check_in_time,
        check_out_time=record.check_out_time,
        status=status,
        work_mode=record.work_mode,
        shift_name=record.shift_name,
        location=record.location,
        late_minutes=late_minutes,
        notes=record.notes,
        created_at=record.created_at,
    )


def _serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        phone=user.phone,
        experience_years=user.experience_years,
        skills=user.skills_list,
        department=user.department,
        position_applied=user.position_applied,
        resume_path=user.resume_path,
        created_at=user.created_at,
    )


def _serialize_leave(leave: LeaveRequest) -> LeaveResponse:
    return LeaveResponse(
        id=leave.id,
        user_id=leave.user_id,
        employee_name=leave.user.full_name,
        leave_type=leave.leave_type,
        start_date=leave.start_date,
        end_date=leave.end_date,
        days_count=leave.days_count,
        reason=leave.reason,
        status=leave.status,
        manager_comment=leave.manager_comment,
        reviewed_by_id=leave.reviewed_by_id,
        reviewed_at=leave.reviewed_at,
        created_at=leave.created_at,
    )


def _serialize_payroll(record: PayrollRecord) -> PayrollResponse:
    return PayrollResponse(
        id=record.id,
        user_id=record.user_id,
        employee_name=record.user.full_name,
        pay_period=record.pay_period,
        base_pay=record.base_pay,
        bonus=record.bonus,
        deductions=record.deductions,
        overtime_hours=record.overtime_hours,
        overtime_rate=record.overtime_rate,
        overtime_pay=record.overtime_pay,
        tax_amount=record.tax_amount,
        pf_amount=record.pf_amount,
        net_pay=record.net_pay,
        payslip_note=record.payslip_note,
        created_at=record.created_at,
    )


def _serialize_review(review: PerformanceReview) -> PerformanceReviewResponse:
    return PerformanceReviewResponse(
        id=review.id,
        user_id=review.user_id,
        employee_name=review.user.full_name,
        review_cycle=review.review_cycle,
        self_review=review.self_review,
        manager_feedback=review.manager_feedback,
        hr_feedback=review.hr_feedback,
        employee_rating=review.employee_rating,
        manager_rating=review.manager_rating,
        final_rating=review.final_rating,
        goals=json.loads(review.goals) if review.goals else [],
        promotion_recommendation=review.promotion_recommendation,
        status=review.status,
        updated_at=review.updated_at,
    )


def _apply_leave_to_attendance(db: Session, leave: LeaveRequest) -> None:
    current_day = leave.start_date
    while current_day <= leave.end_date:
        attendance = (
            db.query(AttendanceRecord)
            .filter(
                AttendanceRecord.user_id == leave.user_id,
                AttendanceRecord.attendance_date == current_day,
            )
            .first()
        )
        if not attendance:
            attendance = AttendanceRecord(
                user_id=leave.user_id,
                attendance_date=current_day,
                status="on_leave",
                work_mode="leave",
                shift_name="Leave",
                notes=f"{leave.leave_type.title()} leave approved",
            )
            db.add(attendance)
        elif attendance.status in {"present", "late", "absent"}:
            attendance.status = "on_leave"
            attendance.work_mode = "leave"
        current_day += timedelta(days=1)


@router.get("/profile/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return _serialize_user(current_user)


@router.put("/profile/me", response_model=UserResponse)
def update_my_profile(
    request: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.full_name = request.full_name
    current_user.phone = request.phone
    current_user.department = request.department
    current_user.position_applied = request.position_applied
    current_user.experience_years = request.experience_years or 0
    current_user.skills_list = request.skills or []
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@router.post("/attendance/check-in", response_model=AttendanceResponse)
def check_in_attendance(
    request: AttendanceCheckInRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = _local_today()
    existing = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == current_user.id,
            AttendanceRecord.attendance_date == today,
        )
        .first()
    )
    if existing and existing.check_in_time:
        raise HTTPException(status_code=400, detail="Attendance already marked for today.")

    local_now = _local_now()
    late_cutoff = datetime.combine(today, time(hour=LATE_THRESHOLD_HOUR, minute=LATE_THRESHOLD_MINUTE))
    late_cutoff = late_cutoff.replace(tzinfo=APP_TZ)
    late_minutes = max(0, int((local_now - late_cutoff).total_seconds() // 60)) if local_now > late_cutoff else 0
    status = "wfh" if request.work_mode == "wfh" else ("late" if late_minutes > 0 else "present")

    record = existing or AttendanceRecord(user_id=current_user.id, attendance_date=today)
    record.check_in_time = _utc_now_naive()
    record.status = status
    record.work_mode = request.work_mode or "office"
    record.shift_name = DEFAULT_SHIFT_NAME
    record.location = request.location
    record.notes = request.notes
    record.late_minutes = late_minutes
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.post("/attendance/check-out", response_model=AttendanceResponse)
def check_out_attendance(
    request: AttendanceCheckOutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = _local_today()
    record = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == current_user.id,
            AttendanceRecord.attendance_date == today,
        )
        .first()
    )
    if not record or not record.check_in_time:
        raise HTTPException(status_code=400, detail="Check-in not found for today.")

    record.check_out_time = _utc_now_naive()
    if request.notes:
        record.notes = request.notes
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/attendance/me", response_model=list[AttendanceResponse])
def get_my_attendance(
    days: int = 14,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.user_id == current_user.id)
        .order_by(AttendanceRecord.attendance_date.desc())
        .limit(max(1, min(days, 90)))
        .all()
    )
    return [_serialize_attendance(record) for record in records]


@router.get("/attendance/team", response_model=list[AttendanceResponse])
def get_team_attendance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    today = _local_today()
    records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.attendance_date >= today - timedelta(days=6))
        .order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.created_at.desc())
        .all()
    )
    return [_serialize_attendance(record) for record in records]


@router.post("/leaves", response_model=LeaveResponse)
def create_leave_request(
    request: LeaveCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if request.end_date < request.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be earlier than start date.")

    days_count = float((request.end_date - request.start_date).days + 1)
    leave = LeaveRequest(
        user_id=current_user.id,
        leave_type=request.leave_type.lower(),
        start_date=request.start_date,
        end_date=request.end_date,
        days_count=days_count,
        reason=request.reason,
        status="pending",
    )
    db.add(leave)
    db.commit()
    db.refresh(leave)
    return _serialize_leave(leave)


@router.get("/leaves/me", response_model=list[LeaveResponse])
def get_my_leave_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    leaves = (
        db.query(LeaveRequest)
        .filter(LeaveRequest.user_id == current_user.id)
        .order_by(LeaveRequest.created_at.desc())
        .all()
    )
    return [_serialize_leave(leave) for leave in leaves]


@router.get("/leaves/balance", response_model=LeaveBalanceResponse)
def get_my_leave_balance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    year_start = date(_local_now().year, 1, 1)
    approved_leaves = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.user_id == current_user.id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date >= year_start,
        )
        .all()
    )
    annual_used = sum(leave.days_count for leave in approved_leaves if leave.leave_type == "annual")
    sick_used = sum(leave.days_count for leave in approved_leaves if leave.leave_type == "sick")
    casual_used = sum(leave.days_count for leave in approved_leaves if leave.leave_type == "casual")

    return LeaveBalanceResponse(
        annual_total=ANNUAL_LEAVE_TOTAL,
        annual_used=annual_used,
        annual_remaining=max(0.0, ANNUAL_LEAVE_TOTAL - annual_used),
        sick_total=SICK_LEAVE_TOTAL,
        sick_used=sick_used,
        sick_remaining=max(0.0, SICK_LEAVE_TOTAL - sick_used),
        casual_total=CASUAL_LEAVE_TOTAL,
        casual_used=casual_used,
        casual_remaining=max(0.0, CASUAL_LEAVE_TOTAL - casual_used),
    )


@router.get("/leaves/pending", response_model=list[LeaveResponse])
def get_pending_leave_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    leaves = (
        db.query(LeaveRequest)
        .filter(LeaveRequest.status == "pending")
        .order_by(LeaveRequest.created_at.asc())
        .all()
    )
    return [_serialize_leave(leave) for leave in leaves]


@router.patch("/leaves/{leave_id}/review", response_model=LeaveResponse)
def review_leave_request(
    leave_id: int,
    request: LeaveReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    leave = db.query(LeaveRequest).filter(LeaveRequest.id == leave_id).first()
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found.")

    normalized_status = request.status.lower()
    if normalized_status not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="Status must be approved or rejected.")

    leave.status = normalized_status
    leave.manager_comment = request.manager_comment
    leave.reviewed_by_id = current_user.id
    leave.reviewed_at = _utc_now_naive()

    if normalized_status == "approved":
        _apply_leave_to_attendance(db, leave)

    db.add(leave)
    db.commit()
    db.refresh(leave)
    return _serialize_leave(leave)


@router.post("/payroll", response_model=PayrollResponse)
def create_payroll_record(
    request: PayrollCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    employee = db.query(User).filter(User.id == request.user_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    overtime_pay = (request.overtime_hours or 0) * (request.overtime_rate or 0)
    gross = request.base_pay + (request.bonus or 0) + overtime_pay
    pf_amount = gross * ((request.pf_percent or 0) / 100)
    tax_amount = gross * ((request.tax_percent or 0) / 100)
    net_pay = gross - pf_amount - tax_amount - (request.deductions or 0)

    record = PayrollRecord(
        user_id=employee.id,
        pay_period=request.pay_period,
        base_pay=request.base_pay,
        bonus=request.bonus or 0,
        deductions=request.deductions or 0,
        overtime_hours=request.overtime_hours or 0,
        overtime_rate=request.overtime_rate or 0,
        overtime_pay=overtime_pay,
        tax_amount=tax_amount,
        pf_amount=pf_amount,
        net_pay=net_pay,
        payslip_note=request.payslip_note,
        created_by_id=current_user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _serialize_payroll(record)


@router.get("/payroll/me", response_model=list[PayrollResponse])
def get_my_payroll(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = (
        db.query(PayrollRecord)
        .filter(PayrollRecord.user_id == current_user.id)
        .order_by(PayrollRecord.created_at.desc())
        .all()
    )
    return [_serialize_payroll(record) for record in records]


@router.get("/payroll/all", response_model=list[PayrollResponse])
def get_all_payroll(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    records = db.query(PayrollRecord).order_by(PayrollRecord.created_at.desc()).all()
    return [_serialize_payroll(record) for record in records]


@router.post("/performance/self-review", response_model=PerformanceReviewResponse)
def submit_self_review(
    request: PerformanceSelfReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    review = (
        db.query(PerformanceReview)
        .filter(
            PerformanceReview.user_id == current_user.id,
            PerformanceReview.review_cycle == request.review_cycle,
        )
        .first()
    )
    if not review:
        review = PerformanceReview(user_id=current_user.id, review_cycle=request.review_cycle)

    review.self_review = request.self_review
    review.employee_rating = request.employee_rating
    review.goals = json.dumps(request.goals or [])
    review.status = "manager_review_pending"
    db.add(review)
    db.commit()
    db.refresh(review)
    return _serialize_review(review)


@router.post("/performance/review", response_model=PerformanceReviewResponse)
def finalize_performance_review(
    request: PerformanceManagerReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    employee = db.query(User).filter(User.id == request.user_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    review = (
        db.query(PerformanceReview)
        .filter(
            PerformanceReview.user_id == request.user_id,
            PerformanceReview.review_cycle == request.review_cycle,
        )
        .first()
    )
    if not review:
        review = PerformanceReview(user_id=request.user_id, review_cycle=request.review_cycle)

    review.reviewer_id = current_user.id
    review.manager_feedback = request.manager_feedback
    review.hr_feedback = request.hr_feedback
    review.manager_rating = request.manager_rating
    review.final_rating = request.final_rating
    if request.goals:
        review.goals = json.dumps(request.goals)
    review.promotion_recommendation = request.promotion_recommendation
    review.status = request.status or "finalized"

    db.add(review)
    db.commit()
    db.refresh(review)
    return _serialize_review(review)


@router.get("/performance/me", response_model=list[PerformanceReviewResponse])
def get_my_performance_reviews(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reviews = (
        db.query(PerformanceReview)
        .filter(PerformanceReview.user_id == current_user.id)
        .order_by(PerformanceReview.updated_at.desc())
        .all()
    )
    return [_serialize_review(review) for review in reviews]


@router.get("/performance/all", response_model=list[PerformanceReviewResponse])
def get_all_performance_reviews(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    reviews = db.query(PerformanceReview).order_by(PerformanceReview.updated_at.desc()).all()
    return [_serialize_review(review) for review in reviews]


@router.get("/analytics/summary", response_model=HRDashboardSummaryResponse)
def get_hr_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    today = _local_today()
    week_start = today - timedelta(days=6)
    employee_count = db.query(User).filter(User.role != "admin").count()
    today_records = db.query(AttendanceRecord).filter(AttendanceRecord.attendance_date == today).all()
    pending_leaves = db.query(LeaveRequest).filter(LeaveRequest.status == "pending").count()
    finalized_reviews = db.query(PerformanceReview).filter(PerformanceReview.status == "finalized").count()
    month_prefix = _local_now().strftime("%Y-%m")
    payroll_runs = db.query(PayrollRecord).filter(PayrollRecord.pay_period == month_prefix).count()

    weekly_records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.attendance_date >= week_start)
        .order_by(AttendanceRecord.attendance_date.asc())
        .all()
    )
    weekly_trend = []
    for offset in range(7):
        target_day = week_start + timedelta(days=offset)
        day_records = [record for record in weekly_records if record.attendance_date == target_day]
        weekly_trend.append({
            "date": target_day.isoformat(),
            "present": sum(1 for record in day_records if record.status in {"present", "late", "wfh"}),
            "late": sum(1 for record in day_records if record.status == "late"),
            "leave": sum(1 for record in day_records if record.status == "on_leave"),
        })

    return HRDashboardSummaryResponse(
        total_employees=employee_count,
        present_today=sum(1 for record in today_records if record.status in {"present", "late", "wfh"}),
        late_today=sum(1 for record in today_records if record.status == "late"),
        on_leave_today=sum(1 for record in today_records if record.status == "on_leave"),
        remote_today=sum(1 for record in today_records if record.work_mode == "wfh"),
        pending_leaves=pending_leaves,
        finalized_reviews=finalized_reviews,
        payroll_runs_this_month=payroll_runs,
        weekly_attendance_trend=weekly_trend,
    )