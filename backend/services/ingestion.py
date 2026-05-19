from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from backend.config import settings
from backend.vector_store.chroma_store import add_documents, delete_by_metadata


def extract_text_from_pdf(file_path: str) -> str:
    reader = PdfReader(file_path)
    text_parts = []
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text_parts.append(page_text)
    return "\n\n".join(text_parts)


def extract_text_from_docx(file_path: str) -> str:
    import docx

    doc = docx.Document(file_path)
    text_parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            text_parts.append(para.text)
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                text_parts.append(row_text)
    return "\n\n".join(text_parts)


def extract_text_from_txt(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def extract_text(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    extractors = {
        ".pdf": extract_text_from_pdf,
        ".docx": extract_text_from_docx,
        ".txt": extract_text_from_txt,
    }
    extractor = extractors.get(ext)
    if not extractor:
        raise ValueError(f"Unsupported file type: {ext}")

    text = extractor(file_path)
    if not text or len(text.strip()) < 10:
        raise ValueError("File appears to be empty or unreadable")
    return text


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_text(text)


def detect_document_type(filename: str, text: str) -> str:
    filename_lower = filename.lower()
    text_lower = text[:2000].lower()

    if any(kw in filename_lower for kw in ["resume", "cv"]):
        return "resume"
    if any(kw in filename_lower for kw in ["jd", "job_desc", "job-desc", "job description"]):
        return "jd"
    if any(kw in filename_lower for kw in ["policy", "handbook"]):
        return "policy"
    if any(kw in filename_lower for kw in ["offer", "appointment"]):
        return "offer_letter"

    # Content-based detection
    if any(kw in text_lower for kw in ["objective", "experience", "education", "skills", "certifications"]):
        resume_signals = sum(1 for kw in ["experience", "education", "skills", "projects", "certifications"] if kw in text_lower)
        if resume_signals >= 3:
            return "resume"

    if any(kw in text_lower for kw in ["job description", "responsibilities", "qualifications", "we are looking"]):
        return "jd"

    if any(kw in text_lower for kw in ["policy", "procedure", "compliance", "guideline"]):
        return "policy"

    if any(kw in text_lower for kw in ["offer letter", "compensation", "joining date", "appointment"]):
        return "offer_letter"

    return "other"


def ingest_document(
    file_path: str,
    filename: str,
    user_id: int,
    document_id: int,
    document_type: Optional[str] = None,
) -> int:
    """Ingest a document: extract text, chunk, embed, and store in vector DB.
    Returns the number of chunks created.
    """
    text = extract_text(file_path)

    if document_type is None or document_type == "other":
        document_type = detect_document_type(filename, text)

    # Remove old chunks for this document (handles re-uploads)
    delete_by_metadata({"document_id": document_id})

    chunks = chunk_text(text)

    metadatas = [
        {
            "document_id": document_id,
            "user_id": user_id,
            "filename": filename,
            "document_type": document_type,
            "chunk_index": i,
            "total_chunks": len(chunks),
            "upload_date": datetime.utcnow().isoformat(),
        }
        for i in range(len(chunks))
    ]

    add_documents(texts=chunks, metadatas=metadatas)
    return len(chunks)
