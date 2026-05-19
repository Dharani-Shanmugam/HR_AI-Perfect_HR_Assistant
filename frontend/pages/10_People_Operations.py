from __future__ import annotations

import os
from datetime import date, datetime
from datetime import timezone as dt_timezone
from zoneinfo import ZoneInfo

import streamlit as st

from utils.api_client import (
    attendance_check_in,
    attendance_check_out,
    create_leave_request,
    create_payroll_record,
    finalize_performance_review,
    get_all_payroll,
    get_all_reviews,
    get_candidates,
    get_hr_summary,
    get_leave_balance,
    get_my_attendance_records,
    get_my_leaves,
    get_my_payroll,
    get_my_profile,
    get_my_reviews,
    get_pending_leaves,
    get_team_attendance,
    review_leave_request,
    submit_self_review,
    update_my_profile,
)
from utils.sidebar import render_sidebar
from utils.state import get_token, init_session_state, is_admin, require_auth


st.set_page_config(page_title="HR.ai - People Operations", page_icon="H", layout="wide", initial_sidebar_state="expanded")

init_session_state()
require_auth()
render_sidebar()

token = get_token()
SHIFT_LABEL = "9:30 AM - 6:30 PM"
LATE_AFTER_LABEL = "9:50 AM"
APP_TZ = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))


def format_dt(value: str | None) -> str:
    if not value:
        return "-"
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt_timezone.utc)
        return parsed.astimezone(APP_TZ).strftime("%d %b %Y, %I:%M %p")
    except Exception:
        return value


def format_day(value: str | None) -> str:
    if not value:
        return "-"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y")
    except Exception:
        return value


