"""Resume parsing (PDF/DOCX) and transparent Resume vs Job Description matching."""

from __future__ import annotations

import io
import re
from typing import Any

from fastapi import HTTPException, status

from services.intelligence_service import ROLE_BLUEPRINTS, SKILL_ALIASES

CONCEPT_KEYWORDS = [
    "authentication", "authorization", "testing", "debugging", "deployment",
    "ci/cd", "version control", "object-oriented", "oop", "async",
    "validation", "security", "indexing", "normalization", "transactions",
    "data cleaning", "exploratory data analysis", "eda", "visualization",
    "feature engineering", "cross-validation", "api documentation", "openapi",
    "swagger", "microservices", "caching", "logging", "agile", "scrum",
]

DEGREE_PATTERNS = [
    (r"\b(b\.?e\.?|b\.?tech|bachelor|bsc|b\.sc|bca|computer engineering|computer science)\b", "Bachelor's / B.E. / B.Tech / CS"),
    (r"\b(m\.?e\.?|m\.?tech|master|mca|msc|m\.sc)\b", "Master's / M.Tech / MCA"),
]

EXP_REGEX = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)\s*(?:of\s+)?experience", re.IGNORECASE)


def extract_text_from_resume_bytes(data: bytes, ext: str) -> str:
    """Safely extract plain text from validated PDF or DOCX bytes."""
    text = ""
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            pages = []
            for page in reader.pages[:20]:  # Safety cap
                pages.append(page.extract_text() or "")
            text = "\n".join(pages)
        elif ext == ".docx":
            from docx import Document

            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells if cell.text.strip()))
            text = "\n".join(parts)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported resume file format.",
            )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not read text from the uploaded file. Please try another file or paste your resume text directly.",
        )

    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) < 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Little or no readable text was found in the file (it may be scanned/image-only). Please paste resume text directly.",
        )
    return text.strip()[:50000]


def _term_present(term: str, text_lower: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])"
    return bool(re.search(pattern, text_lower))


def _skill_match_state(skill_name: str, text_lower: str) -> str:
    """Return 'exact', 'partial', or 'missing'."""
    aliases = SKILL_ALIASES.get(skill_name, [skill_name.lower()])
    if _term_present(skill_name, text_lower) or _term_present(aliases[0], text_lower):
        return "exact"
    for alias in aliases[1:]:
        if _term_present(alias, text_lower):
            return "partial"
    return "missing"


