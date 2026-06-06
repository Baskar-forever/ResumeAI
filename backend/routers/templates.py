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
