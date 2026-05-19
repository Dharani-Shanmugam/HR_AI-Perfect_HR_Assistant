import streamlit as st

st.set_page_config(page_title="HR.ai - Candidate Analysis", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_admin, get_token
from utils.api_client import get_candidates, analyze_candidate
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
    <div class="welcome-name">📊 Candidate Analysis</div>
    <div class="welcome-role">Deep-dive analysis of candidate profiles and qualifications</div>
</div>
""", unsafe_allow_html=True)

st.markdown("## Candidate Analysis")
st.caption("Deep analysis of candidate profiles -- experience classification, skill assessment, and career insights")
st.divider()

# Load candidates
try:
    candidates = get_candidates(token)
except Exception as e:
    st.error(f"Failed to load candidates: {str(e)}")
    candidates = []

candidates_with_resume = [c for c in candidates if c.get("has_resume")]

if not candidates_with_resume:
    st.warning("No candidates with resumes found.")
    st.stop()

# Select candidate
candidate_options = {f"{c['full_name']} ({c['email']})": c for c in candidates_with_resume}
selected_name = st.selectbox("Select Candidate", list(candidate_options.keys()))
selected = candidate_options[selected_name]

# Show current info
st.divider()
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown(f"**Name:** {selected['full_name']}")
    st.markdown(f"**Email:** {selected['email']}")
with col2:
    st.markdown(f"**Experience:** {selected.get('experience_years', 0)} years")
    st.markdown(f"**Department:** {selected.get('department', 'N/A')}")
with col3:
    st.markdown(f"**Position:** {selected.get('position_applied', 'N/A')}")
    if selected.get("skills"):
        st.write("**Skills:** " + ", ".join(f"`{s}`" for s in selected["skills"]))

st.divider()

# Run analysis
if st.button("Run Deep Analysis", type="primary", use_container_width=True):
    with st.spinner("Analyzing candidate profile..."):
        try:
            analysis = analyze_candidate(token, selected["id"])

            st.success("Analysis complete.")
            st.divider()

            # Experience Level
            level = analysis.get("experience_level", "unknown")

            st.markdown(f"### Experience Level: **{level.upper()}**")

            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**Declared Experience:** {analysis.get('experience_years', 0)} years")
            with col2:
                st.markdown(f"**Classified As:** {level}")

            st.divider()

            # Resume Summary
            st.markdown("### Resume Summary")
            st.markdown(analysis.get("resume_summary", "No summary available"))

            st.divider()

            # Skills and Strengths
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("### Strengths")
                for s in analysis.get("strengths", []):
                    st.markdown(f"- {s}")
            with col_b:
                st.markdown("### Areas of Improvement")
                for a in analysis.get("areas_of_improvement", []):
                    st.markdown(f"- {a}")

            st.divider()

            # Skills breakdown
            st.markdown("### Skills")
            skills = analysis.get("skills", [])
            if skills:
                cols = st.columns(4)
                for i, skill in enumerate(skills):
                    with cols[i % 4]:
                        st.markdown(f"`{skill}`")

        except Exception as e:
            st.error(f"Analysis failed: {str(e)}")