def analyze_resume_vs_jd(
    resume_text: str,
    job_description: str,
    target_role: str = "Junior Python Developer",
) -> dict[str, Any]:
    """Perform transparent weighted keyword/concept matching between resume and JD."""
    resume_clean = (resume_text or "").strip()
    jd_clean = (job_description or "").strip()

    if len(resume_clean) < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide at least 30 characters of resume text (paste text or upload a PDF/DOCX).",
        )
    if len(jd_clean) < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please paste a job description (at least 30 characters).",
        )

    res_lower = resume_clean.lower()
    jd_lower = jd_clean.lower()

    # Combine JD skills with selected role baseline
    role_bp = next(
        (b for b in ROLE_BLUEPRINTS if b["role"].lower() == target_role.strip().lower()),
        ROLE_BLUEPRINTS[0],
    )

    jd_required_skills = [
        name for name in SKILL_ALIASES if _skill_match_state(name, jd_lower) != "missing"
    ]
    evaluation_skills = jd_required_skills if jd_required_skills else role_bp["required_skills"]

    matching_skills: list[str] = []
    partial_skills: list[str] = []
    missing_skills: list[str] = []

    for skill in evaluation_skills:
        state = _skill_match_state(skill, res_lower)
        if state == "exact":
            matching_skills.append(skill)
        elif state == "partial":
            partial_skills.append(skill)
        else:
            missing_skills.append(skill)

    # 1. Skill Match (weight 55)
    skill_credit = len(matching_skills) + (0.5 * len(partial_skills))
    skill_ratio = skill_credit / len(evaluation_skills) if evaluation_skills else 0.0
    skill_score = round(skill_ratio * 55)

    # 2. Technical Concepts (weight 15)
    jd_concepts = [c for c in CONCEPT_KEYWORDS if _term_present(c, jd_lower)]
    matched_concepts = [c for c in jd_concepts if _term_present(c, res_lower)]
    missing_concepts = [c for c in jd_concepts if c not in matched_concepts]
    if jd_concepts:
        concept_score = round((len(matched_concepts) / len(jd_concepts)) * 15)
    else:
        res_concepts = [c for c in CONCEPT_KEYWORDS if _term_present(c, res_lower)]
        concept_score = min(15, round((len(res_concepts) / 5) * 15))

    # 3. Project Evidence (weight 15)
    has_project_section = bool(re.search(r"\b(projects?|portfolio|github)\b", res_lower))
    project_skill_bonus = min(1.0, len(matching_skills) / max(3, len(evaluation_skills) * 0.5))
    project_score = round(((0.5 if has_project_section else 0.15) + (0.5 * project_skill_bonus)) * 15)

    # 4. Education Requirement Compatibility (weight 10)
    jd_degree_hits = [label for pat, label in DEGREE_PATTERNS if re.search(pat, jd_lower)]
    res_degree_hits = [label for pat, label in DEGREE_PATTERNS if re.search(pat, res_lower)]
    if not jd_degree_hits:
        edu_status = "No specific degree requirement detected in job description."
        edu_score = 8
    elif res_degree_hits:
        edu_status = f"Compatible: resume mentions {', '.join(res_degree_hits)}."
        edu_score = 10
    else:
        edu_status = f"Check requirement: JD mentions {', '.join(jd_degree_hits)}."
        edu_score = 3

    # 5. Experience Requirement Compatibility (weight 5)
    exp_match = EXP_REGEX.search(jd_lower)
    fresher_ok = bool(re.search(r"\b(fresher|entry[- ]?level|0\s*-\s*[12]|graduate|trainee|intern)\b", jd_lower))
    res_has_intern = bool(re.search(r"\b(intern|internship|experience|developer)\b", res_lower))
    if exp_match:
        yrs = int(exp_match.group(1))
        if yrs <= 1:
            exp_status = f"Entry-level fit: JD asks for {yrs}+ year(s) experience."
            exp_score = 5 if res_has_intern else 3
        elif yrs == 2:
            exp_status = f"Stretch role: JD asks for {yrs}+ years; emphasize internship & tested projects."
            exp_score = 3
        else:
            exp_status = f"Experience gap: JD asks for {yrs}+ years experience."
            exp_score = 1
    elif fresher_ok:
        exp_status = "Good fit: JD appears open to freshers / entry-level graduates / trainees."
        exp_score = 5
    else:
        exp_status = "No explicit minimum years detected; confirm seniority in the listing."
        exp_score = 4

    overall_score = min(100, skill_score + concept_score + project_score + edu_score + exp_score)

    # Actionable improvement suggestions
    suggestions: list[str] = []
    if missing_skills:
        suggestions.append(
            f"Only add skills you genuinely know and can defend: consider learning or highlighting {', '.join(missing_skills[:5])}."
        )
    if partial_skills:
        suggestions.append(
            f"Use exact standard terminology from the JD where accurate (e.g., {', '.join(partial_skills[:4])})."
        )
    if missing_concepts:
        suggestions.append(
            f"Reflect relevant engineering concepts in project bullets: {', '.join(missing_concepts[:5])}."
        )
    if not has_project_section:
        suggestions.append("Add a dedicated Projects section with tech stacks and GitHub links.")
    if not suggestions:
        suggestions.append("Strong keyword alignment! Tailor your top 2 project bullets to match the company's exact problem statement.")

    interview_prep = [f"Review core concepts for {s}" for s in (missing_skills + matching_skills)[:5]]
    interview_prep.extend([f"Prepare to discuss {topic}" for topic in role_bp["interview_topics"][:3]])

    return {
        "target_role": role_bp["role"],
        "overall_score": overall_score,
        "scoring_breakdown": [
            {"component": "Skill Keyword Match", "score": skill_score, "max": 55, "detail": f"{len(matching_skills)} exact, {len(partial_skills)} partial of {len(evaluation_skills)} skills"},
            {"component": "Relevant Project Evidence", "score": project_score, "max": 15, "detail": "Checks for Projects/GitHub section & matched stack"},
            {"component": "Technical Concepts", "score": concept_score, "max": 15, "detail": f"{len(matched_concepts)}/{len(jd_concepts) or 5} concepts matched"},
            {"component": "Education Compatibility", "score": edu_score, "max": 10, "detail": edu_status},
            {"component": "Experience Compatibility", "score": exp_score, "max": 5, "detail": exp_status},
        ],
        "matching_skills": matching_skills,
        "partial_skills": partial_skills,
        "missing_skills": missing_skills,
        "matched_concepts": matched_concepts,
        "missing_concepts": missing_concepts,
        "education_compatibility": edu_status,
        "experience_compatibility": exp_status,
        "resume_improvements": suggestions,
        "interview_preparation": list(dict.fromkeys(interview_prep)),
        "disclaimer": (
            "Transparent keyword & concept overlap score computed locally (no resume data leaves this server). "
            "It does NOT predict hiring outcomes or guarantee ATS approval."
        ),
    }
