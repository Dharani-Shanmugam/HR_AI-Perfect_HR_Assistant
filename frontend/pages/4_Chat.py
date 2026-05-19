import json
from io import BytesIO

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="HR.ai - Chat", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_auth, get_token
from utils.sidebar import render_sidebar
from utils.api_client import (
    send_message,
    transcribe_chat_audio,
    list_sessions,
    get_session_messages,
    delete_session,
)

init_session_state()
require_auth()
render_sidebar()

token = get_token()

# Initialize chat state
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "current_session_id" not in st.session_state:
    st.session_state.current_session_id = None
if "chat_voice_reply" not in st.session_state:
    st.session_state.chat_voice_reply = True
if "chat_voice_widget_version" not in st.session_state:
    st.session_state.chat_voice_widget_version = 0
if "chat_voice_bytes" not in st.session_state:
    st.session_state.chat_voice_bytes = None
if "chat_voice_name" not in st.session_state:
    st.session_state.chat_voice_name = None
if "chat_voice_type" not in st.session_state:
    st.session_state.chat_voice_type = None
if "chat_voice_transcript" not in st.session_state:
    st.session_state.chat_voice_transcript = ""
if "chat_voice_transcript_draft" not in st.session_state:
    st.session_state.chat_voice_transcript_draft = ""


def render_sources(sources: list[dict]) -> None:
    if not sources:
        return

    with st.expander(f"Sources ({len(sources)})"):
        for src in sources:
            st.markdown(f"**[Source {src.get('index', '?')}]** {src.get('filename', 'Unknown')} ({src.get('document_type', '')})")
            st.caption(src.get("excerpt", "")[:200])
            st.divider()


def speak_reply(text: str) -> None:
    utterance = json.dumps(text)
    components.html(
        f"""
        <script>
        const text = {utterance};
        if (text) {{
            window.speechSynthesis.cancel();
            const speech = new SpeechSynthesisUtterance(text);
            speech.rate = 1;
            speech.pitch = 1;
            speech.volume = 1;
            window.speechSynthesis.speak(speech);
        }}
        </script>
        """,
        height=0,
    )


def clear_voice_recording() -> None:
    st.session_state.chat_voice_bytes = None
    st.session_state.chat_voice_name = None
    st.session_state.chat_voice_type = None
    st.session_state.chat_voice_transcript = ""
    st.session_state.chat_voice_transcript_draft = ""
    st.session_state.chat_voice_widget_version += 1


def build_voice_file() -> BytesIO:
    voice_file = BytesIO(st.session_state.chat_voice_bytes)
    voice_file.name = st.session_state.chat_voice_name or "voice_prompt.wav"
    voice_file.type = st.session_state.chat_voice_type or "audio/wav"
    return voice_file


def submit_prompt(prompt: str) -> None:
    clean_prompt = prompt.strip()
    if not clean_prompt:
        return

    st.session_state.chat_messages.append({"role": "user", "content": clean_prompt, "sources": None})
    with st.chat_message("user"):
        st.markdown(clean_prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                result = send_message(token, clean_prompt, st.session_state.current_session_id)
                answer = result["message"]["content"]
                sources = result.get("sources", [])
                session_id = result["session_id"]

                st.session_state.current_session_id = session_id
                st.markdown(answer)
                render_sources(sources)

                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": sources,
                })

                if st.session_state.chat_voice_reply:
                    speak_reply(answer)

            except Exception as e:
                error_msg = f"Sorry, I encountered an error: {str(e)}"
                st.error(error_msg)
                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": error_msg,
                    "sources": None,
                })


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
    <div class="welcome-name">💬 HR.ai Chat</div>
    <div class="welcome-role">Ask questions about your uploaded documents — resumes, JDs, policies, offer letters, and more.</div>
