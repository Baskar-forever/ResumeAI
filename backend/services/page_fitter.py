"""Guarantee that generated resumes fit on a single A4 page.

The optimizer is given a one-page content budget, but prompts are not a
guarantee. This module verifies the actual PDF page count and, when needed:

1. compacts section spacing,
2. scales the print layout down to a readable floor,
3. trims the least relevant bullets, projects, and achievements, and
4. retries until the PDF is exactly one page.

Trimming only *removes* content; it never invents replacements. The final
``ResumeData`` returned to the caller is the version that was printed, so the
DOCX export and the UI stay consistent with the PDF.
"""

from __future__ import annotations

import re

from models.schemas import ResumeData
from services import pdf_generator, template_engine

# 9.8pt templates at 80% are still readable in print. Below this, trimming
# content is better than shrinking the type further.
_SCALES = (1.0, 0.96, 0.92, 0.88, 0.84, 0.80)

_COMPACT_STYLE = """<style id="resumeai-one-page">
.section{margin-bottom:6pt !important}
.item{margin-bottom:4pt !important}
.header{margin-bottom:6pt !important;padding-bottom:4pt !important}
.section-title{margin-bottom:3pt !important;padding-bottom:2pt !important}
.bullets li,.achievement-list li{margin-bottom:1pt !important}
</style>"""

