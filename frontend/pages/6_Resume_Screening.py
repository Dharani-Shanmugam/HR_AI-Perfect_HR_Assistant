import streamlit as st

st.set_page_config(page_title="HR.ai - Resume Screening", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_admin, get_token
from utils.api_client import get_candidates, screen_candidates
from utils.sidebar import render_sidebar

init_session_state()
require_admin()
render_sidebar()

token = get_token()
ATS_ELIGIBILITY_THRESHOLD = 65.0

# ---------- Global CSS ----------
st.markdown("""
<style>
    /* Hide Streamlit's default page navigator */
    section[data-testid="stSidebar"] nav { display: none !important; }
    section[data-testid="stSidebar"] ul { display: none !important; }
    [data-testid="stSidebarNav"] { display: none !important; }
    [data-testid="stSidebarNavItems"] { display: none !important; }

    /* Typography */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

    /* Welcome banner */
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

    /* Override streamlit button styles */
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 0.6rem 1.2rem !important;
        font-weight: 600 !important;
        transition: all 0.3s ease !important;
    }
    .stButton > button[kind="primary"]:hover {
        box-shadow: 0 4px 15px rgba(99, 102, 241, 0.4) !important;
        transform: translateY(-1px) !important;
    }

    /* Divider */
    hr {
        border-color: rgba(99, 102, 241, 0.15) !important;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="welcome-banner">
    <div class="welcome-name">📄 Resume Screening</div>
    <div class="welcome-role">ATS-based candidate screening with 40-point weighted scoring</div>
</div>
""", unsafe_allow_html=True)

st.markdown("## Resume Screening -- ATS Analysis")
st.caption("Screen candidates against a Job Description with detailed ATS scoring")
st.divider()

# Load candidates
try:
    candidates = get_candidates(token)
except Exception as e:
    st.error(f"Failed to load candidates: {str(e)}")
    candidates = []

candidates_with_resume = [c for c in candidates if c.get("has_resume")]

if not candidates_with_resume:
    st.warning("No candidates with resumes found. Candidates need to upload their resumes first.")
    st.stop()

# Step 1: Job Description
st.markdown("### Step 1: Provide Job Description")
jd_input_method = st.radio("JD Input Method", ["Paste Text", "Upload File"], horizontal=True)

jd_text = ""
jd_file_uploaded = None

if jd_input_method == "Paste Text":
    jd_text = st.text_area(
        "Job Description",
        height=250,
        placeholder="Paste the full job description here...\n\nInclude: Title, Requirements, Responsibilities, Qualifications, Skills needed",
    )
else:
    jd_file_uploaded = st.file_uploader("Upload JD File", type=["pdf", "docx", "txt"])
    if jd_file_uploaded:
        try:
            if jd_file_uploaded.type == "text/plain":
                jd_text = jd_file_uploaded.read().decode("utf-8", errors="ignore")
                st.success(f"✓ JD file uploaded: {jd_file_uploaded.name}")
            else:
                st.info(f"📄 {jd_file_uploaded.name} uploaded. Will extract text during screening.")
                # For PDF/DOCX, we'll upload to backend and use document_id
        except Exception as e:
            st.error(f"Error reading file: {str(e)}")

st.divider()

# Step 2: Select Candidates
st.markdown("### Step 2: Select Candidates to Screen")

select_all = st.checkbox("Select All Candidates")

selected_ids = []
for c in candidates_with_resume:
    col1, col2, col3, col4 = st.columns([0.5, 3, 2, 2])
    with col1:
        checked = st.checkbox("Select", key=f"select_{c['id']}", value=select_all, label_visibility="collapsed")
        if checked:
            selected_ids.append(c["id"])
    with col2:
        st.write(f"**{c['full_name']}**")
    with col3:
        st.caption(f"{c.get('experience_years', 0)} yrs | {c.get('position_applied', 'N/A')}")
    with col4:
        status = c.get("screening_status", "not_screened")
        if status != "not_screened":
            st.caption(f"Previous: {status} (ATS: {c.get('ats_score', 'N/A')})")
        else:
            st.caption("Not screened yet")

st.divider()

# Step 3: Run Screening
st.markdown("### Step 3: Run Screening")

# Determine if we can proceed
can_screen = selected_ids and (jd_text or jd_file_uploaded)

if st.button("Screen Selected Candidates", type="primary", use_container_width=True, disabled=not can_screen):
    if not jd_text and not jd_file_uploaded:
        st.error("Please provide a job description.")
    elif not selected_ids:
        st.error("Please select at least one candidate.")
    else:
        with st.spinner(f"Screening {len(selected_ids)} candidate(s)... This may take a moment."):
            try:
                # If PDF/DOCX file uploaded, upload it first and get document_id
                jd_document_id = None
                if jd_file_uploaded and jd_file_uploaded.type != "text/plain" and not jd_text:
                    from utils.api_client import upload_document
                    upload_result = upload_document(token, jd_file_uploaded, "jd")
                    jd_document_id = upload_result.get("id")
                
                # Run screening
                results = screen_candidates(
                    token, 
                    selected_ids, 
                    jd_text=jd_text if jd_text else "",
                    jd_document_id=jd_document_id
                )

                st.success(f"Screening complete for {len(results)} candidate(s).")
                st.divider()

                # Sort by ATS score
                results.sort(key=lambda x: x.get("ats_score", 0), reverse=True)

                # Summary
                shortlisted = [r for r in results if r.get("recommendation") == "shortlisted"]
                not_shortlisted = [r for r in results if r.get("recommendation") == "not_shortlisted"]

                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Shortlisted", len(shortlisted))
                with col2:
                    st.metric("Not Shortlisted", len(not_shortlisted))
                with col3:
                    avg_score = sum(r.get("ats_score", 0) for r in results) / len(results) if results else 0
                    st.metric("Avg ATS Score", f"{avg_score:.1f}")

                st.divider()

                # Detailed results
                for r in results:
                    rec = r.get("recommendation", "review")
                    score = r.get("ats_score", 0)
                    eligible_for_interview = score >= ATS_ELIGIBILITY_THRESHOLD

                    with st.expander(f"{r['candidate_name']} -- ATS Score: {score:.1f}/100 -- {rec.replace('_', ' ').upper()}", expanded=True):
                        col1, col2 = st.columns(2)
                        with col1:
                            st.markdown(f"**Email:** {r['candidate_email']}")
                            st.markdown(f"**Experience Level:** {r.get('experience_level', 'N/A')}")
                            st.progress(min(score / 100, 1.0))
                        with col2:
                            st.markdown(f"**Recommendation:** {rec.replace('_', ' ').title()}")
                            eligibility_text = "Eligible for interview rounds" if eligible_for_interview else "Not eligible for interview rounds"
                            st.markdown(f"**Interview Eligibility:** {eligibility_text}")

                        if eligible_for_interview:
                            st.success(f"ATS score is above {ATS_ELIGIBILITY_THRESHOLD:.0f}%. Candidate is eligible to attend interview rounds.")
                        else:
                            st.warning(f"ATS score is below {ATS_ELIGIBILITY_THRESHOLD:.0f}%. Candidate is not eligible to attend interview rounds.")

                        # ── Auto-scheduled meeting (Redis-backed notification) ──
                        if r.get("meeting_auto_scheduled") and r.get("meeting_url"):
                            from datetime import datetime as _dt
                            meeting_time_str = ""
                            if r.get("meeting_scheduled_at"):
                                try:
                                    meeting_time_str = _dt.fromisoformat(r["meeting_scheduled_at"]).strftime("%d %b %Y at %I:%M %p UTC")
                                except Exception:
                                    meeting_time_str = r["meeting_scheduled_at"]
                            st.info(
                                f"✅ **Interview auto-scheduled** on **{meeting_time_str}**\n\n"
                                f"Candidate will be notified **24 hours before** the meeting via their dashboard.\n\n"
                                f"[Copy Meeting Link]({r['meeting_url']})"
                            )

                        st.divider()

                        col_a, col_b, col_c = st.columns(3)
                        with col_a:
                            st.markdown("**Strengths:**")
                            for s in r.get("strengths", []):
                                st.markdown(f"- {s}")
                        with col_b:
                            st.markdown("**Weaknesses:**")
                            for w in r.get("weaknesses", []):
                                st.markdown(f"- {w}")
                        with col_c:
                            st.markdown("**Missing Skills:**")
                            for m in r.get("missing_skills", []):
                                st.markdown(f"- {m}")

                        if r.get("detailed_analysis"):
                            st.divider()
                            st.markdown("**Detailed Analysis:**")
                            st.markdown(r["detailed_analysis"])

            except Exception as e:
                st.error(f"Screening failed: {str(e)}")

elif not jd_text:
    st.info("Provide a Job Description above to begin screening.")
elif not selected_ids:
    st.info("Select candidates to screen.")
