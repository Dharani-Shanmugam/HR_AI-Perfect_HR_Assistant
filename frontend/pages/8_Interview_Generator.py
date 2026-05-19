import os
import tempfile
from datetime import datetime, timedelta

import streamlit as st

st.set_page_config(page_title="HR.ai - Interview Generator", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from backend.services.ingestion import extract_text
from utils.api_client import generate_interview_workbench, schedule_meeting, get_all_meetings, cancel_meeting
from utils.sidebar import render_sidebar
from utils.state import get_token, init_session_state, require_admin

init_session_state()
require_admin()
render_sidebar()

token = get_token()
ATS_ELIGIBILITY_THRESHOLD = 65.0

if "interview_workbench_result" not in st.session_state:
    st.session_state.interview_workbench_result = None
if "interview_workbench_payload" not in st.session_state:
    st.session_state.interview_workbench_payload = None


def extract_uploaded_text(uploaded_file) -> str:
    suffix = os.path.splitext(uploaded_file.name)[1].lower()
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file.write(uploaded_file.getvalue())
            temp_path = temp_file.name
        return extract_text(temp_path)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


def run_workbench(payload: dict, force_generate: bool = False):
    result = generate_interview_workbench(
        token=token,
        candidate_name=payload["candidate_name"],
        resume_text=payload["resume_text"],
        jd_text=payload["jd_text"],
        round_type=payload["round_type"],
        difficulty=payload["difficulty"],
        job_question_count=payload["job_question_count"],
        candidate_question_count=payload["candidate_question_count"],
        ats_threshold=ATS_ELIGIBILITY_THRESHOLD,
        force_generate=force_generate,
    )
    st.session_state.interview_workbench_payload = payload
    st.session_state.interview_workbench_result = result


def render_question_column(title: str, questions: list[dict]):
    st.markdown(f"### {title}")
    if not questions:
        st.info("No questions generated yet.")
        return

    for index, question in enumerate(questions, 1):
        with st.expander(f"Q{index}. {question.get('question', 'N/A')}", expanded=index <= 2):
            st.caption(f"Category: {question.get('category', 'General')} | Difficulty: {question.get('difficulty', 'medium')}")
            st.markdown("**Evaluation Criteria**")
            st.write(question.get("evaluation_criteria", "N/A"))
            st.markdown("**Expected Answer Points**")
            for point in question.get("expected_answer_points", []):
                st.markdown(f"- {point}")


st.markdown("""
<style>
    section[data-testid="stSidebar"] nav { display: none !important; }
    section[data-testid="stSidebar"] ul { display: none !important; }
    [data-testid="stSidebarNav"] { display: none !important; }
    [data-testid="stSidebarNavItems"] { display: none !important; }

    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

    .welcome-banner {
        background: linear-gradient(135deg, rgba(99, 102, 241, 0.15), rgba(236, 72, 153, 0.1));
        border: 1px solid rgba(99, 102, 241, 0.2);
        border-radius: 16px;
        padding: 2.5rem 2rem;
        margin-bottom: 2rem;
    }
    .welcome-name {
        font-size: 2rem;
        font-weight: 700;
        color: #F1F5F9;
        margin-bottom: 0.3rem;
    }
    .welcome-role {
        font-size: 0.95rem;
        color: #94A3B8;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 0.6rem 1.2rem !important;
        font-weight: 600 !important;
    }
    hr {
        border-color: rgba(99, 102, 241, 0.15) !important;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="welcome-banner">
    <div class="welcome-name">🎯 Interview Workbench</div>
    <div class="welcome-role">Upload a resume and job description, calculate ATS eligibility, and generate interview rounds from both the job description and the resume.</div>
</div>
""", unsafe_allow_html=True)

st.markdown("## Interview Eligibility and Question Generator")
st.caption("Upload the resume and JD first. ATS below 65% is marked not eligible by default, with an override button if you still want to continue.")
st.divider()

st.markdown("### Step 1: Upload Resume")
col1, col2, col3 = st.columns([2, 2, 1])
with col1:
    candidate_name = st.text_input("Candidate Name", placeholder="Candidate / Applicant Name")
with col2:
    candidate_email = st.text_input("Candidate Email", placeholder="candidate@example.com")
with col3:
    round_type = st.selectbox(
        "Interview Round",
        ["technical", "hr", "behavioral", "managerial"],
        format_func=lambda value: {
            "technical": "Technical Round",
            "hr": "HR Round",
            "behavioral": "Behavioral Round",
            "managerial": "Managerial Round",
        }.get(value, value),
    )

resume_file = st.file_uploader("Upload Resume", type=["pdf", "docx", "txt"], key="interview_resume_file")

st.divider()

st.markdown("### Step 2: Provide Job Description")
jd_input_method = st.radio("JD Input Method", ["Paste Text", "Upload File"], horizontal=True, key="interview_jd_input")
jd_text_input = ""
jd_file = None
if jd_input_method == "Paste Text":
    jd_text_input = st.text_area("Job Description", height=220, placeholder="Paste the job description here...")
else:
    jd_file = st.file_uploader("Upload Job Description", type=["pdf", "docx", "txt"], key="interview_jd_file")

st.divider()

st.markdown("### Step 3: Configure Question Sets")
col1, col2, col3 = st.columns(3)
with col1:
    difficulty = st.selectbox("Difficulty", ["easy", "medium", "hard"], index=1)
with col2:
    job_question_count = st.slider("JD Questions (left side)", min_value=5, max_value=15, value=10)
with col3:
    candidate_question_count = st.slider("Resume Questions (right side)", min_value=5, max_value=15, value=10)

st.info(f"ATS eligibility threshold: {ATS_ELIGIBILITY_THRESHOLD:.0f}%")

if st.button("Analyze ATS and Prepare Interview Rounds", type="primary", use_container_width=True):
    if not resume_file:
        st.error("Please upload the resume.")
    elif jd_input_method == "Paste Text" and not jd_text_input.strip():
        st.error("Please paste the job description.")
    elif jd_input_method == "Upload File" and not jd_file:
        st.error("Please upload the job description file.")
    else:
        with st.spinner("Reading files, checking ATS, and preparing interview rounds..."):
            try:
                resume_text = extract_uploaded_text(resume_file)
                jd_text = jd_text_input.strip() if jd_input_method == "Paste Text" else extract_uploaded_text(jd_file)
                payload = {
                    "candidate_name": candidate_name.strip() or "Candidate",
                    "candidate_email": candidate_email.strip(),
                    "resume_text": resume_text,
                    "jd_text": jd_text,
                    "round_type": round_type,
                    "difficulty": difficulty,
                    "job_question_count": job_question_count,
                    "candidate_question_count": candidate_question_count,
                }
                run_workbench(payload, force_generate=False)
                st.rerun()
            except Exception as e:
                st.error(f"Interview preparation failed: {str(e)}")

result = st.session_state.get("interview_workbench_result")
payload = st.session_state.get("interview_workbench_payload")

if result:
    st.divider()
    st.markdown("## ATS Eligibility Result")
    metric1, metric2, metric3 = st.columns(3)
    with metric1:
        st.metric("ATS Score", f"{result.get('ats_score', 0):.1f}%")
    with metric2:
        st.metric("Threshold", f"{result.get('ats_threshold', ATS_ELIGIBILITY_THRESHOLD):.0f}%")
    with metric3:
        st.metric("Experience Level", result.get("experience_level", "N/A"))

    if result.get("eligible"):
        st.success(result.get("eligibility_message", "Eligible for interview rounds."))

        # ── Schedule Meeting (only shown when eligible) ───────────────────
        st.divider()
        st.markdown("### 📅 Schedule Interview Meeting")
        st.caption("Pick a date and time — the meeting is created automatically via Jitsi Meet.")

        cand_name_val = payload.get("candidate_name", "") if payload else ""
        cand_email_val = payload.get("candidate_email", "") if payload else ""

        with st.form("quick_schedule_form", clear_on_submit=True):
            if not cand_email_val:
                cand_email_val = st.text_input("Candidate Email", placeholder="candidate@example.com")
            else:
                st.info(f"Scheduling for: **{cand_name_val}** ({cand_email_val})")

            date_col, hour_col, min_col = st.columns([2, 1, 1])
            with date_col:
                default_date = (datetime.now() + timedelta(days=5)).date()
                meet_date = st.date_input("Interview Date", value=default_date, min_value=datetime.today().date())
            with hour_col:
                meet_hour = st.selectbox("Hour", list(range(0, 24)), index=10,
                                         format_func=lambda h: f"{h:02d}:00")
            with min_col:
                meet_minute = st.selectbox("Minute", [0, 15, 30, 45], index=0,
                                           format_func=lambda m: f":{m:02d}")

            sched_submitted = st.form_submit_button("📅 Schedule Meeting", type="primary", use_container_width=True)
            if sched_submitted:
                email_to_use = cand_email_val.strip()
                if not email_to_use:
                    st.error("Please enter the candidate email.")
                else:
                    try:
                        from datetime import time as dt_time
                        scheduled_iso = datetime.combine(meet_date, dt_time(meet_hour, meet_minute)).isoformat()
                        meeting = schedule_meeting(
                            token=token,
                            title=f"Interview – {cand_name_val}",
                            candidate_name=cand_name_val,
                            candidate_email=email_to_use,
                            scheduled_at=scheduled_iso,
                            notes=f"Auto-scheduled from Interview Workbench. Round: {payload.get('round_type', 'technical').title() if payload else ''}. ATS Score: {result.get('ats_score', 0):.1f}%",
                        )
                        # Schedule Redis notification (1 day before)
                        try:
                            from backend.services.notifications import schedule_notification, get_pending_notifications
                            from backend.database import SessionLocal, User
                            db = SessionLocal()
                            candidate_user = db.query(User).filter(User.email == email_to_use).first()
                            db.close()
                            if candidate_user:
                                from datetime import timedelta as _td
                                meeting_dt = datetime.fromisoformat(meeting["scheduled_at"])
                                schedule_notification(
                                    user_id=candidate_user.id,
                                    meeting_id=meeting["id"],
                                    notify_at=meeting_dt - _td(days=1),
                                    title="Interview Scheduled 🎉",
                                    message=f"Your interview is on {meeting_dt.strftime('%d %b %Y at %I:%M %p')}. Join using the link in your dashboard.",
                                    meeting_url=meeting["meeting_url"],
                                    scheduled_at=meeting_dt,
                                )
                        except Exception:
                            pass  # Non-critical

                        meet_dt = datetime.fromisoformat(meeting["scheduled_at"])
                        st.success(f"Meeting scheduled for {meet_dt.strftime('%d %b %Y at %I:%M %p')}!")
                        st.info(f"Candidate will see this meeting link in their dashboard **1 day before** the interview.")
                        st.link_button("Copy Meeting Link", meeting["meeting_url"])
                    except Exception as e:
                        st.error(f"Failed to schedule meeting: {str(e)}")
    else:
        st.warning(result.get("eligibility_message", "Not eligible for interview rounds."))
        st.error("Not eligible by ATS threshold on this page.")
        if payload and st.button("Anyway Attend", type="primary", use_container_width=True):
            with st.spinner("Generating interview rounds anyway..."):
                try:
                    run_workbench(payload, force_generate=True)
                    st.rerun()
                except Exception as e:
                    st.error(f"Unable to generate interview rounds: {str(e)}")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**Strengths**")
        for item in result.get("strengths", []):
            st.markdown(f"- {item}")
    with col2:
        st.markdown("**Weaknesses**")
        for item in result.get("weaknesses", []):
            st.markdown(f"- {item}")
    with col3:
        st.markdown("**Missing Skills**")
        for item in result.get("missing_skills", []):
            st.markdown(f"- {item}")

    if result.get("detailed_analysis"):
        st.markdown("### ATS Analysis")
        st.write(result.get("detailed_analysis"))

    if result.get("job_questions") or result.get("candidate_questions"):
        st.divider()
        left_col, right_col = st.columns(2)
        with left_col:
            render_question_column("Job Description Questions", result.get("job_questions", []))
        with right_col:
            render_question_column("Resume-Based Questions", result.get("candidate_questions", []))

        export_lines = [
            f"Candidate: {result.get('candidate_name', 'Candidate')}",
            f"ATS Score: {result.get('ats_score', 0):.1f}%",
            f"Eligibility: {result.get('eligibility_message', '')}",
            "",
            "Job Description Questions",
            "=" * 40,
        ]
        for index, question in enumerate(result.get("job_questions", []), 1):
            export_lines.append(f"Q{index}. {question.get('question', '')}")
            export_lines.append(f"Evaluation: {question.get('evaluation_criteria', '')}")
            for point in question.get("expected_answer_points", []):
                export_lines.append(f"- {point}")
            export_lines.append("")

        export_lines.extend(["", "Resume-Based Questions", "=" * 40])
        for index, question in enumerate(result.get("candidate_questions", []), 1):
            export_lines.append(f"Q{index}. {question.get('question', '')}")
            export_lines.append(f"Evaluation: {question.get('evaluation_criteria', '')}")
            for point in question.get("expected_answer_points", []):
                export_lines.append(f"- {point}")
            export_lines.append("")

        st.download_button(
            "Download Interview Pack",
            data="\n".join(export_lines),
            file_name="interview_workbench.txt",
            mime="text/plain",
        )

# ── Admin: All Scheduled Meetings ────────────────────────────────────────────
st.divider()
st.markdown("### All Scheduled Meetings")
try:
    all_meetings = get_all_meetings(token)
    if not all_meetings:
        st.info("No meetings scheduled yet.")
    else:
        for m in all_meetings:
            status_color = {"scheduled": "🟢", "completed": "✅", "cancelled": "🔴"}.get(m["status"], "⚪")
            with st.expander(f"{status_color} {m['title']} — {m['candidate_name']} — {datetime.fromisoformat(m['scheduled_at']).strftime('%d %b %Y, %I:%M %p')}"):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**Candidate:** {m['candidate_name']}")
                    st.write(f"**Email:** {m['candidate_email']}")
                    st.write(f"**Status:** {m['status'].capitalize()}")
                    if m.get("notes"):
                        st.write(f"**Notes:** {m['notes']}")
                with col2:
                    st.write(f"**Room:** `{m['room_name']}`")
                    st.link_button("Join Meeting", m["meeting_url"])
                    if m["status"] == "scheduled":
                        if st.button("Cancel Meeting", key=f"cancel_{m['id']}"):
                            try:
                                cancel_meeting(token, m["id"])
                                st.success("Meeting cancelled.")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error: {e}")
except Exception as e:
    st.error(f"Could not load meetings: {str(e)}")
