from __future__ import annotations

import json
import os
import shutil
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.auth import create_access_token, get_current_user, hash_password, verify_password
from backend.config import settings
from backend.database import User, get_db
from backend.models import TokenResponse, UserLogin, UserRegister, UserResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/parse-resume-profile")
async def parse_resume_profile_endpoint(
    resume: UploadFile = File(...),
):
    from backend.services.ingestion import extract_text
    from backend.services.resume_parser import parse_resume_profile

    temp_dir = os.path.join(settings.upload_dir, "tmp")
    os.makedirs(temp_dir, exist_ok=True)

    ext = os.path.splitext(resume.filename or "resume.pdf")[1]
    temp_path = os.path.join(temp_dir, f"resume_parse_{uuid.uuid4().hex}{ext}")

    try:
        with open(temp_path, "wb") as f:
            shutil.copyfileobj(resume.file, f)

        resume_text = extract_text(temp_path)
        return parse_resume_profile(resume_text)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse resume: {exc}")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@router.post("/register", response_model=TokenResponse)
async def register(
    user_data: UserRegister,
    db: Session = Depends(get_db),
):
    # Check if user already exists
    existing = db.query(User).filter(User.email == user_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=user_data.email,
        password_hash=hash_password(user_data.password),
        full_name=user_data.full_name,
        role="user",
        phone=user_data.phone,
        experience_years=user_data.experience_years or 0,
        skills=json.dumps(user_data.skills or []),
        department=user_data.department,
        position_applied=user_data.position_applied,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.id)})
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            phone=user.phone,
            experience_years=user.experience_years,
            skills=user.skills_list,
            department=user.department,
            position_applied=user.position_applied,
            resume_path=user.resume_path,
            created_at=user.created_at,
        ),
    )


@router.post("/register-with-resume", response_model=TokenResponse)
async def register_with_resume(
    email: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    phone: str = Form(""),
    experience_years: float = Form(0.0),
    skills: str = Form("[]"),
    department: str = Form(""),
    position_applied: str = Form(""),
    resume: UploadFile = File(None),
    db: Session = Depends(get_db),
):
    # Validate required fields
    if not email or not password or not full_name:
        raise HTTPException(status_code=422, detail="Email, password, and full name are required")
    
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    resume_path = None
    if resume:
        user_upload_dir = os.path.join(settings.upload_dir, "resumes")
        os.makedirs(user_upload_dir, exist_ok=True)
        safe_filename = f"{email.replace('@', '_at_')}_{resume.filename}"
        resume_path = os.path.join(user_upload_dir, safe_filename)
        with open(resume_path, "wb") as f:
            shutil.copyfileobj(resume.file, f)

    try:
        skills_list = json.loads(skills)
    except json.JSONDecodeError:
        skills_list = [s.strip() for s in skills.split(",") if s.strip()]

    if resume_path:
        try:
            from backend.services.ingestion import extract_text
            from backend.services.resume_parser import parse_resume_profile

            parsed_profile = parse_resume_profile(extract_text(resume_path))
            if not phone:
                phone = parsed_profile.get("phone") or phone
            if experience_years == 0 and parsed_profile.get("experience_years"):
                experience_years = parsed_profile.get("experience_years")
            if not skills_list:
                skills_list = parsed_profile.get("skills") or skills_list
            if not department:
                department = parsed_profile.get("department") or department
            if not position_applied:
                position_applied = parsed_profile.get("position_applied") or position_applied
            if full_name.strip().lower() in {"", "candidate"} and parsed_profile.get("full_name"):
                full_name = parsed_profile["full_name"]
        except Exception:
            pass

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role="user",
        phone=phone,
        experience_years=experience_years,
        skills=json.dumps(skills_list),
        department=department,
        position_applied=position_applied,
        resume_path=resume_path,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # If resume was uploaded, ingest it
    if resume_path:
        from backend.database import Document
        from backend.services.ingestion import ingest_document

        doc = Document(
            user_id=user.id,
            filename=resume.filename,
            file_type=os.path.splitext(resume.filename)[1].lower().strip("."),
            file_path=resume_path,
            document_type="resume",
            status="processing",
            file_size=os.path.getsize(resume_path),
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        try:
            chunk_count = ingest_document(
                file_path=resume_path,
                filename=resume.filename,
                user_id=user.id,
                document_id=doc.id,
                document_type="resume",
            )
            doc.status = "ready"
            doc.chunk_count = chunk_count
        except Exception as e:
            doc.status = "error"
            doc.error_message = str(e)
        db.commit()

    token = create_access_token({"sub": str(user.id)})
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            phone=user.phone,
            experience_years=user.experience_years,
            skills=user.skills_list,
            department=user.department,
            position_applied=user.position_applied,
            resume_path=user.resume_path,
            created_at=user.created_at,
        ),
    )


@router.post("/login", response_model=TokenResponse)
async def login(user_data: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == user_data.email).first()
    if not user or not verify_password(user_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": str(user.id)})
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            phone=user.phone,
            experience_years=user.experience_years,
            skills=user.skills_list,
            department=user.department,
            position_applied=user.position_applied,
            resume_path=user.resume_path,
            created_at=user.created_at,
        ),
    )


@router.post("/token", response_model=TokenResponse)
async def token_oauth2(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    """
    OAuth2 compatible token endpoint.
    Accepts form-encoded username and password (for Swagger UI).
    """
    user = db.query(User).filter(User.email == username).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token({"sub": str(user.id)})
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            phone=user.phone,
            experience_years=user.experience_years,
            skills=user.skills_list,
            department=user.department,
            position_applied=user.position_applied,
            resume_path=user.resume_path,
            created_at=user.created_at,
        ),
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        phone=current_user.phone,
        experience_years=current_user.experience_years,
        skills=current_user.skills_list,
        department=current_user.department,
        position_applied=current_user.position_applied,
        resume_path=current_user.resume_path,
        created_at=current_user.created_at,
    )
