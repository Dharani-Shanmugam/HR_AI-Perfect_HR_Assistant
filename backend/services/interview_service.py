from __future__ import annotations

import json

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from backend.services.rag_pipeline import get_llm


def generate_interview_questions(
    candidate_name: str,
    experience_level: str,
    resume_text: str,
    round_type: str = "technical",
    difficulty: str = "medium",
    num_questions: int = 10,
    jd_text: str = "",
    focus: str = "candidate",
) -> list[dict]:
    """Generate context-aware interview questions based on candidate profile and round type."""
    llm = get_llm(temperature=0.3)

    focus_instructions = {
        "job": "Prioritize the job description, role expectations, required skills, and role-specific scenarios. Keep the questions generally relevant to a suitable candidate for this role instead of tailoring them tightly to one resume.",
        "candidate": "Prioritize the candidate's resume, projects, work history, strengths, gaps, and likely interview follow-ups grounded in that profile. Use the job description to keep the questions role-relevant.",
    }

    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an expert HR interviewer and technical assessor. Generate interview questions tailored to the requested focus, experience level, and interview round.

Round Types:
- technical: Programming, system design, domain-specific technical questions
- hr: Cultural fit, motivation, career goals, salary expectations
- managerial: Leadership, team management, conflict resolution, decision-making
- behavioral: STAR method questions, past experiences, problem-solving scenarios

Difficulty Levels:
- easy: Basic concepts, straightforward scenarios (for freshers)
- medium: Applied knowledge, moderate complexity (for intermediate)
- hard: Deep expertise, complex scenarios, system design (for experienced/senior)

Return a valid JSON array of questions:
[
    {{
        "question": "<the interview question>",
        "category": "<specific topic area>",
        "difficulty": "<easy|medium|hard>",
        "evaluation_criteria": "<what to look for in the answer>",
        "expected_answer_points": ["point1", "point2", "point3"]
    }}
]

IMPORTANT:
- Follow this focus instruction strictly: {focus_instruction}
- Mix different categories within the round type
- Include follow-up style questions
- For technical rounds, include at least 2 coding/design questions
- Ensure questions match the stated difficulty level
- Generate exactly {num_questions} questions"""),
        ("human", """Candidate: {name}
Experience Level: {level}
Round Type: {round}
Difficulty: {difficulty}
Number of Questions: {num_questions}

CANDIDATE RESUME:
{resume}

JOB DESCRIPTION (if available):
{jd}

Generate the interview questions:""")
    ])

    chain = prompt | llm | StrOutputParser()
    result = chain.invoke({
        "name": candidate_name,
        "level": experience_level,
        "round": round_type,
        "difficulty": difficulty,
        "num_questions": num_questions,
        "resume": resume_text[:3000],
        "jd": jd_text[:2000] if jd_text else "Not provided",
        "focus_instruction": focus_instructions.get(focus, focus_instructions["candidate"]),
    })

    try:
        if "```json" in result:
            result = result.split("```json")[1].split("```")[0]
        elif "```" in result:
            result = result.split("```")[1].split("```")[0]
        questions = json.loads(result.strip())
        return questions if isinstance(questions, list) else []
    except (json.JSONDecodeError, IndexError):
        return [{
            "question": "Error generating questions. Please try again.",
            "category": "error",
            "difficulty": difficulty,
            "evaluation_criteria": "",
            "expected_answer_points": [],
        }]
