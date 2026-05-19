from __future__ import annotations

import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.auth import hash_password
from backend.config import settings
from backend.database import User, get_db_session, init_db
from backend.routers import admin, auth_router, chat, documents
from backend.routers.hr_ops import router as hr_ops_router
from backend.routers.meetings import router as meetings_router

app = FastAPI(
    title=settings.app_name,
    description="Intelligent HR RAG Assistant with agentic workflows",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(auth_router.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(admin.router)
app.include_router(meetings_router)
app.include_router(hr_ops_router)


@app.on_event("startup")
async def startup():
    init_db()
    _seed_admin()


def _seed_admin():
    """Create default admin user if it doesn't exist."""
    db = get_db_session()
    try:
        existing = db.query(User).filter(User.email == "admin@gmail.com").first()
        if not existing:
            admin_user = User(
                email="admin@gmail.com",
                password_hash=hash_password("admin@123"),
                full_name="HR Admin",
                role="admin",
                department="Human Resources",
            )
            db.add(admin_user)
            db.commit()
    finally:
        db.close()


@app.get("/")
async def root():
    return {
        "app": settings.app_name,
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}
