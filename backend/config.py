from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    app_name: str = os.getenv("APP_NAME", "HR.ai")
    app_timezone: str = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    secret_key: str = os.getenv("SECRET_KEY", "change-me")
    algorithm: str = os.getenv("ALGORITHM", "HS256")
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))

    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./hr_ai.db")

    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    huggingface_api_key: str = os.getenv("HUGGINGFACE_API_KEY", "")

    chroma_persist_dir: str = os.getenv("CHROMA_PERSIST_DIR", "./chroma_data")
    collection_name: str = os.getenv("COLLECTION_NAME", "hr_documents")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

    upload_dir: str = os.getenv("UPLOAD_DIR", "./uploads")

    # Redis / Celery broker
    redis_url: str = os.getenv("REDIS_URL", "memory://")  # set to real Redis URL for production

    # SMTP email (Gmail App Password recommended)
    email_provider: str = os.getenv("EMAIL_PROVIDER", "smtp")
    smtp_host: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_pass: str = os.getenv("SMTP_PASS", "")
    smtp_from_name: str = os.getenv("SMTP_FROM_NAME", "HR.ai")

    # Mailtrap Email API
    mailtrap_api_token: str = os.getenv("MAILTRAP_API_TOKEN", "")
    mailtrap_sender_email: str = os.getenv("MAILTRAP_SENDER_EMAIL", "hello@demomailtrap.co")
    mailtrap_sender_name: str = os.getenv("MAILTRAP_SENDER_NAME", "HR.ai")

    def has_smtp_config(self) -> bool:
        return bool(self.smtp_user and self.smtp_pass)

    def has_mailtrap_config(self) -> bool:
        token = self.mailtrap_api_token.strip()
        placeholder_markers = ("your-", "placeholder", "token-here", "change-me")
        return bool(token) and not any(marker in token.lower() for marker in placeholder_markers)

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

# Ensure directories exist
Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
Path(settings.chroma_persist_dir).mkdir(parents=True, exist_ok=True)
