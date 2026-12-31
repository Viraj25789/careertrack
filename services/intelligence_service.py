"""Transparent, deterministic Profile Intelligence & Skills Gap engine."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from models import Application, InterviewQuestion, LearningTask, User, UserProfile, UserQuestionProgress, UserSkill

ROLE_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "role": "Junior Python Developer",
        "required_skills": ["Python", "SQL", "Git and GitHub", "REST APIs", "pytest"],
        "preferred_skills": ["Flask", "FastAPI", "PostgreSQL", "Linux", "Docker"],
        "recommended_learning": [
            "Practice Python data structures, error handling, and OOP exercises daily.",
            "Write automated pytest tests covering edge cases and failure paths.",
            "Review SQL JOINs, GROUP BY, subqueries, and indexing basics.",
        ],
        "portfolio_improvements": [
            "Add clear READMEs with setup instructions, architecture overview, and screenshots.",
            "Pin 2–3 well-tested Python repositories with clean commit history.",
        ],
        "interview_topics": ["Python", "OOP", "SQL", "Git", "REST APIs"],
    },
    {
        "role": "Python Developer Trainee",
        "required_skills": ["Python", "SQL", "Git and GitHub", "HTML", "CSS"],
        "preferred_skills": ["Flask", "FastAPI", "JavaScript", "SQLite", "REST APIs"],
        "recommended_learning": [
            "Strengthen problem-solving fundamentals (loops, dicts, sets, functions).",
            "Explain your internship and project code line-by-line without notes.",
            "Build confidence in debugging tracebacks and reading documentation.",
        ],
        "portfolio_improvements": [
            "Record a short 2-minute walkthrough or add live screenshots of CareerTrack & Bookstall World.",
            "Include accurate project descriptions highlighting what YOU built.",
        ],
        "interview_topics": ["Python", "OOP", "SQL", "Flask", "Git"],
    },
    {
        "role": "Junior Backend Developer",
        "required_skills": ["Python", "SQL", "REST APIs", "PostgreSQL", "Git and GitHub"],
        "preferred_skills": ["FastAPI", "Flask", "JWT", "SQLAlchemy", "Alembic", "pytest", "Docker"],
        "recommended_learning": [
            "Deepen PostgreSQL schema design, transactions, constraints, and migrations (Alembic).",
            "Practice authentication security: bcrypt hashing, HttpOnly cookies, CSRF, authorization checks.",
            "Learn basic Dockerfiles and deployment troubleshooting on Linux.",
        ],
        "portfolio_improvements": [
            "Deploy CareerTrack over HTTPS backed by PostgreSQL (not ephemeral SQLite).",
            "Document API endpoints with example curl requests and error codes.",
        ],
        "interview_topics": ["REST APIs", "Database Design", "SQL", "JWT", "FastAPI"],
    },
    {
        "role": "FastAPI Developer",
        "required_skills": ["Python", "FastAPI", "Pydantic", "REST APIs", "SQL", "JWT"],
        "preferred_skills": ["SQLAlchemy", "Alembic", "PostgreSQL", "pytest", "Docker"],
        "recommended_learning": [
            "Master FastAPI dependency injection, lifespan events, and custom exception handlers.",
            "Practice Pydantic v2 validators, response filtering, and nested schemas.",
            "Write integration tests with TestClient and isolated test databases.",
        ],
        "portfolio_improvements": [
            "Showcase FastAPI + SQLAlchemy 2.0 + Alembic + pytest inside CareerTrack.",
            "Add architecture diagram and explain why FastAPI was chosen over Flask.",
        ],
        "interview_topics": ["FastAPI", "REST APIs", "JWT", "Database Design", "Python"],
    },
    {
        "role": "Junior Data Analyst",
        "required_skills": ["Python", "SQL", "Pandas", "NumPy", "Matplotlib"],
        "preferred_skills": ["Excel", "Power BI", "Statistics", "Data Visualization", "PostgreSQL"],
        "recommended_learning": [
            "Practice SQL window functions, CTEs, and aggregation reports.",
            "Complete 2 end-to-end exploratory data analysis notebooks with clear business insights.",
            "Learn spreadsheet pivot tables and one BI tool (Power BI or Tableau).",
        ],
        "portfolio_improvements": [
            "Publish clean notebooks/dashboards with problem statements, cleaning steps, and takeaways.",
            "Add screenshots of charts and key findings to GitHub READMEs.",
        ],
        "interview_topics": ["SQL", "Data Analysis", "Python", "Database Design"],
    },
    {
        "role": "AI/ML Trainee",
        "required_skills": ["Python", "NumPy", "Pandas", "Scikit-learn", "Statistics"],
        "preferred_skills": ["Matplotlib", "SQL", "Machine Learning Basics", "Azure AI Fundamentals", "Git and GitHub"],
        "recommended_learning": [
            "Understand train/validation/test splits, cross-validation, overfitting, and bias-variance.",
            "Practice classification & regression metrics beyond accuracy (precision, recall, F1, RMSE).",
            "Build a clean scikit-learn Pipeline project with proper evaluation notes.",
        ],
        "portfolio_improvements": [
            "Document dataset source, preprocessing decisions, and baseline comparisons.",
            "Avoid claiming production ML experience—frame practice notebooks honestly.",
        ],
        "interview_topics": ["Basic ML", "Data Analysis", "Python", "SQL"],
    },
]

SKILL_ALIASES: dict[str, list[str]] = {
    "Python": ["python", "py"],
    "SQL": ["sql", "structured query language"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3", "bootstrap", "tailwind"],
    "JavaScript": ["javascript", "js", "es6"],
    "PHP": ["php"],
    "FastAPI": ["fastapi", "fast api"],
    "Flask": ["flask"],
    "REST APIs": ["rest api", "rest apis", "restful", "rest"],
    "JWT": ["jwt", "json web token", "json web tokens"],
    "Pydantic": ["pydantic"],
    "SQLAlchemy": ["sqlalchemy", "orm"],
    "Alembic": ["alembic", "migrations", "database migration"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Matplotlib": ["matplotlib"],
    "Scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "SQLite": ["sqlite", "sqlite3"],
    "PostgreSQL": ["postgresql", "postgres", "psql"],
    "MySQL": ["mysql"],
    "Git and GitHub": ["git", "github", "version control"],
    "pytest": ["pytest", "unit testing", "automated testing", "unittest"],
    "Docker": ["docker", "container", "containers"],
    "Linux": ["linux", "bash", "shell"],
    "Statistics": ["statistics", "probability", "statistical"],
    "Data Visualization": ["data visualization", "chart.js", "charts", "dashboard"],
    "Excel": ["excel", "spreadsheet", "pivot table"],
    "Power BI": ["power bi", "powerbi", "tableau"],
    "Django": ["django"],
    "Redis": ["redis"],
    "Machine Learning Basics": ["machine learning", "ml", "classification", "regression"],
    "Azure AI Fundamentals": ["azure ai", "azure"],
}


def safe_json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        data = json.loads(raw)
        return data
    except (ValueError, TypeError):
        return fallback


def parse_profile_dict(user: User, profile: UserProfile) -> dict[str, Any]:
    return {
        "full_name": user.full_name or user.username,
        "username": user.username,
        "email": user.email or "",
        "headline": profile.headline or "",
        "bio": profile.bio or "",
        "location": profile.location or "",
        "phone": profile.phone or "",
        "github_url": profile.github_url or "",
        "linkedin_url": profile.linkedin_url or "",
        "portfolio_url": profile.portfolio_url or "",
        "resume_filename": profile.resume_filename or "",
        "resume_text": profile.resume_text or "",
        "education": safe_json_loads(profile.education_json, []),
        "experience": safe_json_loads(profile.experience_json, []),
        "projects": safe_json_loads(profile.projects_json, []),
        "certifications": safe_json_loads(profile.certifications_json, []),
        "career_preferences": safe_json_loads(profile.career_preferences_json, []),
    }


def _skill_mentioned_in_text(skill_name: str, text_lower: str) -> bool:
    aliases = SKILL_ALIASES.get(skill_name, [skill_name.lower()])
    for alias in aliases:
        pattern = r"(?<![a-z0-9])" + re.escape(alias.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, text_lower):
            return True
    return False


def _projects_blob(projects: list[dict[str, Any]]) -> str:
    parts = []
    for p in projects:
        parts.append(f"{p.get('name', '')} {p.get('tech_stack', '')} {p.get('description', '')}")
    return " ".join(parts).lower()


def compute_completeness(profile_data: dict[str, Any], user_skills_count: int) -> dict[str, Any]:
    """Compute transparent, itemized profile completeness percentage."""
    checks: list[dict[str, Any]] = []

    def add_check(label: str, passed: bool, weight: int, hint: str) -> None:
        checks.append({"label": label, "passed": passed, "weight": weight, "hint": hint})

    projects = profile_data.get("projects", [])
    education = profile_data.get("education", [])
    experience = profile_data.get("experience", [])
    certs = profile_data.get("certifications", [])
    prefs = profile_data.get("career_preferences", [])

    add_check("Full name & headline", bool(profile_data.get("full_name") and profile_data.get("headline")), 10, "Add a concise headline targeting Python/Backend/Data roles.")
    add_check("Summary bio", len((profile_data.get("bio") or "").strip()) >= 40, 8, "Write a 2–3 sentence summary of your focus and goals.")
    add_check("Location", bool(profile_data.get("location")), 5, "Specify your city/state so location preferences are clear.")
    add_check("GitHub profile URL", bool(profile_data.get("github_url")), 8, "Add your GitHub URL so recruiters can inspect your code.")
    add_check("LinkedIn profile URL", bool(profile_data.get("linkedin_url")), 6, "Add your LinkedIn URL for recruiter verification.")
    add_check("Education details", len(education) > 0, 10, "Add your degree, college, graduation year, and CGPA.")
    add_check("Experience / internship", len(experience) > 0, 10, "Add internships, training, or accurate academic experience.")
    add_check("Projects added (at least 2)", len(projects) >= 2, 10, "List your key portfolio projects with tech stack.")

    missing_proj_desc = [
        p.get("name", "Untitled")
        for p in projects
        if len((p.get("description") or "").strip()) < 30 or "add specific" in (p.get("description") or "").lower()
    ]
    add_check(
        "Complete project descriptions",
        len(projects) > 0 and len(missing_proj_desc) == 0,
        8,
        f"Expand descriptions for: {', '.join(missing_proj_desc[:3])}" if missing_proj_desc else "Add concrete project descriptions explaining features built.",
    )

    missing_proj_links = [
        p.get("name", "Untitled") for p in projects if not (p.get("github_url") or "").strip()
    ]
    add_check(
        "Project GitHub links",
        len(projects) > 0 and len(missing_proj_links) == 0,
        8,
        f"Add GitHub repo URLs for: {', '.join(missing_proj_links[:3])}" if missing_proj_links else "Attach GitHub links to your projects.",
    )

    add_check("Skills added (5+)", user_skills_count >= 5, 7, "Add and self-assess your technical skills.")
    add_check("Certifications", len(certs) > 0, 4, "Add relevant verified certifications.")
    add_check("Career role preferences", len(prefs) > 0, 3, "Select target roles you are actively pursuing.")
    add_check("Resume text or file uploaded", bool(profile_data.get("resume_text") or profile_data.get("resume_filename")), 3, "Upload or paste your latest resume in Profile or Matcher.")

    total_weight = sum(c["weight"] for c in checks)
    earned_weight = sum(c["weight"] for c in checks if c["passed"])
    score = round((earned_weight / total_weight) * 100) if total_weight else 0

    missing_items = [c for c in checks if not c["passed"]]
    return {
        "percentage": score,
        "earned_weight": earned_weight,
        "total_weight": total_weight,
        "checks": checks,
        "missing_items": missing_items,
        "missing_project_descriptions": missing_proj_desc,
        "missing_project_links": missing_proj_links,
        "has_resume": bool(profile_data.get("resume_text") or profile_data.get("resume_filename")),
    }


def analyze_profile_intelligence(db: Session, user: User, profile: UserProfile) -> dict[str, Any]:
    """Run complete, transparent profile intelligence analysis."""
    profile_data = parse_profile_dict(user, profile)
    user_skill_rows = (
        db.query(UserSkill)
        .filter(UserSkill.user_id == user.id)
        .all()
    )
    skills_map: dict[str, dict[str, Any]] = {}
    proj_blob = _projects_blob(profile_data["projects"])

    confirmed_skills: list[str] = []
    project_evidence_skills: list[str] = []
    verification_needed_skills: list[str] = []

    for us in user_skill_rows:
        name = us.skill.name
        has_project_evidence = bool(us.evidence_projects) or _skill_mentioned_in_text(name, proj_blob)
        skills_map[name] = {
            "id": us.id,
            "name": name,
            "category": us.skill.category,
            "self_level": us.self_level,
            "target_level": us.target_level,
            "user_confirmed": us.user_confirmed,
            "has_project_evidence": has_project_evidence,
            "evidence_projects": us.evidence_projects or "",
            "needs_verification": us.needs_verification or not has_project_evidence,
        }
        if us.user_confirmed:
            confirmed_skills.append(name)
        if has_project_evidence:
            project_evidence_skills.append(name)
        if us.needs_verification or not has_project_evidence:
            verification_needed_skills.append(name)

    completeness = compute_completeness(profile_data, len(user_skill_rows))

    # Interview practice signal from DB (isolated per user)
    practiced_q = (
        db.query(UserQuestionProgress)
        .filter(
            UserQuestionProgress.user_id == user.id,
            UserQuestionProgress.is_practiced.is_(True),
        )
        .count()
    )
    total_q = db.query(InterviewQuestion).count()
    apps_count = db.query(Application).filter(Application.user_id == user.id).count()

    # 9-category Career Readiness Evaluation
    def eval_category(name: str, target_skills: list[str], extra_note: str = "") -> dict[str, Any]:
        present = [s for s in target_skills if s in skills_map]
        evidenced = [s for s in present if skills_map[s]["has_project_evidence"]]
        unverified = [s for s in present if skills_map[s]["needs_verification"]]
        missing = [s for s in target_skills if s not in skills_map]

        if not target_skills:
            return {"category": name, "score": 0, "status": "Needs Evidence", "confirmed": [], "evidenced": [], "unverified": [], "missing": [], "note": extra_note}

        # Weight: project-evidenced skill = 1.0 * (level/5), confirmed-only = 0.65 * (level/5)
        raw = 0.0
        for s in present:
            lvl_factor = min(1.0, max(0.3, skills_map[s]["self_level"] / 5.0))
            evidence_weight = 1.0 if skills_map[s]["has_project_evidence"] else 0.65
            raw += lvl_factor * evidence_weight
        score = min(100, round((raw / len(target_skills)) * 100))

        if score >= 70:
            status_label = "Solid Foundation"
        elif score >= 45:
            status_label = "Developing"
        elif present:
            status_label = "Needs Verification"
        else:
            status_label = "Gap Identified"

        return {
            "category": name,
            "score": score,
            "status": status_label,
            "confirmed": present,
            "evidenced": evidenced,
            "unverified": unverified,
            "missing": missing,
            "note": extra_note or f"{len(evidenced)}/{len(target_skills)} backed by project evidence.",
        }

    projects = profile_data["projects"]
    projects_with_links = sum(1 for p in projects if (p.get("github_url") or "").strip())
    projects_with_desc = sum(
        1 for p in projects
        if len((p.get("description") or "").strip()) >= 30 and "add specific" not in (p.get("description") or "").lower()
    )
    proj_quality_score = 0
    if projects:
        proj_quality_score = round(
            (min(1.0, len(projects) / 3) * 40)
            + ((projects_with_desc / len(projects)) * 35)
            + ((projects_with_links / len(projects)) * 25)
        )

    interview_score = min(100, round(((practiced_q / max(total_q, 1)) * 75) + (min(apps_count, 5) / 5) * 25))

    career_readiness = [
        eval_category("Python fundamentals", ["Python"], "Core syntax, OOP, exceptions, and problem solving."),
        eval_category("Backend development", ["Python", "FastAPI", "Flask", "SQLAlchemy"], "Web frameworks, routing, and service architecture."),
        eval_category("API development", ["REST APIs", "FastAPI", "Pydantic", "JWT"], "Validation, auth flows, status codes, and API design."),
        eval_category("SQL and databases", ["SQL", "SQLite", "PostgreSQL", "MySQL"], "JOINs, aggregations, indexing, and schema design."),
        eval_category("Git and GitHub", ["Git and GitHub", "pytest"], "Version control discipline and automated testing."),
        eval_category("Data analysis", ["Pandas", "NumPy", "Matplotlib", "Statistics"], "Cleaning, exploration, and visual storytelling."),
        eval_category("Machine learning fundamentals", ["Scikit-learn", "Machine Learning Basics", "Azure AI Fundamentals"], "Introductory modeling and evaluation concepts."),
        {
            "category": "Project quality",
            "score": proj_quality_score,
            "status": "Solid Foundation" if proj_quality_score >= 70 else ("Developing" if proj_quality_score >= 45 else "Needs Work"),
            "confirmed": [p.get("name", "Project") for p in projects],
            "evidenced": [p.get("name", "Project") for p in projects if (p.get("github_url") or "").strip()],
            "unverified": [p.get("name", "Project") for p in projects if not (p.get("github_url") or "").strip()],
            "missing": [] if projects_with_links == len(projects) and projects else ["GitHub repo links"],
            "note": f"{projects_with_desc}/{len(projects)} with detailed descriptions; {projects_with_links}/{len(projects)} with GitHub links.",
        },
        {
            "category": "Interview readiness",
            "score": interview_score,
            "status": "Solid Foundation" if interview_score >= 70 else ("Developing" if interview_score >= 35 else "Needs Practice"),
            "confirmed": [f"{practiced_q}/{total_q} bank questions practiced"],
            "evidenced": [],
            "unverified": [],
            "missing": [] if practiced_q >= 10 else ["Practice core Python, SQL, FastAPI & JWT questions"],
            "note": f"Tracked across {practiced_q} practiced questions and {apps_count} logged applications.",
        },
    ]

    # Role suitability analysis for all 6 target roles
    user_skill_names_lower = {k.lower(): k for k in skills_map}
    role_suitability = []
    for bp in ROLE_BLUEPRINTS:
        req = bp["required_skills"]
        pref = bp["preferred_skills"]
        matched_req = [s for s in req if s.lower() in user_skill_names_lower]
        matched_pref = [s for s in pref if s.lower() in user_skill_names_lower]
        missing_req = [s for s in req if s.lower() not in user_skill_names_lower]
        missing_pref = [s for s in pref if s.lower() not in user_skill_names_lower]

        all_target_lower = {s.lower() for s in req + pref}
        relevant_projects = []
        for p in projects:
            text_p = f"{p.get('name', '')} {p.get('tech_stack', '')} {p.get('description', '')}".lower()
            hits = [s for s in req + pref if _skill_mentioned_in_text(s, text_p)]
            if hits:
                relevant_projects.append({"name": p.get("name", "Project"), "matched_tech": hits})

        req_ratio = len(matched_req) / len(req) if req else 0
        pref_ratio = len(matched_pref) / len(pref) if pref else 0
        fit_score = round((req_ratio * 75) + (pref_ratio * 25))

        role_suitability.append(
            {
                "role": bp["role"],
                "fit_score": fit_score,
                "matching_skills": matched_req + matched_pref,
                "missing_skills": missing_req + [f"{s} (preferred)" for s in missing_pref[:3]],
                "missing_required": missing_req,
                "relevant_projects": relevant_projects,
                "recommended_learning": bp["recommended_learning"],
                "portfolio_improvements": bp["portfolio_improvements"],
                "interview_topics": bp["interview_topics"],
                "note": "Calculated transparently as 75% required-skill overlap + 25% preferred-skill overlap. Does not guarantee hiring outcomes.",
            }
        )

    role_suitability.sort(key=lambda r: r["fit_score"], reverse=True)

    # Prioritized actionable recommendations
    recommendations: list[dict[str, str]] = []
    if not profile_data.get("github_url") or completeness["missing_project_links"]:
        proj_names = [p.get("name", "") for p in projects if p.get("name")][:3]
        proj_hint = f" ({', '.join(proj_names)})" if proj_names else ""
        recommendations.append(
            {
                "priority": "High",
                "title": "Attach GitHub links to profile and projects",
                "action": f"Add your GitHub profile URL and repository links for your portfolio projects{proj_hint} so recruiters can verify code.",
            }
        )
    if "pytest" not in skills_map:
        recommendations.append(
            {
                "priority": "High",
                "title": "Strengthen automated API testing with pytest",
                "action": "Practice writing pytest fixtures and FastAPI TestClient suites covering auth, CRUD, validation errors, and cross-user isolation.",
            }
        )
    if "Alembic" not in skills_map or "PostgreSQL" in verification_needed_skills:
        recommendations.append(
            {
                "priority": "High",
                "title": "Verify PostgreSQL & Alembic migration skills",
                "action": "Run CareerTrack locally against PostgreSQL (or Neon) and walk through creating and applying an Alembic migration without resetting the database.",
            }
        )
    if completeness["missing_project_descriptions"]:
        recommendations.append(
            {
                "priority": "Medium",
                "title": "Complete specific project descriptions",
                "action": f"Replace placeholder summaries with concrete features you built for: {', '.join(completeness['missing_project_descriptions'][:3])}.",
            }
        )
    if not completeness["has_resume"]:
        recommendations.append(
            {
                "priority": "Medium",
                "title": "Upload or paste your resume text",
                "action": "Store a baseline resume inside Profile Intelligence so the Resume & Job Matcher can run faster comparisons.",
            }
        )
    if practiced_q < 8:
        recommendations.append(
            {
                "priority": "Medium",
                "title": "Practice explaining FastAPI architecture & SQL JOINs",
                "action": "Use the Interview Prep question bank to rehearse Python, SQL aggregations/JOINs, REST status codes, and JWT security aloud.",
            }
        )
    if any("Softwingz" in (e.get("company") or "") for e in profile_data.get("experience", [])):
        exp_desc = " ".join(e.get("description", "") for e in profile_data["experience"]).lower()
        if "edit this field" in exp_desc or len(exp_desc.strip()) < 40:
            recommendations.append(
                {
                    "priority": "High",
                    "title": "Document accurate Softwingz Infotech internship details",
                    "action": "Update your internship entry with the exact modules, scripts, or API tasks you personally worked on — without exaggerating production impact.",
                }
            )
    if "Docker" not in skills_map:
        recommendations.append(
            {
                "priority": "Low",
                "title": "Learn basic containerization with Docker",
                "action": "Create a simple Dockerfile for FastAPI to understand reproducible Python deployments.",
            }
        )
    recommendations.append(
        {
            "priority": "Low",
            "title": "Prepare live 3-minute project demonstrations",
            "action": "Rehearse walking through CareerTrack from login -> creating an application -> status history -> analytics -> resume matcher.",
        }
    )

    priority_order = {"High": 0, "Medium": 1, "Low": 2}
    recommendations.sort(key=lambda r: priority_order.get(r["priority"], 3))

    return {
        "profile": profile_data,
        "completeness": completeness,
        "career_readiness": career_readiness,
        "skill_evidence_summary": {
            "user_confirmed": sorted(confirmed_skills),
            "project_evidence": sorted(project_evidence_skills),
            "needs_verification": sorted(verification_needed_skills),
            "total_skills": len(user_skill_rows),
        },
        "skills": sorted(skills_map.values(), key=lambda s: (s["category"], s["name"])),
        "role_suitability": role_suitability,
        "recommendations": recommendations,
    }


def compute_skills_gap(db: Session, user: User, target_role: str | None = None) -> dict[str, Any]:
    """Compare user skills against target roles and saved job descriptions."""
    user_skills = {
        us.skill.name: {
            "self_level": us.self_level,
            "target_level": us.target_level,
            "needs_verification": us.needs_verification,
            "category": us.skill.category,
        }
        for us in db.query(UserSkill).filter(UserSkill.user_id == user.id).all()
    }

    # Scan saved job descriptions owned by the user for skill frequency
    apps_with_jd = (
        db.query(Application)
        .filter(
            Application.user_id == user.id,
            Application.job_description.isnot(None),
            Application.job_description != "",
        )
        .all()
    )
    jd_counts: Counter[str] = Counter()
    for app in apps_with_jd:
        jd_lower = (app.job_description or "").lower()
        for skill_name in SKILL_ALIASES:
            if _skill_mentioned_in_text(skill_name, jd_lower):
                jd_counts[skill_name] += 1

    # Select blueprint
    selected_bp = next(
        (b for b in ROLE_BLUEPRINTS if b["role"].lower() == (target_role or "").strip().lower()),
        ROLE_BLUEPRINTS[2],  # Default: Junior Backend Developer
    )

    gaps: list[dict[str, Any]] = []
    seen: set[str] = set()
    for skill_name in selected_bp["required_skills"] + selected_bp["preferred_skills"]:
        seen.add(skill_name)
        is_req = skill_name in selected_bp["required_skills"]
        existing = user_skills.get(skill_name)
        jd_freq = jd_counts.get(skill_name, 0)
        if existing is None:
            gaps.append(
                {
                    "skill_name": skill_name,
                    "status": "Missing",
                    "priority": "High" if (is_req or jd_freq >= 2) else "Medium",
                    "current_level": 0,
                    "target_level": 4 if is_req else 3,
                    "jd_mentions": jd_freq,
                    "source": "Required by target role" if is_req else "Preferred by target role",
                }
            )
        elif existing["self_level"] < existing["target_level"] or existing["needs_verification"]:
            gaps.append(
                {
                    "skill_name": skill_name,
                    "status": "Needs Depth" if existing["self_level"] < existing["target_level"] else "Needs Verification",
                    "priority": "Medium" if is_req else "Low",
                    "current_level": existing["self_level"],
                    "target_level": existing["target_level"],
                    "jd_mentions": jd_freq,
                    "source": "Self-assessed below target" if existing["self_level"] < existing["target_level"] else "Needs project verification",
                }
            )

    # Include skills appearing frequently in saved JDs even outside blueprint
    for skill_name, count in jd_counts.most_common(10):
        if skill_name in seen:
            continue
        if skill_name not in user_skills:
            gaps.append(
                {
                    "skill_name": skill_name,
                    "status": "Missing (from saved JDs)",
                    "priority": "High" if count >= 2 else "Medium",
                    "current_level": 0,
                    "target_level": 3,
                    "jd_mentions": count,
                    "source": f"Appears in {count} saved job description(s)",
                }
            )

    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    gaps.sort(key=lambda g: (priority_rank.get(g["priority"], 3), -g["jd_mentions"]))

    tasks = (
        db.query(LearningTask)
        .filter(LearningTask.user_id == user.id)
        .order_by(LearningTask.status.asc(), LearningTask.created_at.desc())
        .all()
    )
    done_tasks = sum(1 for t in tasks if t.status == "done")
    progress_pct = round((done_tasks / len(tasks)) * 100) if tasks else 0

    return {
        "target_role": selected_bp["role"],
        "available_roles": [b["role"] for b in ROLE_BLUEPRINTS],
        "saved_jds_analyzed": len(apps_with_jd),
        "jd_skill_demand": [{"skill": k, "mentions": v} for k, v in jd_counts.most_common(12)],
        "gaps": gaps,
        "learning_progress": {
            "total": len(tasks),
            "done": done_tasks,
            "in_progress": sum(1 for t in tasks if t.status == "in_progress"),
            "todo": sum(1 for t in tasks if t.status == "todo"),
            "percentage": progress_pct,
        },
        "tasks": [
            {
                "id": t.id,
                "skill_name": t.skill_name,
                "current_level": t.current_level,
                "target_level": t.target_level,
                "priority": t.priority,
                "resource_url": t.resource_url,
                "practice_task": t.practice_task,
                "status": t.status,
                "due_date": t.due_date.isoformat() if t.due_date else None,
            }
            for t in tasks
        ],
    }