</div>
""", unsafe_allow_html=True)

# Main chat area
st.markdown("## HR.ai Chat")
st.caption("Ask questions about your uploaded documents — resumes, JDs, policies, offer letters, and more.")

# Chat sessions in collapsible section
with st.expander("📚 Chat History", expanded=False):
    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown("### Previous Sessions")
    with col2:
        if st.button("🆕 New Chat", use_container_width=True, type="primary"):
            st.session_state.current_session_id = None
            st.session_state.chat_messages = []
            st.rerun()

    try:
        sessions = list_sessions(token)
    except Exception as e:
        st.error(f"Failed to load sessions: {str(e)}")
        sessions = []

    if sessions:
        for s in sessions:
            col1, col2 = st.columns([5, 1])
            with col1:
                title_display = s["title"][:50] + "..." if len(s["title"]) > 50 else s["title"]
                if st.button(f"💬 {title_display}", key=f"sess_{s['id']}", use_container_width=True):
                    st.session_state.current_session_id = s["id"]
                    try:
                        messages = get_session_messages(token, s["id"])
                        st.session_state.chat_messages = [
                            {
                                "role": m["role"],
                                "content": m["content"],
                                "sources": m.get("sources"),
                            }
                            for m in messages
                        ]
                    except Exception:
                        st.session_state.chat_messages = []
                    st.rerun()
            with col2:
                if st.button("🗑️", key=f"del_sess_{s['id']}"):
                    try:
                        delete_session(token, s["id"])
                        if st.session_state.current_session_id == s["id"]:
                            st.session_state.current_session_id = None
                            st.session_state.chat_messages = []
                        st.rerun()
                    except Exception:
                        pass
    else:
        st.info("No chat history yet. Start a new conversation below!")

st.divider()

# Document upload section
with st.expander("📤 Upload Documents", expanded=False):
    st.caption("Upload documents to ask questions about them in the chat")
    from utils.api_client import upload_document
    
    col1, col2 = st.columns([3, 1])
    with col1:
        chat_file = st.file_uploader(
            "Choose a file", 
            type=["pdf", "docx", "txt"],
            key="chat_upload",
            help="Upload resumes, JDs, policies, or other HR documents"
        )
    with col2:
        chat_doc_type = st.selectbox(
            "Type",
            ["auto-detect", "resume", "jd", "policy", "handbook", "offer_letter", "other"],
            key="chat_doc_type"
        )
    
    if chat_file:
        if st.button("Upload", type="primary", use_container_width=True):
            with st.spinner("Uploading and processing..."):
                try:
                    dtype = "other" if chat_doc_type == "auto-detect" else chat_doc_type
                    result = upload_document(token, chat_file, dtype)
                    if result["status"] == "ready":
                        st.success(f"✓ **{result['filename']}** uploaded successfully!")
                    else:
                        st.warning(f"Document uploaded. Status: {result['status']}")
                except Exception as e:
                    st.error(f"Upload failed: {str(e)}")

st.divider()

st.markdown("### Voice Assistant")
voice_col1, voice_col2 = st.columns([3, 1])
with voice_col1:
    voice_prompt = st.audio_input(
        "Speak your question",
        help="Record a question, review it, edit the transcript, then send it to HR.ai.",
        key=f"chat_voice_prompt_{st.session_state.chat_voice_widget_version}",
    )
with voice_col2:
    st.session_state.chat_voice_reply = st.toggle(
        "Read replies aloud",
        value=st.session_state.chat_voice_reply,
        key="chat_voice_reply_toggle",
    )

if voice_prompt:
    voice_bytes = voice_prompt.getvalue()
    if voice_bytes and voice_bytes != st.session_state.chat_voice_bytes:
        st.session_state.chat_voice_bytes = voice_bytes
        st.session_state.chat_voice_name = getattr(voice_prompt, "name", None)
        st.session_state.chat_voice_type = getattr(voice_prompt, "type", None)
        st.session_state.chat_voice_transcript = ""
        st.session_state.chat_voice_transcript_draft = ""

if st.session_state.chat_voice_bytes:
    st.audio(st.session_state.chat_voice_bytes, format=st.session_state.chat_voice_type or "audio/wav")
    st.caption("Review the recording, transcribe it, edit the text if needed, then send it.")

    voice_action_col1, voice_action_col2, voice_action_col3 = st.columns(3)
    with voice_action_col1:
        if st.button("Transcribe Voice", type="primary", use_container_width=True):
            with st.spinner("Transcribing your voice..."):
                try:
                    transcript = transcribe_chat_audio(token, build_voice_file())["transcript"].strip()
                    st.session_state.chat_voice_transcript = transcript
                    st.session_state.chat_voice_transcript_draft = transcript
                    st.rerun()
                except Exception as e:
                    st.error(f"Voice input failed: {str(e)}")
    with voice_action_col2:
        if st.button("Delete Voice", use_container_width=True):
            clear_voice_recording()
            st.rerun()
    with voice_action_col3:
        if st.button("Record Again", use_container_width=True):
            clear_voice_recording()
            st.rerun()

    transcript_draft = st.text_area(
        "Editable transcript",
        key="chat_voice_transcript_draft",
        placeholder="Transcribed voice message will appear here. You can edit it before sending.",
        height=120,
    )

    send_voice_col1, send_voice_col2 = st.columns([2, 1])
    with send_voice_col1:
        if st.button("Send Edited Voice Message", type="primary", use_container_width=True):
            if not transcript_draft.strip():
                st.error("Transcribe or type a message before sending.")
            else:
                submit_prompt(transcript_draft)
                clear_voice_recording()
                st.rerun()
    with send_voice_col2:
        if st.button("Retranscribe", use_container_width=True):
            with st.spinner("Retranscribing your voice..."):
                try:
                    transcript = transcribe_chat_audio(token, build_voice_file())["transcript"].strip()
                    st.session_state.chat_voice_transcript = transcript
                    st.session_state.chat_voice_transcript_draft = transcript
                    st.rerun()
                except Exception as e:
                    st.error(f"Voice input failed: {str(e)}")

st.divider()

# Display messages
for msg in st.session_state.chat_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        # Show sources for assistant messages
        if msg["role"] == "assistant" and msg.get("sources"):
            render_sources(msg["sources"])

# Chat input
if prompt := st.chat_input("Ask about your documents..."):
    submit_prompt(prompt)
