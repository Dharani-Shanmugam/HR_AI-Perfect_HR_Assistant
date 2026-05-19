from __future__ import annotations

import os
import shutil
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.config import settings
from backend.database import Document, User, get_db
from backend.models import DocumentResponse
from backend.services.ingestion import ingest_document

router = APIRouter(prefix="/api/documents", tags=["Documents"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}


@router.post("/upload", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("other"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}. Allowed: {ALLOWED_EXTENSIONS}")

    if file.size and file.size > 20 * 1024 * 1024:  # 20MB limit
        raise HTTPException(status_code=400, detail="File too large. Maximum size is 20MB.")

    # Save file
    user_dir = os.path.join(settings.upload_dir, str(current_user.id))
    os.makedirs(user_dir, exist_ok=True)
    file_path = os.path.join(user_dir, file.filename)

    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    file_size = os.path.getsize(file_path)

    # Create document record
    doc = Document(
        user_id=current_user.id,
        filename=file.filename,
        file_type=ext.strip("."),
        file_path=file_path,
        document_type=document_type,
        status="processing",
        file_size=file_size,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Ingest document
    try:
        chunk_count = ingest_document(
            file_path=file_path,
            filename=file.filename,
            user_id=current_user.id,
            document_id=doc.id,
            document_type=document_type if document_type != "other" else None,
        )
        doc.status = "ready"
        doc.chunk_count = chunk_count
        # Update document_type if auto-detected
        if document_type == "other":
            from backend.services.ingestion import detect_document_type, extract_text
            text = extract_text(file_path)
            doc.document_type = detect_document_type(file.filename, text)
    except ValueError as e:
        doc.status = "error"
        doc.error_message = str(e)
    except Exception as e:
        doc.status = "error"
        doc.error_message = f"Processing error: {str(e)}"

    db.commit()
    db.refresh(doc)

    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        file_type=doc.file_type,
        document_type=doc.document_type,
        status=doc.status,
        chunk_count=doc.chunk_count,
        file_size=doc.file_size,
        created_at=doc.created_at,
    )


@router.get("/list", response_model=list[DocumentResponse])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = db.query(Document).filter(Document.user_id == current_user.id).order_by(Document.created_at.desc()).all()
    return [
        DocumentResponse(
            id=d.id,
            filename=d.filename,
            file_type=d.file_type,
            document_type=d.document_type,
            status=d.status,
            chunk_count=d.chunk_count,
            file_size=d.file_size,
            created_at=d.created_at,
        )
        for d in docs
    ]


@router.delete("/{document_id}")
async def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Remove from vector store
    from backend.vector_store.chroma_store import delete_by_metadata
    delete_by_metadata({"document_id": document_id})

    # Remove file
    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)

    db.delete(doc)
    db.commit()

    # Purge any remaining orphaned chunks from ChromaDB
    from backend.vector_store.chroma_store import purge_orphaned_chunks
    from backend.database import Document as DocModel
    valid_ids = [d.id for d in db.query(DocModel.id).all()]
    purge_orphaned_chunks(valid_ids)

    return {"message": "Document deleted successfully"}
