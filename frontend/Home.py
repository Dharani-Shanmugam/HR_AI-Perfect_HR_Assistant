import streamlit as st

st.set_page_config(
    page_title="HR.ai - The Perfect HR Assistant",
    page_icon="H",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from utils.state import init_session_state, is_authenticated, is_admin, logout
from utils.sidebar import render_sidebar

def resolve_dashboard_route(user_prompt: str, admin_user: bool) -> tuple[str | None, str]:
    prompt = user_prompt.strip().lower()
    if not prompt:
        return None, "Type what you want to do, for example: upload resume, open chat, or screen candidates."

    route_map = [
        (("upload", "document"), "pages/3_Documents.py", "Opening Documents so you can upload and manage files."),
        (("upload", "resume"), "pages/3_Documents.py", "Opening Documents so you can upload a resume."),
        (("document",), "pages/3_Documents.py", "Opening Documents so you can manage files."),
        (("chat",), "pages/4_Chat.py", "Opening AI Chat."),
        (("ask",), "pages/4_Chat.py", "Opening AI Chat."),
        (("screen",), "pages/6_Resume_Screening.py", "Opening Resume Screening."),
        (("ats",), "pages/6_Resume_Screening.py", "Opening Resume Screening."),
        (("analysis",), "pages/7_Candidate_Analysis.py", "Opening Candidate Analysis."),
        (("analyze",), "pages/7_Candidate_Analysis.py", "Opening Candidate Analysis."),
        (("interview",), "pages/8_Interview_Generator.py", "Opening Interview Generator."),
        (("question",), "pages/8_Interview_Generator.py", "Opening Interview Generator."),
        (("dashboard",), "pages/2_Dashboard.py", "Opening your dashboard."),
        (("candidate",), "pages/5_Admin_Panel.py", "Opening Admin Panel to manage candidates."),
        (("admin",), "pages/5_Admin_Panel.py", "Opening Admin Panel."),
    ]

    for keywords, route, message in route_map:
        if any(keyword in prompt for keyword in keywords):
            if not admin_user and route in {"pages/5_Admin_Panel.py", "pages/6_Resume_Screening.py", "pages/7_Candidate_Analysis.py"}:
                return None, "That action is only available to administrators."
            if admin_user and route == "pages/2_Dashboard.py":
                return "Home.py", "You are already on the admin dashboard."
            return route, message

    if admin_user:
        return None, "I can route you to Documents, AI Chat, Resume Screening, Candidate Analysis, Interview Generator, or Admin Panel."
    return None, "I can route you to Documents, AI Chat, or Interview Generator."

init_session_state()
render_sidebar()

# ---------- Global CSS ----------
_sidebar_display = "flex" if is_authenticated() else "none"

st.markdown(f"""
<style>
    /* Hide sidebar completely when not authenticated */
    section[data-testid="stSidebar"] {{ display: {_sidebar_display}; }}
    [data-testid="collapsedControl"] {{ display: {_sidebar_display}; }}

    /* Completely hide Streamlit's default page list */
    section[data-testid="stSidebar"] nav {{ display: none !important; }}
    section[data-testid="stSidebar"] ul {{ display: none !important; }}
    [data-testid="stSidebarNav"] {{ display: none !important; }}
    [data-testid="stSidebarNavItems"] {{ display: none !important; }}

    /* Typography */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
    html, body, [class*="css"] {{ font-family: 'Inter', sans-serif; }}

    /* Login hero */
    .hero-section {{
        text-align: center;
        padding: 2rem 0 1rem;
    }}
    .hero-brand {{
        font-size: 3.2rem;
        font-weight: 800;
        background: linear-gradient(135deg, #6366F1, #EC4899);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        letter-spacing: -1px;
        margin-bottom: 0.3rem;
    }}
    .hero-tagline {{
        font-size: 1.15rem;
        color: #94A3B8;
        font-weight: 400;
        margin-bottom: 2rem;
    }}

    /* Feature cards on welcome page */
    .feature-tile {{
        background: rgba(30, 41, 59, 0.5);
        border: 1px solid rgba(99, 102, 241, 0.15);
        border-radius: 14px;
        padding: 1.8rem 1.5rem;
        text-align: center;
        transition: all 0.3s ease;
        height: 100%;
        cursor: pointer;
    }}
    .feature-tile:hover {{
        transform: translateY(-4px);
        border-color: rgba(99, 102, 241, 0.4);
        box-shadow: 0 8px 30px rgba(99, 102, 241, 0.15);
    }}
    .feature-tile-clickable {{
        text-decoration: none;
        color: inherit;
        display: block;
    }}
    .feature-icon {{
        font-size: 2.2rem;
        font-weight: 700;
        background: linear-gradient(135deg, #6366F1, #EC4899);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.6rem;
    }}
    .feature-title {{
        font-size: 1.05rem;
        font-weight: 600;
        color: #F1F5F9;
        margin-bottom: 0.4rem;
    }}
    .feature-desc {{
        font-size: 0.85rem;
        color: #94A3B8;
        line-height: 1.4;
    }}

    /* Welcome banner */
    .welcome-banner {{
        background: linear-gradient(135deg, rgba(99, 102, 241, 0.15), rgba(236, 72, 153, 0.1));
        border: 1px solid rgba(99, 102, 241, 0.2);
        border-radius: 16px;
        padding: 2.5rem 2rem;
        margin-bottom: 2rem;
    }}
    .welcome-name {{
        font-size: 2rem;
        font-weight: 700;
        color: #F1F5F9;
        margin-bottom: 0.3rem;
    }}
    .welcome-role {{
        font-size: 0.95rem;
        color: #94A3B8;
    }}

    /* Override streamlit button styles */
    .stButton > button[kind="primary"] {{
        background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 0.6rem 1.2rem !important;
        font-weight: 600 !important;
        transition: all 0.3s ease !important;
    }}
    .stButton > button[kind="primary"]:hover {{
        box-shadow: 0 4px 15px rgba(99, 102, 241, 0.4) !important;
        transform: translateY(-1px) !important;
    }}
    .stButton > button {{
        border-radius: 10px !important;
        font-weight: 500 !important;
    }}

    /* Sidebar styling */
    section[data-testid="stSidebar"] {{
        background: #0F172A;
        border-right: 1px solid rgba(99, 102, 241, 0.15);
    }}

    /* Hide Streamlit's auto-generated page list */
    section[data-testid="stSidebar"] nav {{
        display: none !important;
    }}
    section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {{
        display: none !important;
    }}

    /* Form inputs */
    .stTextInput > div > div > input {{
        border-radius: 10px;
    }}

    /* Divider */
    hr {{
        border-color: rgba(99, 102, 241, 0.15) !important;
    }}

    .assistant-card {{
        background: linear-gradient(145deg, rgba(15, 23, 42, 0.88), rgba(30, 41, 59, 0.82));
        border: 1px solid rgba(99, 102, 241, 0.18);
        border-radius: 16px;
        padding: 1.35rem 1.2rem;
        margin-bottom: 1.5rem;
    }}
    .assistant-title {{
        font-size: 1.05rem;
        font-weight: 700;
        color: #F8FAFC;
        margin-bottom: 0.25rem;
    }}
    .assistant-copy {{
        color: #94A3B8;
        font-size: 0.92rem;
        line-height: 1.45;
    }}
</style>
""", unsafe_allow_html=True)

# ---------- Main content ----------
if is_authenticated():
    user = st.session_state.get("user", {})
    name = user.get("full_name", "User")

    # Different welcome messages for admin vs users
    if is_admin():
        st.markdown(f"""
        <div class="welcome-banner">
            <div class="welcome-name">Administrator Dashboard</div>
            <div class="welcome-role">Manage candidates, screen resumes, and generate interviews</div>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="welcome-banner">
            <div class="welcome-name">Welcome back, {name}</div>
            <div class="welcome-role">Your HR Assistant is ready to help you today</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("""
    <div class="assistant-card">
        <div class="assistant-title">Dashboard Assistant</div>
        <div class="assistant-copy">Tell me what you want to do and I will take you there. Try: upload documents, open chat, screen resumes, or generate interview questions.</div>
    </div>
    """, unsafe_allow_html=True)

    with st.form("dashboard_assistant_form"):
        dashboard_request = st.text_input(
            "What do you want to do?",
            placeholder="Example: I want to upload a resume and screen candidates",
        )
        route_submit = st.form_submit_button("Take Me There", use_container_width=True, type="primary")

    if route_submit:
        route, response_message = resolve_dashboard_route(dashboard_request, is_admin())
        if route:
            st.success(response_message)
            st.switch_page(route)
        else:
            st.info(response_message)

    if is_admin():
        st.markdown("### Quick Access")
        col1, col2, col3 = st.columns(3, gap="medium")
        
        with col1:
            if st.button("👥 Admin Panel", use_container_width=True, key="tile_admin"):
                st.switch_page("pages/5_Admin_Panel.py")
            st.caption("Manage candidates")
        
        with col2:
            if st.button("📁 Documents", use_container_width=True, key="tile_admin_documents"):
                st.switch_page("pages/3_Documents.py")
            st.caption("Upload & manage")
        
        with col3:
            if st.button("💬 AI Chat", use_container_width=True, key="tile_admin_chat"):
                st.switch_page("pages/4_Chat.py")
            st.caption("Ask questions")

        col4, col5, col6 = st.columns(3, gap="medium")
        
        with col4:
            if st.button("📄 Resume Screening", use_container_width=True, key="tile_screening"):
                st.switch_page("pages/6_Resume_Screening.py")
            st.caption("ATS scoring")

        with col5:
            if st.button("📊 Candidate Analysis", use_container_width=True, key="tile_analysis"):
                st.switch_page("pages/7_Candidate_Analysis.py")
            st.caption("Profile assessment")

        with col6:
            if st.button("🎯 Interview Generator", use_container_width=True, key="tile_interview"):
                st.switch_page("pages/8_Interview_Generator.py")
            st.caption("Generate questions")
    else:
        st.markdown("### Quick Access")
        col1, col2, col3 = st.columns(3, gap="medium")
        
        with col1:
            if st.button("📁 Documents", use_container_width=True, key="tile_documents"):
                st.switch_page("pages/3_Documents.py")
            st.caption("Upload & manage")
        
        with col2:
            if st.button("💬 AI Chat", use_container_width=True, key="tile_chat"):
                st.switch_page("pages/4_Chat.py")
            st.caption("Ask questions")
        
        with col3:
            if st.button("🎯 Interview Prep", use_container_width=True, key="tile_prep"):
                st.switch_page("pages/8_Interview_Generator.py")
            st.caption("Get prepared")

else:
    # ---------- Login / Register ----------
    st.markdown("""
    <div class="hero-section">
        <div class="hero-brand">HR.ai</div>
        <div class="hero-tagline">The Perfect HR Assistant powered by RAG </div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1.2, 2, 1.2])
    with col2:
        tab1, tab2 = st.tabs(["Sign In", "Create Account"])

        with tab1:
            with st.form("login_form"):
                email = st.text_input("Email", placeholder="your@email.com")
                password = st.text_input("Password", type="password", placeholder="Enter password")
                submitted = st.form_submit_button("Sign In", use_container_width=True, type="primary")

                if submitted:
                    if not email or not password:
                        st.error("Please fill in all fields.")
                    else:
                        try:
                            from utils.api_client import login
                            result = login(email, password)
                            st.session_state["authenticated"] = True
                            st.session_state["token"] = result["access_token"]
                            st.session_state["user"] = result["user"]
                            st.success("Signed in successfully.")
                            st.rerun()
                        except Exception:
                            st.error("Invalid email or password.")

        with tab2:
            st.session_state.setdefault("reg_name", "")
            st.session_state.setdefault("reg_email", "")
            st.session_state.setdefault("reg_password", "")
            st.session_state.setdefault("reg_phone", "")
            st.session_state.setdefault("reg_exp", 0.0)
            st.session_state.setdefault("reg_dept", "")
            st.session_state.setdefault("reg_position", "")
            st.session_state.setdefault("reg_skills", "")
            pending_autofill = st.session_state.pop("reg_autofill_data", None)
            if pending_autofill:
                if not st.session_state.get("reg_name") and pending_autofill.get("full_name"):
                    st.session_state["reg_name"] = pending_autofill["full_name"]
                if not st.session_state.get("reg_email") and pending_autofill.get("email"):
                    st.session_state["reg_email"] = pending_autofill["email"]
                if not st.session_state.get("reg_phone") and pending_autofill.get("phone"):
                    st.session_state["reg_phone"] = pending_autofill["phone"]
                if float(st.session_state.get("reg_exp") or 0.0) == 0 and pending_autofill.get("experience_years"):
                    st.session_state["reg_exp"] = float(pending_autofill["experience_years"])
                if not st.session_state.get("reg_dept") and pending_autofill.get("department"):
                    st.session_state["reg_dept"] = pending_autofill["department"]
                if not st.session_state.get("reg_position") and pending_autofill.get("position_applied"):
                    st.session_state["reg_position"] = pending_autofill["position_applied"]
                if not st.session_state.get("reg_skills") and pending_autofill.get("skills"):
                    st.session_state["reg_skills"] = ", ".join(pending_autofill["skills"])

            with st.form("register_form"):
                reg_name = st.text_input("Full Name *", placeholder="Jane Doe", key="reg_name")
                reg_email = st.text_input("Email *", placeholder="your@email.com", key="reg_email")
                reg_password = st.text_input("Password *", type="password", placeholder="Min 6 characters", key="reg_password")
                reg_phone = st.text_input("Phone", placeholder="+1234567890", key="reg_phone")

                col_a, col_b = st.columns(2)
                with col_a:
                    reg_exp = st.number_input("Experience (years)", min_value=0.0, max_value=50.0, step=0.5, key="reg_exp")
                with col_b:
                    reg_dept = st.text_input("Department", placeholder="Engineering", key="reg_dept")

                reg_position = st.text_input("Position Applied For", placeholder="Software Engineer", key="reg_position")
                reg_skills = st.text_input("Skills (comma-separated)", placeholder="Python, React, SQL", key="reg_skills")
                reg_resume = st.file_uploader("Upload Resume (PDF/DOCX)", type=["pdf", "docx", "txt"])

                btn_col1, btn_col2 = st.columns(2)
                with btn_col1:
                    parse_submit = st.form_submit_button("Auto-Fill From Resume", use_container_width=True)
                with btn_col2:
                    reg_submit = st.form_submit_button("Create Account", use_container_width=True, type="primary")

                if parse_submit:
                    if not reg_resume:
                        st.error("Upload a resume first to auto-fill your profile.")
                    else:
                        try:
                            from utils.api_client import parse_resume_profile

                            st.session_state["reg_autofill_data"] = parse_resume_profile(reg_resume)
                            st.success("Profile auto-filled from resume. Review and create the account.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Resume parsing failed: {e}")

                if reg_submit:
                    if not reg_name or not reg_email or not reg_password:
                        st.error("Please fill in all required fields (*).")
                    elif len(reg_password) < 6:
                        st.error("Password must be at least 6 characters.")
                    else:
                        try:
                            from utils.api_client import register_with_resume

                            skills_list = [s.strip() for s in reg_skills.split(",") if s.strip()] if reg_skills else []
                            form_data = {
                                "email": reg_email,
                                "password": reg_password,
                                "full_name": reg_name,
                                "phone": reg_phone or "",
                                "experience_years": reg_exp,
                                "skills": str(skills_list).replace("'", '"'),
                                "department": reg_dept or "",
                                "position_applied": reg_position or "",
                            }

                            result = register_with_resume(form_data, reg_resume)
                            st.session_state["authenticated"] = True
                            st.session_state["token"] = result["access_token"]
                            st.session_state["user"] = result["user"]
                            st.success("Account created successfully.")
                            st.rerun()
                        except Exception as e:
                            error_msg = str(e)
                            if "400" in error_msg:
                                st.error("This email is already registered. Please sign in instead.")
                            else:
                                st.error(f"Registration failed: {error_msg}")
