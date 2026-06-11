"""
Templates API Routes.
Serves template metadata and preview information.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/templates", tags=["templates"])


TEMPLATES = [
    {
        "id": "classic",
        "name": "The Clean Classic",
        "description": "The safest, clearest resume layout. Single-column, recruiter-friendly, and easy to scan in under 10 seconds.",
        "best_for": ["HR", "Enterprise", "Finance", "Operations"],
        "ats_score": 5,
        "font": "Inter",
        "accent_color": "#111827",
        "preview_gradient": "linear-gradient(135deg, #111827 0%, #374151 100%)",
    },
    {
        "id": "classic_blue",
        "name": "Classic Blue",
        "description": "The familiar single-column layout with bold blue section headers — clean, ATS-safe, and immediately professional.",
        "best_for": ["Software Engineering", "Data", "Finance", "Entry Level"],
        "ats_score": 5,
        "font": "Inter",
        "accent_color": "#1a56db",
        "preview_gradient": "linear-gradient(135deg, #1a56db 0%, #3b82f6 100%)",
    },
    {
        "id": "modern",
        "name": "The Balanced",
        "description": "A slightly more visual layout with restrained color. Useful when you want readability plus a modern edge.",
        "best_for": ["Product", "Marketing", "Startup", "Design"],
        "ats_score": 4,
        "font": "Inter",
        "accent_color": "#0f766e",
        "preview_gradient": "linear-gradient(135deg, #0f766e 0%, #14b8a6 100%)",
    },
    {
        "id": "developer",
        "name": "The Developer",
        "description": "Minimal monospace layout for technical roles. Clear sectioning, strong code-like hierarchy, low distraction.",
        "best_for": ["Engineering", "DevOps", "Data", "AI/ML"],
        "ats_score": 5,
        "font": "JetBrains Mono",
        "accent_color": "#6366f1",
        "preview_gradient": "linear-gradient(135deg, #1e293b 0%, #6366f1 100%)",
    },
    {
        "id": "compact",
        "name": "The Compact",
        "description": "A concise, high-density layout for quick screening and tight resumes.",
        "best_for": ["Operations", "Analysts", "Career Changers", "Entry Level"],
        "ats_score": 5,
        "font": "Inter",
        "accent_color": "#111827",
        "preview_gradient": "linear-gradient(135deg, #0f172a 0%, #334155 100%)",
    },
]


@router.get("")
async def get_templates():
    """Return list of available templates with metadata."""
    return {"templates": TEMPLATES}


# ── Preview endpoint ──────────────────────────────────────────────────────────
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader
import os

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")

# Sample data shown in the preview iframe
PREVIEW_DATA = {
    "name": "Tanmay Goel",
    "email": "tgoelXX@gmail.com",
    "phone": "+91 912345678",
    "location": "Bengaluru",
    "linkedin": "linkedin.com/in/tanmaygoel",
    "github": "github.com/tanmaygoel",
    "portfolio": "",
    "profile_summary": (
        "Software engineer with 1+ year of experience in full-stack web development "
        "and applied machine learning. B.Tech graduate (GPA: 9.06) with strong expertise "
        "in Python, Django, React, SQL, MongoDB, and ML libraries."
    ),
    "core_skills": [
        "Python", "C", "C++", "ReactJS", "Django",
        "MongoDB", "SQL", "Pandas", "NumPy", "Scikit-Learn",
    ],
    "experience": [
        {
            "job_title": "Software Engineer Intern",
            "company": "National Instruments",
            "location": "Bengaluru",
            "start_date": "Jul 2021",
            "end_date": "Jun 2022",
            "bullets": [
                "Built and maintained web server components and APIs, enabling reliable feature delivery.",
                "Designed CI/CD pipelines reducing manual effort by 20 hours/week.",
                "Optimized API endpoints cutting average latency from 350ms to 120ms (66% faster).",
            ],
        }
    ],
    "key_projects": [
        {
            "name": "Paper2Code Prediction",
            "tech_stack": "Python, Scikit-Learn",
            "description": "Developed and deployed an ML model to forecast student academic performance.",
            "bullets": ["Delivered 96% accuracy evaluating classification vs regression approaches."],
        }
    ],
    "education": [
        {
            "degree": "Bachelor of Technology",
            "institution": "GL Bajaj Institute of Technology",
            "location": "Greater Noida",
            "start_date": "",
            "end_date": "Jun 2022",
            "gpa": "9.06",
            "highlights": [],
        }
    ],
    "achievements": [
        "Programming in Python (Meta)",
        "Introduction to Data Analyst (IBM)",
        "Foundations: Data, Data, Everywhere (Google)",
    ],
}


@router.get("/{template_id}/preview", response_class=HTMLResponse)
async def preview_template(template_id: str):
    """Renders a template with sample data for the preview iframe."""
    template_file = f"{template_id}.html"
    template_path = os.path.join(TEMPLATE_DIR, template_file)
    if not os.path.exists(template_path):
        return HTMLResponse("<p style='font-family:sans-serif;padding:2rem'>Template not found.</p>", status_code=404)
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
    tmpl = env.get_template(template_file)
    html = tmpl.render(**PREVIEW_DATA)
    # Inject a padding wrapper so the resume doesn't render flush against
    # the iframe edges in the preview modal.
    padding_style = (
        "<style>"
        "html,body{margin:0;padding:0;background:#fff;}"
        "body{"
        "  padding:36px 48px 36px 48px !important;"
        "}"
        "</style>"
    )
    html = html.replace("</head>", padding_style + "</head>", 1)
    return HTMLResponse(content=html)