from __future__ import annotations

import json
import re
from typing import Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from backend.services.rag_pipeline import get_llm, retrieve_context
from backend.vector_store.chroma_store import similarity_search


def _estimate_experience_years_from_resume(resume_text: str) -> float:
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years|year|yrs|yr)", resume_text, flags=re.IGNORECASE)
    if not matches:
        return 0.0
    try:
        return max(float(match) for match in matches)
    except ValueError:
        return 0.0


def infer_candidate_profile_from_resume(resume_text: str, candidate_name: str = "Candidate") -> dict:
    analysis = analyze_candidate(
        resume_text=resume_text,
        candidate_name=candidate_name,
    )
    inferred_experience = _estimate_experience_years_from_resume(resume_text)
    if inferred_experience == 0:
        inferred_experience = {
            "fresher": 1.0,
            "intermediate": 2.0,
            "experienced": 5.0,
            "senior": 8.0,
        }.get(analysis.get("experience_level", ""), 0.0)

    inferred_skills = analysis.get("core_competencies") or analysis.get("technical_skills") or []
    return {
        "experience_years": inferred_experience,
        "skills": inferred_skills,
        "experience_level": analysis.get("experience_level", "unknown"),
    }


def screen_resume_against_jd(
    resume_text: str,
    jd_text: str,
    candidate_name: str,
    candidate_skills: list[str] = None,
    experience_years: float = 0,
) -> dict:
    """Screen a resume against a job description with detailed ATS scoring."""
    inferred_profile = None
    if not candidate_skills and experience_years == 0:
        inferred_profile = infer_candidate_profile_from_resume(resume_text, candidate_name)
        candidate_skills = inferred_profile.get("skills", [])
        experience_years = inferred_profile.get("experience_years", 0.0)

    llm = get_llm(temperature=0.1)

    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an expert HR recruiter and ATS (Applicant Tracking System) analyst. 
Analyze the candidate's resume against the job description and provide a detailed screening report.

You must return a valid JSON response with this exact structure:
{{
    "ats_score": <float 0-100>,
    "experience_level": "<fresher|intermediate|experienced|senior>",
    "recommendation": "<shortlisted|not_shortlisted|review>",
    "strengths": ["strength1", "strength2", ...],
    "weaknesses": ["weakness1", "weakness2", ...],
    "missing_skills": ["skill1", "skill2", ...],
    "matching_skills": ["skill1", "skill2", ...],
    "detailed_analysis": "<comprehensive analysis paragraph>",
    "rejection_reason": "<reason if not shortlisted, empty string otherwise>",
    "improvement_suggestions": ["suggestion1", "suggestion2", ...]
}}

Scoring criteria:
- Skills Match (40%): How well candidate skills match JD requirements
- Experience Relevance (25%): Relevant work experience quality and duration
- Education Fit (15%): Educational background alignment
- Overall Presentation (10%): Resume quality, structure, clarity
- Additional Qualifications (10%): Certifications, projects, achievements

Experience Level Classification:
- fresher: 0-1 years experience
- intermediate: 1-3 years experience
- experienced: 3-7 years experience
- senior: 7+ years experience"""),
        ("human", """Candidate: {name}
Known Skills: {skills}
Experience: {experience} years

RESUME:
{resume}

JOB DESCRIPTION:
{jd}

Provide the detailed ATS screening analysis:""")
    ])

    chain = prompt | llm | StrOutputParser()
    result = chain.invoke({
        "name": candidate_name,
        "skills": ", ".join(candidate_skills or []),
        "experience": experience_years,
        "resume": resume_text[:4000],
        "jd": jd_text[:3000],
    })

    try:
        if "```json" in result:
            result = result.split("```json")[1].split("```")[0]
        elif "```" in result:
            result = result.split("```")[1].split("```")[0]
        return json.loads(result.strip())
    except (json.JSONDecodeError, IndexError):
        return {
            "ats_score": 0,
            "experience_level": "unknown",
            "recommendation": "review",
            "strengths": [],
            "weaknesses": ["Unable to parse resume analysis"],
            "missing_skills": [],
            "matching_skills": [],
            "detailed_analysis": result,
            "rejection_reason": "",
            "improvement_suggestions": [],
        }


def analyze_candidate(
    resume_text: str,
    candidate_name: str,
    experience_years: float = 0,
    skills: list[str] = None,
) -> dict:
    """Analyze a candidate's profile for experience level and capabilities."""
    llm = get_llm(temperature=0.1)

    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an expert HR analyst. Analyze the candidate's resume and profile to provide a comprehensive assessment.

Return a valid JSON response:
{{
    "experience_level": "<fresher|intermediate|experienced|senior>",
    "experience_classification_reason": "<why this level>",
    "core_competencies": ["skill1", "skill2", ...],
    "technical_skills": ["tech1", "tech2", ...],
    "soft_skills": ["soft1", "soft2", ...],
    "strengths": ["strength1", "strength2", ...],
    "areas_of_improvement": ["area1", "area2", ...],
    "resume_summary": "<2-3 sentence summary>",
    "career_trajectory": "<assessment of career growth>",
    "suitable_roles": ["role1", "role2", ...],
    "interview_focus_areas": ["area1", "area2", ...]
}}"""),
        ("human", """Candidate: {name}
Declared Experience: {experience} years
Declared Skills: {skills}

RESUME:
{resume}

Provide comprehensive candidate analysis:""")
    ])

    chain = prompt | llm | StrOutputParser()
    result = chain.invoke({
        "name": candidate_name,
        "experience": experience_years,
        "skills": ", ".join(skills or []),
        "resume": resume_text[:4000],
    })

    try:
        if "```json" in result:
            result = result.split("```json")[1].split("```")[0]
        elif "```" in result:
            result = result.split("```")[1].split("```")[0]
        return json.loads(result.strip())
    except (json.JSONDecodeError, IndexError):
        return {
            "experience_level": "unknown",
            "resume_summary": result[:500],
            "strengths": [],
            "areas_of_improvement": [],
            "core_competencies": skills or [],
        }


def get_resume_text_for_user(user_id: int) -> str:
    """Retrieve the resume text for a user from the vector store."""
    results = similarity_search(
        "resume education experience skills projects",
        k=20,
        filter_dict={"user_id": user_id, "document_type": "resume"},
    )
    if not results:
        # Try without document_type filter
        results = similarity_search(
            "resume education experience skills projects",
            k=10,
            filter_dict={"user_id": user_id},
        )
    return "\n\n".join([r["content"] for r in results])
