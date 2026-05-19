"""Shared sidebar navigation component for all pages"""
from __future__ import annotations

import streamlit as st
from utils.state import is_authenticated, is_admin, logout


def render_sidebar():
    """Render role-based sidebar navigation"""
    if not is_authenticated():
        return
    
    with st.sidebar:
        user = st.session_state.get("user", {})
        st.markdown(f"### {user.get('full_name', 'User')}")
        role_label = "Administrator" if is_admin() else "Candidate"
        st.caption(role_label)
        st.divider()

        # Home button (always clickable/responsive)
        if st.button("🏠 Home", use_container_width=True, key="home_btn"):
            st.switch_page("Home.py")
        
        if is_admin():
            # Admin navigation
            st.page_link("pages/5_Admin_Panel.py", label="👥 Admin Panel")
            st.page_link("pages/3_Documents.py", label="📁 Documents")
            st.page_link("pages/4_Chat.py", label="💬 AI Chat")
            st.page_link("pages/10_People_Operations.py", label="🏢 People Ops")
            st.page_link("pages/6_Resume_Screening.py", label="📄 Resume Screening")
            st.page_link("pages/7_Candidate_Analysis.py", label="📊 Candidate Analysis")
            st.page_link("pages/8_Interview_Generator.py", label="🎯 Interview Generator")
            st.page_link("pages/9_Admin_AI_Chat.py", label="🔐 Admin AI Chat")
        else:
            # User navigation
            st.page_link("pages/2_Dashboard.py", label="📊 Dashboard")
            st.page_link("pages/3_Documents.py", label="📁 Documents")
            st.page_link("pages/4_Chat.py", label="💬 AI Chat")
            st.page_link("pages/10_People_Operations.py", label="🏢 Employee Portal")


        st.divider()
        if st.button("🚪 Sign Out", use_container_width=True):
            logout()
