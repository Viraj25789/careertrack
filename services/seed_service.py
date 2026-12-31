"""Safe reference data seeding (skills catalog, interview bank, optional Viraj starter profile)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from models import InterviewQuestion, Skill, User, UserProfile, UserSkill

CANONICAL_SKILLS: list[tuple[str, str, str]] = [
    ("Python", "Programming", "Core Python syntax, data structures, functions, exceptions, and modules"),
    ("SQL", "Databases", "Queries, JOINs, GROUP BY, subqueries, and relational design"),
    ("HTML", "Frontend", "Semantic HTML5 markup and forms"),
    ("CSS", "Frontend", "Layouts, Flexbox, Grid, responsive design"),
    ("JavaScript", "Frontend", "DOM manipulation, fetch API, ES6 basics"),
    ("PHP", "Backend", "Server-side scripting and web forms"),
    ("FastAPI", "Backend", "Async Python APIs, dependency injection, OpenAPI docs"),
    ("Flask", "Backend", "Lightweight Python web framework, blueprints, Jinja2"),
    ("REST APIs", "Backend", "HTTP methods, status codes, stateless endpoints, pagination"),
    ("JWT", "Security", "JSON Web Tokens, signing, expiry, Bearer authentication"),
    ("Pydantic", "Backend", "Data validation, serialization, and schema definitions"),
    ("SQLAlchemy", "Databases", "ORM models, relationships, migrations, and query building"),
    ("Alembic", "Databases", "Database schema versioning and migration scripts"),
    ("Pandas", "Data", "DataFrames, cleaning, grouping, and exploratory analysis"),
    ("NumPy", "Data", "Numerical arrays and vectorized computation"),
    ("Matplotlib", "Data", "Charts and data visualization in Python"),
    ("Scikit-learn", "AI/ML", "Basic supervised/unsupervised ML pipelines and evaluation"),
    ("SQLite", "Databases", "Embedded relational database for local development"),
    ("PostgreSQL", "Databases", "Production relational database with indexing and transactions"),
    ("MySQL", "Databases", "Relational database management system"),
    ("Git and GitHub", "Tools", "Version control, branching, pull requests, and collaboration"),
    ("pytest", "Testing", "Automated unit, integration, and API testing"),
    ("Docker", "DevOps", "Containerizing Python services for reproducible deployments"),
    ("Linux", "Tools", "Command line basics, logs, processes, and deployment"),
    ("Statistics", "Data", "Descriptive statistics, probability, and hypothesis basics"),
    ("Data Visualization", "Data", "Presenting trends with charts and dashboards"),
    ("Excel", "Data", "Spreadsheets, pivot tables, and quick analysis"),
    ("Power BI", "Data", "Business intelligence dashboards"),
    ("Django", "Backend", "Batteries-included Python web framework"),
    ("Redis", "Databases", "Caching and background queue backend"),
    ("Machine Learning Basics", "AI/ML", "Train/test split, overfitting, classification & regression"),
    ("Azure AI Fundamentals", "AI/ML", "Foundational AI concepts and cloud AI services"),
]

# Built-in beginner-friendly interview question bank across all requested topics
INTERVIEW_QUESTION_BANK: list[dict[str, str]] = [
    # Python
    {
        "topic": "Python",
        "difficulty": "Beginner",
        "question": "What is the difference between a list, a tuple, a set, and a dictionary in Python?",
        "answer": "Lists are ordered and mutable; tuples are ordered and immutable; sets are unordered collections of unique elements; dictionaries store key-value pairs with fast O(1) average key lookup.",
        "example": "nums = [1, 2, 2]  # list\npoint = (10, 20)  # tuple\nunique = {1, 2}   # set\nuser = {'name': 'Viraj'}  # dict",
    },
    {
        "topic": "Python",
        "difficulty": "Intermediate",
        "question": "What are list comprehensions and generator expressions, and when should you use each?",
        "answer": "List comprehensions build the entire list in memory immediately, while generator expressions yield items lazily one at a time. Use generators for large datasets to save memory.",
        "example": "squares = [x * x for x in range(5)]\ngen_squares = (x * x for x in range(1_000_000))",
    },
    {
        "topic": "Python",
        "difficulty": "Intermediate",
        "question": "Explain how Python decorators work.",
        "answer": "A decorator is a function that takes another function, wraps it with extra behavior (like logging, auth checks, or timing), and returns the wrapped function without modifying the original source.",
        "example": "def log_call(fn):\n    def wrapper(*args, **kwargs):\n        print('Calling', fn.__name__)\n        return fn(*args, **kwargs)\n    return wrapper",
    },
    {
        "topic": "Python",
        "difficulty": "Beginner",
        "question": "What is the difference between '==' and 'is' in Python?",
        "answer": "'==' checks value equality (do two objects contain equal data?), while 'is' checks identity (do both variables point to the exact same object in memory?). Always use 'is None' for None checks.",
        "example": "a = [1, 2]; b = [1, 2]\na == b  # True\na is b  # False",
    },
    # OOP
    {
        "topic": "OOP",
        "difficulty": "Beginner",
        "question": "What are the four pillars of Object-Oriented Programming?",
        "answer": "Encapsulation (bundling data and methods with controlled access), Abstraction (hiding internal complexity behind simple interfaces), Inheritance (reusing/extending parent class behavior), and Polymorphism (same method name behaving differently across classes).",
        "example": "class Animal:\n    def speak(self): pass\nclass Dog(Animal):\n    def speak(self): return 'Bark'",
    },
    {
        "topic": "OOP",
        "difficulty": "Intermediate",
        "question": "What is the difference between @staticmethod, @classmethod, and instance methods?",
        "answer": "Instance methods receive `self` and operate on object state. `@classmethod` receives `cls` and works with the class itself (e.g., alternative constructors). `@staticmethod` takes neither and is just a namespaced helper function.",
        "example": "class User:\n    @classmethod\n    def from_email(cls, email): return cls(email.split('@')[0])",
    },
    # SQL
    {
        "topic": "SQL",
        "difficulty": "Beginner",
        "question": "Explain INNER JOIN vs LEFT JOIN with a simple example.",
        "answer": "INNER JOIN returns only rows that match in both tables. LEFT JOIN returns all rows from the left table and matching rows from the right table (filling NULL where there is no match).",
        "example": "SELECT u.username, COUNT(a.id) AS app_count\nFROM users u\nLEFT JOIN applications a ON u.id = a.user_id\nGROUP BY u.id, u.username;",
    },
    {
        "topic": "SQL",
        "difficulty": "Intermediate",
        "question": "What is the difference between WHERE and HAVING?",
        "answer": "WHERE filters individual rows before grouping takes place. HAVING filters aggregated groups after GROUP BY has run.",
        "example": "SELECT status, COUNT(*) FROM applications\nWHERE applied_date >= '2026-01-01'\nGROUP BY status\nHAVING COUNT(*) >= 3;",
    },
    {
        "topic": "SQL",
        "difficulty": "Intermediate",
        "question": "Why are database indexes important and what is their trade-off?",
        "answer": "Indexes speed up SELECT/WHERE/JOIN/ORDER BY queries using structures like B-Trees, avoiding full table scans. The trade-off is extra disk space and slightly slower INSERT/UPDATE/DELETE operations because indexes must be maintained.",
        "example": "CREATE INDEX ix_applications_user_status ON applications (user_id, status);",
    },
    # FastAPI
    {
        "topic": "FastAPI",
        "difficulty": "Beginner",
        "question": "Why would you choose FastAPI over Flask for building REST APIs?",
        "answer": "FastAPI provides automatic request/response validation via Pydantic, interactive OpenAPI/Swagger documentation out of the box, native async/await support, dependency injection (`Depends`), and strong Python type-hint ergonomics.",
        "example": "@app.get('/items/{item_id}', response_model=ItemOut)\ndef read_item(item_id: int, db: Session = Depends(get_db)): ...",
    },
    {
        "topic": "FastAPI",
        "difficulty": "Intermediate",
        "question": "How does Dependency Injection (`Depends`) work in FastAPI?",
        "answer": "FastAPI resolves functions declared via `Depends(...)` before executing a route handler and passes the returned value in. Generator dependencies (using `yield`) clean up resources like SQLAlchemy DB sessions after the response finishes.",
        "example": "def get_db():\n    db = SessionLocal()\n    try: yield db\n    finally: db.close()",
    },
    {
        "topic": "FastAPI",
        "difficulty": "Intermediate",
        "question": "How do Pydantic models improve API reliability?",
        "answer": "Pydantic validates incoming JSON types, constraints, and custom rules before your handler runs—automatically returning structured 422 errors for invalid payloads—and filters outgoing response fields so secrets like password hashes are never leaked.",
        "example": "class UserOut(BaseModel):\n    model_config = ConfigDict(from_attributes=True)\n    id: int\n    username: str",
    },
    # Flask
    {
        "topic": "Flask",
        "difficulty": "Beginner",
        "question": "What are Flask Blueprints and why are they useful?",
        "answer": "Blueprints let you organize routes, templates, and static files into modular components (like auth, orders, or admin) instead of dumping every route into a single `app.py` file.",
        "example": "auth_bp = Blueprint('auth', __name__, url_prefix='/auth')\napp.register_blueprint(auth_bp)",
    },
    {
        "topic": "Flask",
        "difficulty": "Beginner",
        "question": "What is the purpose of Jinja2 template inheritance in Flask/FastAPI?",
        "answer": "Template inheritance lets you define one base layout (`base.html`) containing the navbar, sidebar, and CSS/JS imports, while child pages extend it and fill only specific `{% block %}` sections.",
        "example": "{% extends 'base.html' %}\n{% block content %}<h1>Dashboard</h1>{% endblock %}",
    },
    # REST APIs
    {
        "topic": "REST APIs",
        "difficulty": "Beginner",
        "question": "What do HTTP status codes 200, 201, 204, 400, 401, 403, 404, 422, and 500 mean?",
        "answer": "200 OK, 201 Created, 204 No Content (delete succeeded), 400 Bad Request, 401 Unauthorized (not logged in/bad token), 403 Forbidden (logged in but not allowed), 404 Not Found, 422 Validation Error, 500 Internal Server Error.",
        "example": "POST /applications -> 201 Created\nDELETE /applications/5 -> 204 No Content",
    },
    {
        "topic": "REST APIs",
        "difficulty": "Intermediate",
        "question": "What is the difference between PUT and PATCH?",
        "answer": "PUT typically replaces a resource representation (or updates defined fields idempotently). PATCH applies a partial update containing only the fields that need to change.",
        "example": "PATCH /applications/1  {'status': 'interview'}",
    },
    # JWT
    {
        "topic": "JWT",
        "difficulty": "Beginner",
        "question": "What are the three parts of a JWT?",
        "answer": "Header (algorithm & token type), Payload (claims like user ID `sub`, issued-at `iat`, expiry `exp`), and Signature (cryptographic HMAC/RSA signature proving the token was not tampered with). Note: the payload is Base64URL encoded, NOT encrypted.",
        "example": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.<signature>",
    },
    {
        "topic": "JWT",
        "difficulty": "Intermediate",
        "question": "Why should browser apps store session tokens in HttpOnly cookies rather than localStorage?",
        "answer": "JavaScript cannot read `HttpOnly` cookies, which protects tokens from theft during an XSS attack. When using cookies, pair them with `SameSite`, `Secure` (HTTPS), and CSRF tokens for state-changing requests.",
        "example": "response.set_cookie('session', token, httponly=True, secure=True, samesite='lax')",
    },
    # Database Design
    {
        "topic": "Database Design",
        "difficulty": "Beginner",
        "question": "What is normalization (1NF, 2NF, 3NF) and why do we normalize databases?",
        "answer": "Normalization organizes tables to reduce redundant data and prevent update/insert/delete anomalies. 1NF keeps atomic values, 2NF removes partial dependencies on composite keys, and 3NF removes transitive dependencies between non-key columns.",
        "example": "Separate `companies` and `applications` tables linked by `company_id` FK.",
    },
    {
        "topic": "Database Design",
        "difficulty": "Intermediate",
        "question": "What does `ON DELETE CASCADE` mean on a foreign key?",
        "answer": "When a parent row (e.g., a User) is deleted, the database automatically deletes dependent child rows (e.g., that user's Applications, Interviews, and Reminders) so no orphan rows remain.",
        "example": "ForeignKey('users.id', ondelete='CASCADE')",
    },
    # Git
    {
        "topic": "Git",
        "difficulty": "Beginner",
        "question": "What is the difference between `git merge` and `git rebase`?",
        "answer": "`git merge` joins two branches by creating a merge commit, preserving full branching history. `git rebase` replays commits onto another base branch for a linear history (never rebase shared branches others depend on).",
        "example": "git checkout feature && git rebase main",
    },
    {
        "topic": "Git",
        "difficulty": "Beginner",
        "question": "What should NEVER be committed to a Git repository?",
        "answer": "Secrets and credentials (`.env` files, API keys, database passwords, private keys), local SQLite DBs with real user data, virtual environments (`.venv`), and build caches (`__pycache__`). Always provide a `.env.example` with placeholders.",
        "example": ".gitignore: .env, *.db, .venv/, __pycache__/",
    },
    # Data Analysis
    {
        "topic": "Data Analysis",
        "difficulty": "Beginner",
        "question": "How do you handle missing values in a Pandas DataFrame?",
        "answer": "Inspect with `df.isna().sum()`. Depending on context and bias risk: drop rows/columns with `dropna()`, impute numeric values with median/mean, impute categorical values with mode or 'Unknown', or forward-fill time series.",
        "example": "df['salary'] = df['salary'].fillna(df['salary'].median())",
    },
    {
        "topic": "Data Analysis",
        "difficulty": "Intermediate",
        "question": "What is the difference between `loc` and `iloc` in Pandas?",
        "answer": "`loc` selects rows and columns by label/name (and slices include the end label). `iloc` selects by integer position (and slices exclude the end index).",
        "example": "df.loc[0:2, ['company', 'role']]\ndf.iloc[0:2, 0:2]",
    },
    # Basic ML
    {
        "topic": "Basic ML",
        "difficulty": "Beginner",
        "question": "What is overfitting and how can you reduce it?",
        "answer": "Overfitting happens when a model memorizes training noise and performs poorly on unseen test data. Reduce it using train/validation splits, cross-validation, simpler models, regularization, more data, or feature selection.",
        "example": "X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)",
    },
    {
        "topic": "Basic ML",
        "difficulty": "Beginner",
        "question": "Why is accuracy alone sometimes misleading for classification?",
        "answer": "On imbalanced datasets (e.g., 95% negative, 5% positive), predicting all negatives gives 95% accuracy but catches 0 positives. Precision, recall, F1-score, and confusion matrices give a much clearer picture.",
        "example": "from sklearn.metrics import classification_report",
    },
]

# Viraj Parmar's editable starter profile (strictly faithful to user prompt — no invented achievements!)
VIRAJ_STARTER_PROFILE: dict[str, Any] = {
    "full_name": "Viraj Parmar",
    "headline": "Computer Engineering Graduate | Aspiring Python & Backend Developer",
    "bio": (
        "Computer Engineering graduate (B.E., GTU, 2022–2026) based in Bhavnagar, Gujarat, India. "
        "Focused on entry-level Python Developer, Backend Developer, Junior Software Developer, "
        "Data Analyst, and AI/ML Trainee opportunities."
    ),
    "location": "Bhavnagar, Gujarat, India",
    "phone": "",
    "github_url": "",
    "linkedin_url": "",
    "portfolio_url": "",
    "career_preferences": [
        "Python Developer",
        "Backend Developer",
        "Junior Software Developer",
        "Data Analyst",
        "AI/ML Developer Trainee",
    ],
    "education": [
        {
            "degree": "B.E. Computer Engineering",
            "institution": "Gyanmanjari Institute of Technology, Bhavnagar",
            "university": "Gujarat Technological University (GTU)",
            "years": "2022–2026",
            "score": "CGPA: 8.22",
        }
    ],
    "experience": [
        {
            "role": "Python Developer Intern",
            "company": "Softwingz Infotech",
            "duration": "January 2026 – April 2026",
            "description": "Edit this field to accurately describe your tasks, code written, and learnings during the internship.",
        }
    ],
    "projects": [
        {
            "name": "Job Application Tracker API",
            "tech_stack": "FastAPI, SQLite, JWT, Pydantic",
            "description": "REST API for tracking job applications with JWT authentication, per-user isolation, filtering, and status statistics (upgraded into CareerTrack).",
            "github_url": "",
        },
        {
            "name": "Bookstall World",
            "tech_stack": "Flask, PostgreSQL, Bootstrap",
            "description": "Web application for a bookstall platform built with Flask, PostgreSQL, and Bootstrap. Add specific features and your GitHub link.",
            "github_url": "",
        },
        {
            "name": "FinFlow",
            "tech_stack": "Flask, SQLite, Chart.js",
            "description": "Personal finance tracking web app built with Flask, SQLite, and Chart.js visualizations. Add your GitHub link and key modules.",
            "github_url": "",
        },
        {
            "name": "CineMagic",
            "tech_stack": "PHP, HTML, CSS",
            "description": "Web project built with PHP, HTML, and CSS. Add specific features and your repository URL.",
            "github_url": "",
        },
        {
            "name": "Store Analytics and AI/ML Practice Projects",
            "tech_stack": "Python, Pandas, NumPy, Matplotlib, Scikit-learn",
            "description": "Practice projects exploring store sales analysis, visualizations, and introductory ML workflows. Add concrete metrics or notebooks.",
            "github_url": "",
        },
    ],
    "certifications": [
        {"title": "Python", "issuer": "LMT", "year": ""},
        {"title": "Web Development", "issuer": "Simplilearn", "year": ""},
        {"title": "Azure AI Fundamentals", "issuer": "Microsoft Learn", "year": ""},
    ],
    "skills": [
        # (name, category, self_level, target_level, evidence_projects, needs_verification)
        ("Python", "Programming", 3, 5, "Job Application Tracker API, Bookstall World, FinFlow, Store Analytics", False),
        ("SQL", "Databases", 3, 4, "Job Application Tracker API, Bookstall World, FinFlow", False),
        ("HTML", "Frontend", 3, 4, "Bookstall World, FinFlow, CineMagic", False),
        ("CSS", "Frontend", 3, 4, "Bookstall World, FinFlow, CineMagic", False),
        ("JavaScript", "Frontend", 2, 4, "FinFlow (Chart.js)", True),
        ("PHP", "Backend", 2, 3, "CineMagic", True),
        ("FastAPI", "Backend", 3, 5, "Job Application Tracker API / CareerTrack", False),
        ("Flask", "Backend", 3, 4, "Bookstall World, FinFlow", False),
        ("REST APIs", "Backend", 3, 5, "Job Application Tracker API / CareerTrack", False),
        ("JWT", "Security", 3, 4, "Job Application Tracker API / CareerTrack", False),
        ("Pydantic", "Backend", 3, 4, "Job Application Tracker API / CareerTrack", False),
        ("Pandas", "Data", 2, 4, "Store Analytics practice projects", True),
        ("NumPy", "Data", 2, 4, "Store Analytics practice projects", True),
        ("Matplotlib", "Data", 2, 4, "Store Analytics practice projects", True),
        ("Scikit-learn", "AI/ML", 2, 4, "AI/ML practice projects (basics)", True),
        ("SQLite", "Databases", 3, 4, "Job Application Tracker API, FinFlow", False),
        ("PostgreSQL", "Databases", 2, 4, "Bookstall World", True),
        ("MySQL", "Databases", 2, 4, "", True),
        ("Git and GitHub", "Tools", 3, 4, "All coursework & portfolio projects", False),
    ],
}


def seed_reference_data(db: Session) -> None:
    """Idempotently seed shared skills catalog and built-in interview questions."""
    existing_skills = {s.name.lower() for s in db.query(Skill.name).all()}
    new_skills = []
    for name, category, desc in CANONICAL_SKILLS:
        if name.lower() not in existing_skills:
            new_skills.append(Skill(name=name, category=category, description=desc))
    if new_skills:
        db.add_all(new_skills)

    existing_questions = {
        q.question.strip().lower()
        for q in db.query(InterviewQuestion.question).filter(InterviewQuestion.user_id.is_(None)).all()
    }
    new_questions = []
    for item in INTERVIEW_QUESTION_BANK:
        if item["question"].strip().lower() not in existing_questions:
            new_questions.append(
                InterviewQuestion(
                    user_id=None,
                    topic=item["topic"],
                    difficulty=item["difficulty"],
                    question=item["question"],
                    answer=item["answer"],
                    example=item.get("example"),
                )
            )
    if new_questions:
        db.add_all(new_questions)

    if new_skills or new_questions:
        db.commit()


def ensure_user_profile(db: Session, user: User) -> UserProfile:
    """Return existing UserProfile or create a blank profile for the user."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        profile = UserProfile(
            user_id=user.id,
            education_json="[]",
            experience_json="[]",
            projects_json="[]",
            certifications_json="[]",
            career_preferences_json="[]",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def apply_starter_profile(db: Session, user: User) -> UserProfile:
    """Populate a user's editable profile with Viraj Parmar's starter details (no fake apps!)."""
    seed_reference_data(db)
    profile = ensure_user_profile(db, user)

    if not user.full_name:
        user.full_name = VIRAJ_STARTER_PROFILE["full_name"]

    profile.headline = VIRAJ_STARTER_PROFILE["headline"]
    profile.bio = VIRAJ_STARTER_PROFILE["bio"]
    profile.location = VIRAJ_STARTER_PROFILE["location"]
    profile.education_json = json.dumps(VIRAJ_STARTER_PROFILE["education"])
    profile.experience_json = json.dumps(VIRAJ_STARTER_PROFILE["experience"])
    profile.projects_json = json.dumps(VIRAJ_STARTER_PROFILE["projects"])
    profile.certifications_json = json.dumps(VIRAJ_STARTER_PROFILE["certifications"])
    profile.career_preferences_json = json.dumps(VIRAJ_STARTER_PROFILE["career_preferences"])

    skills_by_name = {s.name.lower(): s for s in db.query(Skill).all()}
    existing_user_skills = {
        us.skill_id: us
        for us in db.query(UserSkill).filter(UserSkill.user_id == user.id).all()
    }

    for name, category, self_lvl, target_lvl, evidence, needs_verif in VIRAJ_STARTER_PROFILE["skills"]:
        skill = skills_by_name.get(name.lower())
        if skill is None:
            skill = Skill(name=name, category=category)
            db.add(skill)
            db.flush()
            skills_by_name[name.lower()] = skill

        if skill.id not in existing_user_skills:
            db.add(
                UserSkill(
                    user_id=user.id,
                    skill_id=skill.id,
                    self_level=self_lvl,
                    target_level=target_lvl,
                    user_confirmed=True,
                    evidence_projects=evidence or None,
                    needs_verification=needs_verif,
                )
            )

    db.commit()
    db.refresh(profile)
    return profile
