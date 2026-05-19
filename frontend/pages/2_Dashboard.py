import streamlit as st

st.set_page_config(page_title="HR.ai - Dashboard", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_auth, is_admin, get_token
from utils.api_client import list_documents, list_sessions, get_my_meetings, get_notifications, dismiss_notification
from utils.sidebar import render_sidebar

init_session_state()
require_auth()
render_sidebar()

# ---------- Global CSS ----------
st.markdown("""
<style>    /* Hide Streamlit's default page navigator */
    section[data-testid="stSidebar"] nav { display: none !important; }
    section[data-testid="stSidebar"] ul { display: none !important; }
    [data-testid="stSidebarNav"] { display: none !important; }
    [data-testid="stSidebarNavItems"] { display: none !important; }
    /* Typography */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
    html, body, [class*="css"] {{ font-family: 'Inter', sans-serif; }}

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

    /* Divider */
    hr {{
        border-color: rgba(99, 102, 241, 0.15) !important;
    }}
</style>
""", unsafe_allow_html=True)

user = st.session_state.get("user", {})
token = get_token()

name = user.get("full_name", "User")
st.markdown(f"""
<div class="welcome-banner">
    <div class="welcome-name">📊 Dashboard</div>
    <div class="welcome-role">Overview and analytics for {name}</div>
</div>
""", unsafe_allow_html=True)

# User stats
col1, col2, col3, col4 = st.columns(4)

try:
    docs = list_documents(token)
except Exception:
    docs = []

try:
    sessions = list_sessions(token)
except Exception:
    sessions = []

ready_docs = [d for d in docs if d.get("status") == "ready"]
total_messages = sum(s.get("message_count", 0) for s in sessions)

with col1:
    st.metric("Documents", len(docs))
with col2:
    st.metric("Processed", len(ready_docs))
with col3:
    st.metric("Chat Sessions", len(sessions))
with col4:
    st.metric("Total Messages", total_messages)

st.divider()

# Profile info
st.markdown("### Your Profile")
col1, col2 = st.columns(2)
with col1:
    st.write(f"**Email:** {user.get('email', 'N/A')}")
    st.write(f"**Phone:** {user.get('phone', 'N/A')}")
    st.write(f"**Experience:** {user.get('experience_years', 0)} years")
with col2:
    st.write(f"**Department:** {user.get('department', 'N/A')}")
    st.write(f"**Position:** {user.get('position_applied', 'N/A')}")
    skills = user.get("skills", [])
    if skills:
        st.write("**Skills:**")
        for skill in skills:
            st.markdown(f"  `{skill}`", unsafe_allow_html=True)

st.divider()

# Recent documents
if docs:
    st.markdown("### Recent Documents")
    for doc in docs[:5]:
        status_label = {"ready": "Ready", "processing": "Processing", "error": "Error"}.get(doc["status"], doc["status"])
        st.write(f"[{status_label}] **{doc['filename']}** -- {doc['document_type']} -- {doc['chunk_count']} chunks")

# Recent chats
if sessions:
    st.markdown("### Recent Conversations")
    for s in sessions[:5]:
        st.write(f"**{s['title'][:60]}** -- {s['message_count']} messages")

st.divider()

# ── Redis Notifications Banner ────────────────────────────────────────────
if not is_admin():
    try:
        notif_data = get_notifications(token)
        pending = notif_data.get("notifications", [])
        if pending:
            for notif in pending:
                cols = st.columns([0.85, 0.15])
                with cols[0]:
                    st.warning(
                        f"🔔 **{notif['title']}**\n\n"
                        f"{notif['message']}\n\n"
                        f"[Join Meeting →]({notif['meeting_url']})"
                    )
                with cols[1]:
                    if st.button("Dismiss", key=f"dismiss_{notif['id']}"):
                        dismiss_notification(token, notif["id"])
                        st.rerun()
    except Exception:
        pass

# Scheduled Meetings
st.markdown("### 📅 Scheduled Interview Meetings")
try:
    from datetime import datetime
    meetings = get_my_meetings(token)
    if not meetings:
        st.info("No upcoming interview meetings scheduled for you yet.")
    else:
        now = datetime.utcnow()
        today = now.date()
        for m in meetings:
            scheduled_dt_obj = datetime.fromisoformat(m["scheduled_at"])
            scheduled_dt = scheduled_dt_obj.strftime("%d %b %Y, %I:%M %p")
            hours_until = (scheduled_dt_obj - now).total_seconds() / 3600
            day_diff = (scheduled_dt_obj.date() - today).days
            if day_diff == 0:
                status_color = "🔴"  # imminent
                badge = " Today"
            elif day_diff == 1:
                status_color = "🟡"
                badge = " ⚠️ Tomorrow!"
            elif hours_until <= 72:
                status_color = "🟡"
                badge = ""
            else:
                status_color = "🟢"
                badge = ""
            with st.expander(f"{status_color} {m['title']} — {scheduled_dt}{badge}", expanded=(day_diff <= 1)):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**Status:** {m['status'].capitalize()}")
                    if m.get("notes"):
                        st.write(f"**Agenda:** {m['notes']}")
                with col2:
                    st.write(f"**Room:** `{m['room_name']}`")
                    if m["status"] == "scheduled":
                        st.link_button("Join Meeting (Jitsi Meet)", m["meeting_url"], type="primary")
except Exception:
    st.info("No interview meetings scheduled for you yet.")