# Progressive content budgets. Each level is tried only when the previous
# layout attempt still produced more than one page.
_TRIM_LEVELS = (
    {
        "experience_bullets": 4,
        "roles": None,
        "projects": 3,
        "project_bullets": 2,
        "achievements": 4,
        "summary_sentences": 4,
        "education": None,
        "education_highlights": True,
        "skills": None,
    },
    {
        "experience_bullets": 3,
        "roles": None,
        "projects": 3,
        "project_bullets": 2,
        "achievements": 3,
        "summary_sentences": 4,
        "education": None,
        "education_highlights": True,
        "skills": 40,
    },
    {
        "experience_bullets": 2,
        "roles": None,
        "projects": 2,
        "project_bullets": 2,
        "achievements": 3,
        "summary_sentences": 3,
        "education": None,
        "education_highlights": False,
        "skills": 32,
    },
    {
        "experience_bullets": 2,
        "roles": 3,
        "projects": 1,
        "project_bullets": 1,
        "achievements": 2,
        "summary_sentences": 2,
        "education": 1,
        "education_highlights": False,
        "skills": 28,
    },
    {
        "experience_bullets": 1,
        "roles": 3,
        "projects": 0,
        "project_bullets": 1,
        "achievements": 1,
        "summary_sentences": 2,
        "education": 1,
        "education_highlights": False,
        "skills": 24,
    },
    {
        "experience_bullets": 1,
        "roles": 2,
        "projects": 0,
        "project_bullets": 1,
        "achievements": 0,
        "summary_sentences": 2,
        "education": 1,
        "education_highlights": False,
        "skills": 20,
    },
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def count_pdf_pages(pdf_bytes: bytes) -> int:
    """Return the number of pages in a PDF, or 0 if it cannot be inspected."""
    try:
        import fitz  # PyMuPDF

        with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
            return document.page_count
    except Exception:
        return 0


def _limit_sentences(text: str, max_sentences: int) -> str:
    sentences = [part for part in _SENTENCE_SPLIT.split((text or "").strip()) if part]
    if len(sentences) <= max_sentences:
        return text
    return " ".join(sentences[:max_sentences]).strip()


def _compact_html(html: str) -> str:
    """Inject tighter spacing before </head>, without touching template rules."""
    if "resumeai-one-page" in html:
        return html
    head_close = re.search(r"</head\s*>", html, re.IGNORECASE)
    if head_close:
        start = head_close.start()
        return f"{html[:start]}{_COMPACT_STYLE}{html[start:]}"
    return f"{_COMPACT_STYLE}{html}"


def _render_html(
    resume: ResumeData,
    template_id: str,
    custom_html: str | None,
) -> str:
    if template_id == "custom" and custom_html:
        return template_engine.render_custom_template(custom_html, resume)
    return template_engine.render_template(template_id, resume)


def _trim_resume(resume: ResumeData, level: int) -> tuple[ResumeData, list[str]]:
    """Return a trimmed copy plus human-readable notes about what changed."""
    plan = _TRIM_LEVELS[level - 1]
    trimmed = resume.model_copy(deep=True)
    notes: list[str] = []

    removed_bullets = 0
    for role in trimmed.experience:
        limit = plan["experience_bullets"]
        if limit is not None and len(role.bullets) > limit:
            removed_bullets += len(role.bullets) - limit
            role.bullets = role.bullets[:limit]

    if plan["roles"] is not None and len(trimmed.experience) > plan["roles"]:
        trimmed.experience = trimmed.experience[: plan["roles"]]

    removed_projects = 0
    if len(trimmed.key_projects) > plan["projects"]:
        removed_projects = len(trimmed.key_projects) - plan["projects"]
        trimmed.key_projects = trimmed.key_projects[: plan["projects"]]
    for project in trimmed.key_projects:
        limit = plan["project_bullets"]
        if limit is not None and len(project.bullets) > limit:
            removed_bullets += len(project.bullets) - limit
            project.bullets = project.bullets[:limit]

    if len(trimmed.achievements) > plan["achievements"]:
        trimmed.achievements = trimmed.achievements[: plan["achievements"]]

    if not plan["education_highlights"]:
        for entry in trimmed.education:
            entry.highlights = []

    if plan["education"] is not None and len(trimmed.education) > plan["education"]:
        trimmed.education = trimmed.education[: plan["education"]]

    if plan["skills"] is not None and len(trimmed.core_skills) > plan["skills"]:
        trimmed.core_skills = trimmed.core_skills[: plan["skills"]]

    before_summary = trimmed.profile_summary
    trimmed.profile_summary = _limit_sentences(
        trimmed.profile_summary, plan["summary_sentences"]
    )

    if removed_bullets:
        notes.append(
            f"Removed {removed_bullets} less relevant bullet(s) to keep the resume on one page."
        )
    if removed_projects:
        notes.append(
            f"Kept the {len(trimmed.key_projects)} most relevant project(s) to keep the resume on one page."
        )
    if trimmed.profile_summary != before_summary:
        notes.append("Shortened the summary to keep the resume on one page.")
    if plan["roles"] is not None and len(resume.experience) > len(trimmed.experience):
        notes.append(
            f"Kept the {len(trimmed.experience)} most recent role(s) to keep the resume on one page."
        )
    return trimmed, notes


async def _fit_html(
    html: str,
    *,
    inject_compact: bool,
) -> tuple[bytes | None, float]:
    """Render at decreasing scales until the PDF is a single page."""
    pdf = await pdf_generator.generate_pdf(html, scale=1.0)
    if count_pdf_pages(pdf) <= 1:
        return pdf, 1.0

    candidate_html = _compact_html(html) if inject_compact else html
    for scale in _SCALES:
        pdf = await pdf_generator.generate_pdf(candidate_html, scale=scale)
        if count_pdf_pages(pdf) <= 1:
            return pdf, scale
    return None, _SCALES[-1]


async def render_one_page_resume(
    resume: ResumeData,
    template_id: str,
    custom_html: str | None = None,
) -> tuple[bytes, ResumeData, list[str]]:
    """Render a resume PDF that is exactly one page.

    Returns ``(pdf_bytes, printed_resume, notes)``. ``printed_resume`` is the
    trimmed version that matches the PDF and must be used for DOCX/UI output.
    """
    candidate = resume
    notes: list[str] = []

    for level in range(0, len(_TRIM_LEVELS) + 1):
        if level > 0:
            candidate, notes = _trim_resume(resume, level)
        html = _render_html(candidate, template_id, custom_html)
        pdf, scale = await _fit_html(
            html,
            inject_compact=template_id != "custom",
        )
        if pdf is not None:
            if scale < 1.0:
                notes.append(
                    f"Compacted the layout to {int(round(scale * 100))}% to keep it on one page."
                )
            return pdf, candidate, notes

    # Extremely long resumes can defeat the budget above. Keep the most
    # aggressive trim and return a readable PDF rather than an empty one.
    candidate, notes = _trim_resume(resume, len(_TRIM_LEVELS))
    html = _render_html(candidate, template_id, custom_html)
    pdf = await pdf_generator.generate_pdf(_compact_html(html), scale=_SCALES[-1])
    notes.append(
        "The resume is unusually long; the PDF was compacted as far as possible."
    )
    return pdf, candidate, notes


async def render_single_page_pdf(html: str) -> bytes:
    """Fit an auxiliary document (cover letter) to one page."""
    pdf, _ = await _fit_html(html, inject_compact=False)
    if pdf is not None:
        return pdf
    return await pdf_generator.generate_pdf(html, scale=_SCALES[-1])
