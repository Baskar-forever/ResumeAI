"""
Templates API Routes.
Serves template metadata and preview information.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/templates", tags=["templates"])


TEMPLATES = [
    {
        "id": "classic",
        "name": "The Classic",
        "description": "Clean, traditional, single-column layout. Perfect for finance, enterprise, and government roles.",
        "best_for": ["Finance", "Enterprise", "Government", "Legal"],
        "ats_score": 5,
        "font": "Georgia",
        "accent_color": "#1a365d",
        "preview_gradient": "linear-gradient(135deg, #1a365d 0%, #2d4a7c 100%)",
    },
    {
        "id": "modern",
        "name": "The Modern",
        "description": "Two-column layout with teal sidebar. Great for startups, marketing, and product roles.",
        "best_for": ["Startups", "Marketing", "Product", "Design"],
        "ats_score": 4,
        "font": "Inter",
        "accent_color": "#0d9488",
        "preview_gradient": "linear-gradient(135deg, #0d9488 0%, #14b8a6 100%)",
    },
    {
        "id": "developer",
        "name": "The Developer",
        "description": "Minimalist, monospace-inspired design with dark header. Built for engineers.",
        "best_for": ["Software Engineering", "DevOps", "Data Science", "AI/ML"],
        "ats_score": 5,
        "font": "JetBrains Mono",
        "accent_color": "#6366f1",
        "preview_gradient": "linear-gradient(135deg, #1e293b 0%, #6366f1 100%)",
    },
]


@router.get("")
async def get_templates():
    """Return list of available templates with metadata."""
    return {"templates": TEMPLATES}
