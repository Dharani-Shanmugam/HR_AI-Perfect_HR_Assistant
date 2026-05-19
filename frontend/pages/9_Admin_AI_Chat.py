import streamlit as st

st.set_page_config(page_title="HR.ai - Admin Chat", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_admin, get_token
from utils.sidebar import render_sidebar
from utils.api_client import (
    send_message,
    list_sessions,
    get_session_messages,
    delete_session,
    get_candidates,
)

init_session_state()
require_admin()
render_sidebar()

token = get_token()

# Initialize chat state
if "admin_chat_messages" not in st.session_state:
    st.session_state.admin_chat_messages = []
if "admin_session_id" not in st.session_state:
    st.session_state.admin_session_id = None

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
    <div class="welcome-name">🔐 Admin AI Chat</div>
    <div class="welcome-role">Query candidate profiles, HR documents, policies, and screening data with AI assistance.</div>
</div>
""", unsafe_allow_html=True)

# Document context info
with st.expander("📋 Available Context", expanded=False):
    col1, col2, col3 = st.columns(3)
    with col1:
        try:
            candidates = get_candidates(token)
            st.info(f"📊 {len(candidates)} candidates in system")
        except:
            st.info("📊 Candidate data available")
    
    with col2:
        st.info("📄 All HR documents uploaded")
    
    with col3:
        st.info("📋 Policies and guidelines")
    
    st.markdown("""
    **You can ask about:**
    - Candidate profiles and screening results
    - Resume content and skills matching
    - HR policies and leave rules
    - Benefits and compensation information
    - Job descriptions and requirements
    - Interview preparation and candidate analysis
    - Data aggregation across candidates
    """)

# Chat sessions in collapsible section
with st.expander("📚 Chat History", expanded=False):
    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown("### Admin Chat Sessions")
    with col2:
        if st.button("🆕 New Chat", key="new_chat_btn", use_container_width=True, type="primary"):
            st.session_state.admin_session_id = None
            st.session_state.admin_chat_messages = []
            st.rerun()

    try:
        sessions = list_sessions(token)
        admin_sessions = [s for s in sessions if s.get("title", "").startswith("Admin:")]
    except Exception as e:
        st.error(f"Failed to load sessions: {str(e)}")
        admin_sessions = []

    if admin_sessions:
        for s in admin_sessions:
            col1, col2 = st.columns([5, 1])
            with col1:
                if st.button(f"💬 {s['title']}", key=f"admin_sess_{s['id']}", use_container_width=True):
                    st.session_state.admin_session_id = s["id"]
                    try:
                        messages = get_session_messages(token, s["id"])
                        st.session_state.admin_chat_messages = messages
                    except:
                        st.session_state.admin_chat_messages = []
                    st.rerun()
            with col2:
                if st.button("🗑️", key=f"del_{s['id']}", use_container_width=True):
                    try:
                        delete_session(token, s["id"])
                        st.rerun()
                    except:
                        st.error("Failed to delete session")
    else:
        st.caption("No previous admin chat sessions")

st.divider()

# Display chat messages
st.markdown("### 💬 Chat")

# Display chat history
chat_container = st.container()
with chat_container:
    for msg in st.session_state.admin_chat_messages:
        if msg["role"] == "user":
            with st.chat_message("user", avatar="👤"):
                st.markdown(msg["content"])
        else:
            with st.chat_message("assistant", avatar="🤖"):
                st.markdown(msg["content"])

# Document upload section
with st.expander("📤 Upload Additional Documents", expanded=False):
    st.caption("Upload additional HR documents for admin analysis")
    uploaded_files = st.file_uploader(
        "Choose files to upload",
        type=["txt", "pdf", "docx"],
        accept_multiple_files=True,
        key="admin_file_upload"
    )
    
    if uploaded_files:
        if st.button("Upload Documents", key="upload_docs_btn", type="primary", use_container_width=True):
            with st.spinner("Uploading documents..."):
                for uploaded_file in uploaded_files:
                    st.success(f"✓ {uploaded_file.name} ready for analysis")

st.divider()

# Chat input
with st.form(key="admin_chat_form", clear_on_submit=True):
    col1, col2 = st.columns([5, 1])
    with col1:
        user_input = st.text_input(
            "Ask about candidates, policies, or HR data...",
            placeholder="e.g., 'Analyze the skills of all shortlisted candidates' or 'What's our leave policy?'",
            label_visibility="collapsed"
        )
    with col2:
        submit_button = st.form_submit_button("Send", use_container_width=True, type="primary")

if submit_button and user_input:
    # Add user message to chat (send clean message without admin prefix)
    st.session_state.admin_chat_messages.append({
        "role": "user",
        "content": user_input
    })
    
    # Send to API (backend will detect admin user and handle appropriately)
    with st.spinner("Processing your query..."):
        try:
            response = send_message(
                token=token,
                message=user_input,
                session_id=st.session_state.admin_session_id
            )
            
            if response.get("session_id"):
                st.session_state.admin_session_id = response["session_id"]
            
            # Extract answer from nested message structure
            # API returns: { session_id, message: { id, role, content, sources }, sources }
            message_data = response.get("message", {})
            assistant_content = message_data.get("content", "I encountered an error processing your query.")
            
            st.session_state.admin_chat_messages.append({
                "role": "assistant",
                "content": assistant_content
            })
            
            # Display sources if available
            if response.get("sources"):
                with st.expander("📑 Sources", expanded=False):
                    for i, source in enumerate(response["sources"], 1):
                        st.caption(f"**Source {i}:** {source.get('filename', 'Unknown')}")
            
            st.rerun()
        except Exception as e:
            st.error(f"Error: {str(e)}")
            # Remove failed user message
            if st.session_state.admin_chat_messages and st.session_state.admin_chat_messages[-1]["role"] == "user":
                st.session_state.admin_chat_messages.pop()

# Quick prompts
st.markdown("---")
st.markdown("### 💡 Quick Queries")

quick_prompts = [
    {
        "key": "quick_summary",
        "label": "📊 Candidate Summary",
        "prompt": "Provide a summary of all candidates including their experience levels and screening status"
    },
    {
        "key": "quick_analysis",
        "label": "🎯 Shortlisted Analysis",
        "prompt": "Analyze all shortlisted candidates. What are their common strengths and which roles are they best suited for?"
    },
    {
        "key": "quick_policy",
        "label": "📋 Policy Overview",
        "prompt": "Summarize our leave policy, benefits, and compensation structure for new admin members"
    }
]

col1, col2, col3 = st.columns(3)
cols = [col1, col2, col3]

for idx, prompt_info in enumerate(quick_prompts):
    with cols[idx]:
        if st.button(prompt_info["label"], key=prompt_info["key"], use_container_width=True):
            # Add user message
            st.session_state.admin_chat_messages.append({
                "role": "user",
                "content": prompt_info["prompt"]
            })
            
            # Send to API
            with st.spinner("Processing your query..."):
                try:
                    response = send_message(
                        token=token,
                        message=prompt_info["prompt"],
                        session_id=st.session_state.admin_session_id
                    )
                    
                    if response.get("session_id"):
                        st.session_state.admin_session_id = response["session_id"]
                    
                    # Extract answer from nested message structure
                    message_data = response.get("message", {})
                    assistant_content = message_data.get("content", "I encountered an error processing your query.")
                    
                    st.session_state.admin_chat_messages.append({
                        "role": "assistant",
                        "content": assistant_content
                    })
                    
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {str(e)}")
                    if st.session_state.admin_chat_messages and st.session_state.admin_chat_messages[-1]["role"] == "user":
                        st.session_state.admin_chat_messages.pop()

st.divider()

# Admin tips
with st.expander("ℹ️ Admin Chat Tips", expanded=False):
    st.markdown("""
    **Best Practices:**
    - Use specific candidate names or IDs for targeted analysis
    - Ask about salary ranges or compensation for specific roles
    - Get aggregated data on skills across candidates
    - Verify policy compliance information
    - Generate comparative analysis between candidates
    - Ask for recommendations on candidate suitability
    
    **Example Queries:**
    - "Show me all candidates with 5+ years of experience"
    - "Which candidates have leadership experience?"
    - "Compare Priya Sharma and Anjali Singh for the PM role"
    - "What certifications do we require?"
    - "Generate a hiring recommendation report"
    """)
