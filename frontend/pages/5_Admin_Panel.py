import streamlit as st

st.set_page_config(page_title="HR.ai - Admin Panel", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_admin, get_token
from utils.api_client import get_candidates, get_candidate_detail, delete_candidate, get_email_status, send_test_email
from utils.sidebar import render_sidebar

init_session_state()
require_admin()
render_sidebar()

token = get_token()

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
    <div class="welcome-name">👥 Admin Panel</div>
    <div class="welcome-role">Manage all candidates and review profiles</div>
</div>
""", unsafe_allow_html=True)

st.markdown("## Admin Panel -- Candidate Management")
st.caption("View and manage all registered candidates")
st.divider()

with st.expander("📬 Email Notifications Setup", expanded=False):
    try:
        email_status = get_email_status(token)
        st.caption(f"Provider: {email_status.get('provider', 'smtp')}")
        if email_status.get("configured"):
            if email_status.get("provider") == "mailtrap":
                st.success(f"Mailtrap configured: sender {email_status.get('mailtrap_sender_email')}")
            else:
                st.success(f"SMTP configured: {email_status.get('smtp_user')} via {email_status.get('smtp_host')}:{email_status.get('smtp_port')}")
            if st.button("Send Test Email To My Admin Address", type="primary"):
                result = send_test_email(token)
                st.success(f"Test email triggered for {result.get('recipient')}")
        else:
            st.warning("Email delivery is not configured yet. Add either SMTP credentials or Mailtrap settings in .env, then restart the backend.")
            st.code("EMAIL_PROVIDER=mailtrap\nMAILTRAP_API_TOKEN=your-mailtrap-api-token\nMAILTRAP_SENDER_EMAIL=hello@demomailtrap.co\nMAILTRAP_SENDER_NAME=HR.ai\n\n# or use SMTP\nEMAIL_PROVIDER=smtp\nSMTP_HOST=smtp.gmail.com\nSMTP_PORT=587\nSMTP_USER=your-gmail@gmail.com\nSMTP_PASS=your-16-char-app-password\nSMTP_FROM_NAME=HR.ai")
    except Exception as e:
        st.error(f"Failed to load email status: {e}")

st.divider()

# Load candidates
try:
    candidates = get_candidates(token)
except Exception as e:
    st.error(f"Failed to load candidates: {str(e)}")
    candidates = []

if not candidates:
    st.info("No candidates registered yet.")
    st.stop()

# Summary metrics
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("Total Candidates", len(candidates))
with col2:
    shortlisted = len([c for c in candidates if c.get("screening_status") == "shortlisted"])
    st.metric("Shortlisted", shortlisted)
with col3:
    with_resume = len([c for c in candidates if c.get("has_resume")])
    st.metric("With Resume", with_resume)
with col4:
    not_screened = len([c for c in candidates if c.get("screening_status") == "not_screened"])
    st.metric("Not Screened", not_screened)

st.divider()

# Filter
col1, col2, col3 = st.columns(3)
with col1:
    filter_status = st.selectbox("Filter by Status", ["All", "not_screened", "shortlisted", "not_shortlisted", "review"])
with col2:
    filter_level = st.selectbox("Filter by Level", ["All", "fresher", "intermediate", "experienced", "senior"])
with col3:
    search_query = st.text_input("Search by name/email", placeholder="Search...")

# Apply filters
filtered = candidates
if filter_status != "All":
    filtered = [c for c in filtered if c.get("screening_status") == filter_status]
if filter_level != "All":
    filtered = [c for c in filtered if c.get("experience_level") == filter_level]
if search_query:
    sq = search_query.lower()
    filtered = [c for c in filtered if sq in c.get("full_name", "").lower() or sq in c.get("email", "").lower()]

st.divider()

# Candidate table
st.markdown(f"### Showing {len(filtered)} candidates")

for candidate in filtered:
    with st.container():
        col1, col2, col3, col4, col5 = st.columns([2.5, 2, 1.5, 1.5, 1.5])
        with col1:
            st.markdown(f"**{candidate['full_name']}**")
            st.caption(candidate["email"])
        with col2:
            st.caption(f"Dept: {candidate.get('department', 'N/A')}")
            st.caption(f"Role: {candidate.get('position_applied', 'N/A')}")
        with col3:
            exp = candidate.get("experience_years", 0)
            level = candidate.get("experience_level", "--")
            st.caption(f"{exp} yrs exp")
            if level and level != "None":
                st.caption(level.capitalize())
        with col4:
            status = candidate.get("screening_status", "not_screened")
            st.markdown(f"**{status.replace('_', ' ').title()}**")
            score = candidate.get("ats_score")
            if score is not None:
                st.caption(f"ATS: {score:.1f}/100")
        with col5:
            if st.button("View", key=f"view_{candidate['id']}"):
                st.session_state[f"view_candidate_{candidate['id']}"] = True
                st.rerun()

        # Expandable detail
        if st.session_state.get(f"view_candidate_{candidate['id']}", False):
            with st.expander(f"Details -- {candidate['full_name']}", expanded=True):
                try:
                    detail = get_candidate_detail(token, candidate["id"])
                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.markdown("**Skills:**")
                        skills = detail.get("skills", [])
                        if skills:
                            st.write(", ".join(f"`{s}`" for s in skills))
                        else:
                            st.caption("No skills listed")
                    with col_b:
                        st.markdown("**Documents:**")
                        for doc in detail.get("documents", []):
                            st.caption(f"{doc['filename']} ({doc['document_type']}) -- {doc['status']}")

                    if detail.get("screening_results"):
                        st.markdown("**Latest Screening:**")
                        latest = detail["screening_results"][0]
                        st.write(f"Score: **{latest['ats_score']}/100** | Level: **{latest['experience_level']}** | Recommendation: **{latest['recommendation']}**")
                        if latest.get("detailed_analysis"):
                            st.markdown(latest["detailed_analysis"])
                except Exception as e:
                    st.error(f"Failed to load details: {str(e)}")

                # Action buttons
                col_btn1, col_btn2, col_btn3 = st.columns([1, 1, 4])
                with col_btn1:
                    if st.button("Close", key=f"close_{candidate['id']}", use_container_width=True):
                        st.session_state[f"view_candidate_{candidate['id']}"] = False
                        st.rerun()
                
                with col_btn2:
                    # Delete button with confirmation
                    if f"confirm_delete_{candidate['id']}" not in st.session_state:
                        st.session_state[f"confirm_delete_{candidate['id']}"] = False
                    
                    if st.session_state[f"confirm_delete_{candidate['id']}"]:
                        if st.button("✓ Confirm Delete", key=f"confirm_del_{candidate['id']}", type="primary", use_container_width=True):
                            try:
                                result = delete_candidate(token, candidate["id"])
                                st.success(result.get("message", "Candidate deleted successfully"))
                                st.session_state[f"view_candidate_{candidate['id']}"] = False
                                st.session_state[f"confirm_delete_{candidate['id']}"] = False
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to delete candidate: {str(e)}")
                                st.session_state[f"confirm_delete_{candidate['id']}"] = False
                    else:
                        if st.button("🗑️ Delete User", key=f"delete_{candidate['id']}", use_container_width=True):
                            st.session_state[f"confirm_delete_{candidate['id']}"] = True
                            st.rerun()

        st.divider()
