import streamlit as st

st.set_page_config(page_title="HR.ai - Documents", page_icon="H", layout="wide", initial_sidebar_state="expanded")

from utils.state import init_session_state, require_auth, get_token
from utils.api_client import upload_document, list_documents, delete_document
from utils.sidebar import render_sidebar

init_session_state()
require_auth()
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
    <div class="welcome-name">📄 Documents</div>
    <div class="welcome-role">Upload and manage your documents</div>
</div>
""", unsafe_allow_html=True)

st.markdown("## Document Management")
st.caption("Upload and manage your HR documents -- resumes, JDs, policies, offer letters, and more.")
st.divider()

# Upload section
st.markdown("### Upload Document")
col1, col2 = st.columns([3, 1])
with col1:
    uploaded_file = st.file_uploader(
        "Choose a file",
        type=["pdf", "docx", "txt"],
        help="Supported formats: PDF, DOCX, TXT (max 20MB)",
    )
with col2:
    doc_type = st.selectbox(
        "Document Type",
        ["auto-detect", "resume", "jd", "policy", "handbook", "offer_letter", "other"],
        help="Select document type or let the system auto-detect",
    )

if uploaded_file:
    if st.button("Upload and Process", type="primary", use_container_width=True):
        with st.spinner("Uploading and processing document..."):
            try:
                dtype = "other" if doc_type == "auto-detect" else doc_type
                result = upload_document(token, uploaded_file, dtype)
                if result["status"] == "ready":
                    st.success(f"**{result['filename']}** processed successfully ({result['chunk_count']} chunks)")
                elif result["status"] == "error":
                    st.error(f"Error processing document: {result.get('error_message', 'Unknown error')}")
                else:
                    st.info(f"Document uploaded. Status: {result['status']}")
                st.rerun()
            except Exception as e:
                st.error(f"Upload failed: {str(e)}")

st.divider()

# Document list
st.markdown("### Your Documents")
try:
    documents = list_documents(token)
except Exception:
    documents = []

if not documents:
    st.info("No documents uploaded yet. Upload your first document above.")
else:
    # Summary stats
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total", len(documents))
    with col2:
        ready = len([d for d in documents if d["status"] == "ready"])
        st.metric("Ready", ready)
    with col3:
        total_chunks = sum(d.get("chunk_count", 0) for d in documents)
        st.metric("Total Chunks", total_chunks)

    st.divider()

    # Document cards
    for doc in documents:
        with st.container():
            col1, col2, col3, col4, col5 = st.columns([3, 1.5, 1, 1, 0.8])
            with col1:
                status_label = {"ready": "[Ready]", "processing": "[Processing]", "error": "[Error]"}.get(doc["status"], "[--]")
                st.markdown(f"**{status_label} {doc['filename']}**")
            with col2:
                st.caption(doc["document_type"])
            with col3:
                st.caption(f"{doc['chunk_count']} chunks")
            with col4:
                size_kb = doc.get("file_size", 0) / 1024
                st.caption(f"{size_kb:.1f} KB")
            with col5:
                if st.button("Delete", key=f"del_{doc['id']}", help="Delete document"):
                    try:
                        delete_document(token, doc["id"])
                        st.success("Document deleted.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Delete failed: {str(e)}")
            st.divider()