def format_late_duration(minutes: int | None) -> str:
    total_minutes = max(0, int(minutes or 0))
    if total_minutes == 0:
        return "0 min"

    hours, remaining_minutes = divmod(total_minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hr")
    if remaining_minutes:
        parts.append(f"{remaining_minutes} min")
    return " ".join(parts)


st.markdown("# 🏢 People Operations")
st.caption("Employee self-service for attendance, leave, payroll, profile updates, and performance reviews, plus HR operations analytics and approvals.")

if is_admin():
    tabs = st.tabs(["Overview", "Attendance", "Leave Approvals", "Payroll", "Performance"])

    with tabs[0]:
        try:
            summary = get_hr_summary(token)
            metric_cols = st.columns(4)
            metric_cols[0].metric("Employees", summary["total_employees"])
            metric_cols[1].metric("Present Today", summary["present_today"])
            metric_cols[2].metric("Late Today", summary["late_today"])
            metric_cols[3].metric("Pending Leaves", summary["pending_leaves"])

            metric_cols = st.columns(4)
            metric_cols[0].metric("On Leave", summary["on_leave_today"])
            metric_cols[1].metric("Remote", summary["remote_today"])
            metric_cols[2].metric("Payroll Runs This Month", summary["payroll_runs_this_month"])
            metric_cols[3].metric("Finalized Reviews", summary["finalized_reviews"])

            st.markdown("### Weekly Attendance Trend")
            for item in summary.get("weekly_attendance_trend", []):
                st.write(
                    f"{item['date']}: Present {item['present']} | Late {item['late']} | Leave {item['leave']}"
                )
        except Exception as e:
            st.error(f"Could not load HR summary: {e}")

    with tabs[1]:
        st.markdown("### Team Attendance")
        try:
            records = get_team_attendance(token)
            if not records:
                st.info("No attendance records available yet.")
            else:
                for record in records:
                    with st.container(border=True):
                        st.markdown(
                            f"**Employee ID:** {record['user_id']} | **Date:** {record['attendance_date']} | **Status:** {record['status'].upper()} | **Mode:** {record['work_mode']}"
                        )
                        st.caption(
                            f"Check-in: {format_dt(record.get('check_in_time'))} | Check-out: {format_dt(record.get('check_out_time'))} | Late by: {format_late_duration(record.get('late_minutes', 0))}"
                        )
        except Exception as e:
            st.error(f"Could not load team attendance: {e}")

    with tabs[2]:
        st.markdown("### Leave Approvals")
        try:
            pending = get_pending_leaves(token)
            if not pending:
                st.success("No pending leave approvals.")
            else:
                for leave in pending:
                    with st.container(border=True):
                        st.markdown(
                            f"**{leave['employee_name']}** requested **{leave['leave_type'].title()}** leave from **{leave['start_date']}** to **{leave['end_date']}** ({leave['days_count']} days)"
                        )
                        if leave.get("reason"):
                            st.caption(f"Reason: {leave['reason']}")
                        comment = st.text_input("Manager comment", key=f"leave_comment_{leave['id']}")
                        col1, col2 = st.columns(2)
                        with col1:
                            if st.button("Approve", key=f"approve_leave_{leave['id']}", use_container_width=True):
                                try:
                                    review_leave_request(token, leave["id"], {"status": "approved", "manager_comment": comment})
                                    st.success("Leave approved.")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Approval failed: {e}")
                        with col2:
                            if st.button("Reject", key=f"reject_leave_{leave['id']}", use_container_width=True):
                                try:
                                    review_leave_request(token, leave["id"], {"status": "rejected", "manager_comment": comment})
                                    st.warning("Leave rejected.")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Rejection failed: {e}")
        except Exception as e:
            st.error(f"Could not load pending leaves: {e}")

    with tabs[3]:
        st.markdown("### Payroll Processing")
        try:
            candidates = get_candidates(token)
        except Exception as e:
            st.error(f"Could not load employees: {e}")
            candidates = []

        options = {f"{c['full_name']} ({c['email']})": c["id"] for c in candidates}
        with st.form("create_payroll_form"):
            employee_label = st.selectbox("Employee", list(options.keys()) if options else ["No employees available"])
            col1, col2, col3 = st.columns(3)
            with col1:
                pay_period = st.text_input("Pay Period", value=datetime.utcnow().strftime("%Y-%m"))
                base_pay = st.number_input("Base Pay", min_value=0.0, value=50000.0, step=1000.0)
                bonus = st.number_input("Bonus", min_value=0.0, value=0.0, step=500.0)
            with col2:
                deductions = st.number_input("Deductions", min_value=0.0, value=0.0, step=500.0)
                overtime_hours = st.number_input("Overtime Hours", min_value=0.0, value=0.0, step=1.0)
                overtime_rate = st.number_input("Overtime Rate", min_value=0.0, value=0.0, step=100.0)
            with col3:
                tax_percent = st.number_input("Tax %", min_value=0.0, value=10.0, step=1.0)
                pf_percent = st.number_input("PF %", min_value=0.0, value=12.0, step=1.0)
                payslip_note = st.text_area("Payslip Note", height=80)
            submitted = st.form_submit_button("Generate Payroll Record", type="primary", use_container_width=True)
            if submitted and options:
                try:
                    create_payroll_record(
                        token,
                        {
                            "user_id": options[employee_label],
                            "pay_period": pay_period,
                            "base_pay": base_pay,
                            "bonus": bonus,
                            "deductions": deductions,
                            "overtime_hours": overtime_hours,
                            "overtime_rate": overtime_rate,
                            "tax_percent": tax_percent,
                            "pf_percent": pf_percent,
                            "payslip_note": payslip_note,
                        },
                    )
                    st.success("Payroll record created.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Payroll generation failed: {e}")

        try:
            payroll_records = get_all_payroll(token)
            if payroll_records:
                st.markdown("### Recent Payroll Records")
                for record in payroll_records[:10]:
                    with st.container(border=True):
                        st.markdown(
                            f"**{record['employee_name']}** | Period: **{record['pay_period']}** | Net Pay: **{record['net_pay']:.2f}**"
                        )
                        st.caption(
                            f"Base: {record['base_pay']:.2f} | Bonus: {record['bonus']:.2f} | Tax: {record['tax_amount']:.2f} | PF: {record['pf_amount']:.2f}"
                        )
        except Exception as e:
            st.error(f"Could not load payroll records: {e}")

    with tabs[4]:
        st.markdown("### Performance Review System")
        try:
            candidates = get_candidates(token)
        except Exception as e:
            st.error(f"Could not load employees: {e}")
            candidates = []
        options = {f"{c['full_name']} ({c['email']})": c["id"] for c in candidates}

        with st.form("manager_review_form"):
            employee_label = st.selectbox("Employee for review", list(options.keys()) if options else ["No employees available"], key="review_employee")
            review_cycle = st.text_input("Review Cycle", value=f"{datetime.utcnow().year}-Q2")
            manager_feedback = st.text_area("Manager Feedback")
            hr_feedback = st.text_area("HR Feedback")
            col1, col2, col3 = st.columns(3)
            with col1:
                manager_rating = st.number_input("Manager Rating", min_value=0.0, max_value=5.0, value=3.5, step=0.5)
            with col2:
                final_rating = st.number_input("Final Rating", min_value=0.0, max_value=5.0, value=3.5, step=0.5)
            with col3:
                promotion = st.selectbox("Promotion Recommendation", ["None", "Recommended", "Consider Next Cycle"])
            goals_text = st.text_area("Goals / KPIs", placeholder="Goal 1\nGoal 2\nGoal 3")
            submitted = st.form_submit_button("Finalize Review", type="primary", use_container_width=True)
            if submitted and options:
                try:
                    finalize_performance_review(
                        token,
                        {
                            "user_id": options[employee_label],
                            "review_cycle": review_cycle,
                            "manager_feedback": manager_feedback,
                            "hr_feedback": hr_feedback,
                            "manager_rating": manager_rating,
                            "final_rating": final_rating,
                            "goals": [goal.strip() for goal in goals_text.splitlines() if goal.strip()],
                            "promotion_recommendation": None if promotion == "None" else promotion,
                            "status": "finalized",
                        },
                    )
                    st.success("Performance review finalized.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Review finalization failed: {e}")

        try:
            reviews = get_all_reviews(token)
            if reviews:
                st.markdown("### Review History")
                for review in reviews[:10]:
                    with st.container(border=True):
                        st.markdown(
                            f"**{review['employee_name']}** | Cycle: **{review['review_cycle']}** | Status: **{review['status']}** | Final Rating: **{review.get('final_rating') or '-'}**"
                        )
                        if review.get("promotion_recommendation"):
                            st.caption(f"Promotion: {review['promotion_recommendation']}")
        except Exception as e:
            st.error(f"Could not load performance reviews: {e}")

else:
    tabs = st.tabs(["Profile", "Attendance", "Leave", "Payroll", "Performance"])

    with tabs[0]:
        st.markdown("### Update Profile")
        try:
            profile = get_my_profile(token)
            with st.form("employee_profile_form"):
                full_name = st.text_input("Full Name", value=profile.get("full_name", ""))
                phone = st.text_input("Phone", value=profile.get("phone") or "")
                department = st.text_input("Department", value=profile.get("department") or "")
                position_applied = st.text_input("Position / Role", value=profile.get("position_applied") or "")
                experience_years = st.number_input("Experience (years)", min_value=0.0, value=float(profile.get("experience_years") or 0.0), step=0.5)
                skills = st.text_area("Skills", value=", ".join(profile.get("skills", [])), height=100)
                if st.form_submit_button("Save Profile", type="primary", use_container_width=True):
                    updated = update_my_profile(
                        token,
                        {
                            "full_name": full_name,
                            "phone": phone,
                            "department": department,
                            "position_applied": position_applied,
                            "experience_years": experience_years,
                            "skills": [skill.strip() for skill in skills.split(",") if skill.strip()],
                        },
                    )
                    st.session_state["user"] = updated
                    st.success("Profile updated.")
                    st.rerun()
        except Exception as e:
            st.error(f"Could not load profile: {e}")

    with tabs[1]:
        st.markdown("### Daily Attendance")
        attendance_records: list[dict] = []
        attendance_load_error = None
        try:
            attendance_records = get_my_attendance_records(token, days=14)
        except Exception as e:
            attendance_load_error = e

        today_record = next(
            (record for record in attendance_records if record.get("attendance_date") == date.today().isoformat()),
            None,
        )
        already_checked_in = bool(today_record and today_record.get("check_in_time"))
        already_checked_out = bool(today_record and today_record.get("check_out_time"))

        col1, col2 = st.columns(2)
        with col1:
            work_mode = st.selectbox("Work Mode", ["office", "wfh", "hybrid"])
            st.text_input("Shift", value=SHIFT_LABEL, disabled=True)
            location = st.text_input("Location / GPS Note", placeholder="HQ / Remote / Client Site")
            note = st.text_area("Attendance Note", height=80)
        with col2:
            st.info(f"Office timing is {SHIFT_LABEL}. If you check in after {LATE_AFTER_LABEL}, the system will mark you as late.")
            if already_checked_in:
                status_label = (today_record or {}).get("status", "present").upper()
                st.warning(
                    f"Today's attendance is already marked. Status: {status_label}. "
                    f"Check-in time: {format_dt((today_record or {}).get('check_in_time'))}."
                )

            if st.button("Check In", type="primary", use_container_width=True, disabled=already_checked_in):
                try:
                    record = attendance_check_in(token, {"work_mode": work_mode, "shift_name": SHIFT_LABEL, "location": location, "notes": note})
                    if record.get("status") == "late":
                        st.warning(f"You are late today. Your check-in was recorded {format_late_duration(record.get('late_minutes', 0))} after {LATE_AFTER_LABEL}.")
                    else:
                        st.success("Attendance marked successfully.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Check-in failed: {e}")
            if st.button("Check Out", use_container_width=True, disabled=not already_checked_in or already_checked_out):
                try:
                    attendance_check_out(token, {"notes": note})
                    st.success("Check-out recorded.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Check-out failed: {e}")

        st.markdown("### Recent Attendance")
        if attendance_load_error:
            st.error(f"Could not load attendance history: {attendance_load_error}")
        elif not attendance_records:
            st.info("No attendance records yet.")
        else:
            for record in attendance_records:
                with st.container(border=True):
                    st.markdown(
                        f"**{record['attendance_date']}** | Status: **{record['status'].upper()}** | Mode: **{record['work_mode']}**"
                    )
                    st.caption(
                        f"Check-in: {format_dt(record.get('check_in_time'))} | Check-out: {format_dt(record.get('check_out_time'))} | Late by: {format_late_duration(record.get('late_minutes', 0))}"
                    )

    with tabs[2]:
        st.markdown("### Leave Management")
        try:
            balance = get_leave_balance(token)
            cols = st.columns(3)
            cols[0].metric("Annual Remaining", f"{balance['annual_remaining']}")
            cols[1].metric("Sick Remaining", f"{balance['sick_remaining']}")
            cols[2].metric("Casual Remaining", f"{balance['casual_remaining']}")
        except Exception as e:
            st.error(f"Could not load leave balance: {e}")

        with st.form("leave_request_form"):
            leave_type = st.selectbox("Leave Type", ["annual", "sick", "casual", "unpaid"])
            col1, col2 = st.columns(2)
            with col1:
                start_date = st.date_input("Start Date", value=date.today())
            with col2:
                end_date = st.date_input("End Date", value=date.today())
            reason = st.text_area("Reason", height=100)
            if st.form_submit_button("Submit Leave Request", type="primary", use_container_width=True):
                try:
                    create_leave_request(
                        token,
                        {
                            "leave_type": leave_type,
                            "start_date": start_date.isoformat(),
                            "end_date": end_date.isoformat(),
                            "reason": reason,
                        },
                    )
                    st.success("Leave request submitted.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Leave request failed: {e}")

        try:
            leaves = get_my_leaves(token)
            st.markdown("### My Leave Requests")
            if not leaves:
                st.info("No leave requests yet.")
            else:
                for leave in leaves:
                    with st.container(border=True):
                        st.markdown(
                            f"**{leave['leave_type'].title()}** | {leave['start_date']} to {leave['end_date']} | **{leave['status'].upper()}**"
                        )
                        if leave.get("manager_comment"):
                            st.caption(f"Manager comment: {leave['manager_comment']}")
        except Exception as e:
            st.error(f"Could not load leave requests: {e}")

    with tabs[3]:
        st.markdown("### Payroll & Salary History")
        try:
            records = get_my_payroll(token)
            if not records:
                st.info("No payroll records published yet.")
            else:
                for record in records:
                    with st.container(border=True):
                        st.markdown(
                            f"**Period:** {record['pay_period']} | **Net Pay:** {record['net_pay']:.2f}"
                        )
                        st.caption(
                            f"Base: {record['base_pay']:.2f} | Bonus: {record['bonus']:.2f} | Tax: {record['tax_amount']:.2f} | PF: {record['pf_amount']:.2f}"
                        )
                        if record.get("payslip_note"):
                            st.write(record["payslip_note"])
        except Exception as e:
            st.error(f"Could not load payroll history: {e}")

    with tabs[4]:
        st.markdown("### Performance Reviews")
        with st.form("self_review_form"):
            review_cycle = st.text_input("Review Cycle", value=f"{datetime.utcnow().year}-Q2")
            self_review = st.text_area("Self Review", placeholder="Summarize achievements, blockers, and goals.", height=140)
            employee_rating = st.number_input("Self Rating", min_value=0.0, max_value=5.0, value=3.0, step=0.5)
            goals_text = st.text_area("Goals / KPIs", placeholder="Goal 1\nGoal 2\nGoal 3", height=100)
            if st.form_submit_button("Submit Self Review", type="primary", use_container_width=True):
                try:
                    submit_self_review(
                        token,
                        {
                            "review_cycle": review_cycle,
                            "self_review": self_review,
                            "employee_rating": employee_rating,
                            "goals": [goal.strip() for goal in goals_text.splitlines() if goal.strip()],
                        },
                    )
                    st.success("Self review submitted.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Self review failed: {e}")

        try:
            reviews = get_my_reviews(token)
            st.markdown("### Review History")
            if not reviews:
                st.info("No performance reviews available yet.")
            else:
                for review in reviews:
                    with st.container(border=True):
                        st.markdown(
                            f"**Cycle:** {review['review_cycle']} | **Status:** {review['status']} | **Final Rating:** {review.get('final_rating') or '-'}"
                        )
                        if review.get("manager_feedback"):
                            st.write(f"Manager: {review['manager_feedback']}")
                        if review.get("hr_feedback"):
                            st.write(f"HR: {review['hr_feedback']}")
                        if review.get("promotion_recommendation"):
                            st.caption(f"Promotion: {review['promotion_recommendation']}")
        except Exception as e:
            st.error(f"Could not load performance reviews: {e}")