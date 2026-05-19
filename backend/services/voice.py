from __future__ import annotations

import io
import logging

import requests

from backend.config import settings

logger = logging.getLogger(__name__)

GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_TRANSCRIPTION_MODEL = "whisper-large-v3-turbo"


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "voice_prompt.wav",
    content_type: str = "audio/wav",
) -> str:
    """Transcribe microphone audio using Groq's Whisper-compatible API."""
    if not settings.groq_api_key:
        raise ValueError("Voice transcription is not configured. Add GROQ_API_KEY to enable it.")

    if not audio_bytes:
        raise ValueError("The recorded audio is empty. Please try again.")

    files = {
        "file": (filename, io.BytesIO(audio_bytes), content_type or "audio/wav"),
    }
    data = {
        "model": GROQ_TRANSCRIPTION_MODEL,
        "response_format": "json",
        "language": "en",
    }
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key}",
    }

    try:
        response = requests.post(
            GROQ_TRANSCRIPTION_URL,
            headers=headers,
            data=data,
            files=files,
            timeout=120,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.error("Voice transcription request failed: %s", exc)
        raise RuntimeError("Voice transcription failed. Please try again.") from exc

    transcript = response.json().get("text", "").strip()
    if not transcript:
        raise ValueError("No speech was detected. Please record your question again.")

    return transcript