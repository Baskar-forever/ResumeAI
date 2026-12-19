"""
ATS Preflight Service.

Runs deterministic, explainable checks against the tailored resume and the
generated PDF. These are guardrails, not a guarantee of any ATS vendor's score.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from models.schemas import ResumeData

_DIGIT_RE = re.compile(r"\d")
_DATE_UNKNOWN = {"", "unknown", "n/a", "na", "none"}


def _add_check(
    checks: list[dict],
    check_id: str,
    label: str,
    status: str,
    detail: str,
    weight: int = 1,
) -> None:
    checks.append({
        "id": check_id,
        "label": label,
        "status": status,
        "detail": detail,
        "weight": max(1, weight),
    })


def _keyword_values(keyword_analysis: Any) -> tuple[Optional[int], int, int]:
    if keyword_analysis is None:
        return None, 0, 0
    if isinstance(keyword_analysis, dict):
        score = keyword_analysis.get("score")
        missing = keyword_analysis.get("missing_keywords") or []
        total = keyword_analysis.get("total_count") or 0
        return score, len(missing), int(total)
    score = getattr(keyword_analysis, "score", None)
    missing = getattr(keyword_analysis, "missing_keywords", None) or []
    total = getattr(keyword_analysis, "total_count", 0) or 0
    return score, len(missing), int(total)


def _inspect_pdf(pdf_bytes: bytes | None) -> tuple[Optional[int], str]:
    if not pdf_bytes:
        return None, ""
    try:
        import fitz  # PyMuPDF

        with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
            page_count = document.page_count
            text = "\n".join(page.get_text() for page in document)
        return page_count, text
    except Exception:
        return None, ""


def _safe_date(value: str | None) -> bool:
    return bool((value or "").strip().lower() not in _DATE_UNKNOWN)


def run_ats_preflight(
    resume: ResumeData,
    pdf_bytes: bytes | None = None,
    keyword_analysis: Any = None,
    template_id: str | None = None,
) -> dict:
    """Return an ATS readiness report with a 0-100 heuristic score."""
    checks: list[dict] = []
    page_count, pdf_text = _inspect_pdf(pdf_bytes)

    # 1. Contact information
    has_email = bool((resume.email or "").strip())
    has_phone = bool((resume.phone or "").strip())
    if has_email and has_phone:
        _add_check(checks, "contact", "Contact information", "pass",
                   "Email and phone number are present.", weight=2)
    elif has_email or has_phone:
        _add_check(checks, "contact", "Contact information", "warn",
                   "Add the missing email or phone number so recruiters can reach you.", weight=2)
    else:
        _add_check(checks, "contact", "Contact information", "fail",
                   "No email or phone number was detected.", weight=2)

    # 2. Summary
    summary_length = len((resume.profile_summary or "").strip())
    if summary_length >= 40:
        _add_check(checks, "summary", "Professional summary", "pass",
                   "A role-specific summary is included.")
    elif summary_length > 0:
        _add_check(checks, "summary", "Professional summary", "warn",
                   "The summary is very short; 2-3 sentences are easier to scan.")
    else:
        _add_check(checks, "summary", "Professional summary", "warn",
                   "Add a short summary tailored to this role.")

    # 3. Skills
    skill_count = len([skill for skill in resume.core_skills if (skill or "").strip()])
    if skill_count >= 5:
        _add_check(checks, "skills", "Skills section", "pass",
                   f"{skill_count} skills listed.", weight=2)
    elif skill_count > 0:
        _add_check(checks, "skills", "Skills section", "warn",
                   f"Only {skill_count} skills listed; add the tools the job asks for where truthful.", weight=2)
    else:
        _add_check(checks, "skills", "Skills section", "fail",
                   "No skills were listed.", weight=2)

    # 4. Core content
    if resume.experience or resume.key_projects:
        _add_check(checks, "content", "Experience or projects", "pass",
                   "The resume has work experience or project evidence.", weight=2)
    else:
        _add_check(checks, "content", "Experience or projects", "fail",
                   "Add at least one experience or project entry.", weight=2)

    # 5. Dates
    experiences_with_dates = [
        item for item in resume.experience
        if _safe_date(item.start_date) and _safe_date(item.end_date)
    ]
    if not resume.experience:
        _add_check(checks, "dates", "Employment dates", "warn",
                   "No experience entries to check.", weight=2)
    elif len(experiences_with_dates) == len(resume.experience):
        _add_check(checks, "dates", "Employment dates", "pass",
                   "Every role has a start and end date.", weight=2)
    elif experiences_with_dates:
        _add_check(checks, "dates", "Employment dates", "warn",
                   "Some roles are missing a start or end date.", weight=2)
    else:
        _add_check(checks, "dates", "Employment dates", "fail",
                   "No role has a complete date range.", weight=2)

    # 6. Quantified evidence
    all_bullets = [
        bullet for item in resume.experience for bullet in item.bullets
    ] + [
        bullet for project in resume.key_projects for bullet in project.bullets
    ] + list(resume.achievements)
    bullet_count = len([bullet for bullet in all_bullets if (bullet or "").strip()])
    quantified = len([
        bullet for bullet in all_bullets
        if _DIGIT_RE.search(bullet or "")
    ])
    if quantified >= 3 or (bullet_count and quantified / bullet_count >= 0.25):
        _add_check(checks, "metrics", "Quantified achievements", "pass",
                   f"{quantified} bullet(s) include measurable results.")
    elif quantified > 0:
        _add_check(checks, "metrics", "Quantified achievements", "warn",
                   "Add more numbers to show scale or impact where you can defend them.")
    else:
        _add_check(checks, "metrics", "Quantified achievements", "warn",
                   "No measurable results detected; add truthful numbers where possible.")

    # 7. Bullet readability
    long_bullets = [
        bullet for bullet in all_bullets
        if len((bullet or "").strip()) > 320
    ]
    if long_bullets:
        _add_check(checks, "bullet_length", "Bullet readability", "warn",
                   f"{len(long_bullets)} bullet(s) are over 320 characters; tighten them.")
    else:
        _add_check(checks, "bullet_length", "Bullet readability", "pass",
                   "Bullet lengths are scannable.")

    # 8. Page count — this app targets a strict one-page resume.
    if page_count is None:
        _add_check(checks, "pages", "Page count", "warn",
                   "Page count could not be read from the PDF.", weight=2)
    elif page_count <= 1:
        _add_check(checks, "pages", "Page count", "pass",
                   "The resume fits on one page.", weight=2)
    else:
        _add_check(checks, "pages", "Page count", "fail",
                   f"The PDF is {page_count} pages; this resume must fit on one page. "
                   "Trim older or less relevant content and try again.", weight=2)

    # 9. Text extraction / real text
    if pdf_bytes and pdf_text.strip():
        extracted = len(pdf_text.strip())
        if extracted >= 300:
            _add_check(checks, "text", "Machine-readable text", "pass",
                       "The PDF contains selectable text that ATS software can read.", weight=2)
        else:
            _add_check(checks, "text", "Machine-readable text", "fail",
                       "Very little text could be extracted from the PDF.", weight=2)
    elif pdf_bytes:
        _add_check(checks, "text", "Machine-readable text", "fail",
                   "No text could be extracted from the PDF.", weight=2)
    else:
        _add_check(checks, "text", "Machine-readable text", "warn",
                   "Text extraction is only checked when a PDF is generated.", weight=2)

    # 10. Keyword coverage
    keyword_score, missing_count, keyword_total = _keyword_values(keyword_analysis)
    if keyword_score is None or keyword_total == 0:
        _add_check(checks, "keywords", "Keyword coverage", "warn",
                   "Keyword coverage was not available because the job description analysis returned no usable terms.", weight=2)
    elif keyword_score >= 75:
        _add_check(checks, "keywords", "Keyword coverage", "pass",
                   f"Strong keyword coverage ({keyword_score}%).", weight=2)
    elif keyword_score >= 50:
        detail = f"Keyword coverage is {keyword_score}%"
        if missing_count:
            detail += f"; {missing_count} job terms are still missing"
        _add_check(checks, "keywords", "Keyword coverage", "warn",
                   detail + ".", weight=2)
    else:
        _add_check(checks, "keywords", "Keyword coverage", "fail",
                   f"Keyword coverage is only {keyword_score}%.", weight=2)

    # 11. Template safety
    if template_id == "custom":
        _add_check(checks, "template", "ATS-safe template", "warn",
                   "Custom templates can include columns or graphics; verify them with the target ATS.")
    else:
        _add_check(checks, "template", "ATS-safe template", "pass",
                   "Built-in templates use a single-column, ATS-friendly layout.")

    total_weight = sum(check["weight"] for check in checks)
    earned = sum(
        check["weight"] * {"pass": 1.0, "warn": 0.5, "fail": 0.0}.get(check["status"], 0.0)
        for check in checks
    )
    score = int(round((earned / total_weight) * 100)) if total_weight else 0
    failures = sum(1 for check in checks if check["status"] == "fail")
    warnings = sum(1 for check in checks if check["status"] == "warn")

    if score < 60 or failures:
        status = "fail"
    elif score < 85 or warnings:
        status = "warn"
    else:
        status = "pass"

    passed = sum(1 for check in checks if check["status"] == "pass")
    summary = f"{passed} of {len(checks)} checks passed."
    if warnings:
        summary += f" {warnings} warning(s) to review."
    if failures:
        summary += f" {failures} issue(s) need fixing."

    return {
        "score": score,
        "status": status,
        "page_count": page_count,
        "checks": checks,
        "summary": summary,
    }
