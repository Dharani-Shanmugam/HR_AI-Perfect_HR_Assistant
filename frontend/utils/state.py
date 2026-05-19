from __future__ import annotations

import streamlit as st


def init_session_state():
    """Initialize all session state variables."""
    defaults = {
        "authenticated": False,
        "token": None,
        "user": None,
        "current_session_id": None,
        "chat_messages": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def is_authenticated() -> bool:
    return st.session_state.get("authenticated", False)


def is_admin() -> bool:
    user = st.session_state.get("user")
    return user and user.get("role") == "admin"


def get_token() -> str:
    return st.session_state.get("token", "")


def logout():
    """Logout user by clearing session and redirecting to login page."""
    for key in ["authenticated", "token", "user", "current_session_id", "chat_messages", "admin_chat_messages", "admin_session_id"]:
        if key in st.session_state:
            del st.session_state[key]
    st.switch_page("Home.py")
    st.stop()


def require_auth():
    """Redirect to login if not authenticated."""
    if not is_authenticated():
        st.switch_page("Home.py")
        st.stop()


def require_admin():
    """Redirect if not admin."""
    if not is_authenticated():
        st.switch_page("Home.py")
        st.stop()
    if not is_admin():
        st.error("This page is only accessible to administrators.")
        st.stop()
