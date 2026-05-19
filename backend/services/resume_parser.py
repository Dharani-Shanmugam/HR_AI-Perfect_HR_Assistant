from __future__ import annotations

import json
import re

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from backend.services.rag_pipeline import get_llm
from backend.services.screening_service import infer_candidate_profile_from_resume


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")


def _extract_json_object(raw_text: str) -> dict:
    raw_text = (raw_text or "").strip()
    if not raw_text:
        return {}

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        pass

    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}

    try:
        return json.loads(raw_text[start : end + 1])
    except json.JSONDecodeError:
        return {}


def _guess_name(resume_text: str) -> str | None:
    for line in (resume_text or "").splitlines()[:8]:
        candidate = line.strip()
        candidate = re.sub(r"^(?:name|candidate|full\s*name)\s*[:.-]\s*", "", candidate, flags=re.IGNORECASE)
        if not candidate:
            continue
        if len(candidate) > 60:
            continue
        if any(char.isdigit() for char in candidate):
            continue
        if "@" in candidate or "http" in candidate.lower():
            continue
        words = candidate.split()
        if 1 < len(words) <= 4 and all(word[:1].isalpha() for word in words):
            return candidate.title()
    return None


def parse_resume_profile(resume_text: str) -> dict:
    """Infer profile data from resume text using AI with regex/name fallbacks."""
    fallback_profile = infer_candidate_profile_from_resume(resume_text, candidate_name="Candidate")

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You extract candidate profile fields from resume text.
Return a valid JSON object only with this exact shape:
{
  "full_name": "string",
  "email": "string",
  "phone": "string",
  "position_applied": "string",
  "department": "string",
  "skills": ["skill1", "skill2"],
  "experience_years": 0.0
}

Rules:
- Use empty strings for unknown string fields.
- Use an empty array for unknown skills.
- Use a numeric value for experience_years.
- Prefer the resume's explicit contact details.
- Infer a likely role/title from the resume headline, summary, or recent experience.
- Infer department only if it is clear (Engineering, Product, Data, HR, Sales, Marketing, Finance, Operations).
""",
        ),
        (
            "human",
            "Resume text:\n{resume_text}",
        ),
    ])

    parsed: dict = {}
    try:
        llm = get_llm(temperature=0.0)
        chain = prompt | llm | StrOutputParser()
        parsed = _extract_json_object(chain.invoke({"resume_text": resume_text[:6000]}))
    except Exception:
        parsed = {}

    regex_email = EMAIL_RE.search(resume_text or "")
    regex_phone = PHONE_RE.search(resume_text or "")

    skills = parsed.get("skills")
    if not isinstance(skills, list):
        skills = fallback_profile.get("skills", [])

    skills = [str(skill).strip() for skill in skills if str(skill).strip()]

    experience_years = parsed.get("experience_years")
    try:
        experience_years = float(experience_years)
    except (TypeError, ValueError):
        experience_years = float(fallback_profile.get("experience_years", 0.0) or 0.0)

    return {
        "full_name": parsed.get("full_name") or _guess_name(resume_text) or "",
        "email": parsed.get("email") or (regex_email.group(0) if regex_email else ""),
        "phone": parsed.get("phone") or (regex_phone.group(0) if regex_phone else ""),
        "position_applied": parsed.get("position_applied") or "",
        "department": parsed.get("department") or "",
        "skills": skills,
        "experience_years": experience_years,
    }