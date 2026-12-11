"""
Template Engine Service.
Renders resume data into HTML using existing template files.
"""

from __future__ import annotations

import os
import re
from datetime import date
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, BaseLoader
from models.schemas import ResumeData

TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")

# autoescape is on: resume content is untrusted text, never markup. The
# template HTML itself is still rendered normally, and custom templates from
# the AI cloner still contain their own raw HTML with escaped placeholders.
file_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True)
string_env = Environment(loader=BaseLoader(), autoescape=True)

_URL_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
_DOMAIN_RE = re.compile(r"^[\w.-]+\.[a-z]{2,}(?:[/?#].*)?$", re.IGNORECASE)


def _safe_url(value: str | None) -> str | None:
    """Allow only http(s) links. Add https:// to bare domains."""
    if not value or not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate:
        return None
    if candidate.startswith(("//",)):
        candidate = "https:" + candidate
    if _URL_SCHEME_RE.match(candidate):
        scheme = urlparse(candidate).scheme.lower()
        if scheme not in {"http", "https"}:
            return None
        return candidate
    if _DOMAIN_RE.match(candidate):
        return "https://" + candidate
    return None


def _template_data(resume_data: ResumeData) -> dict:
    data = resume_data.model_dump()
    for field in ("linkedin", "github", "portfolio"):
        data[field] = _safe_url(data.get(field))
    for project in data.get("key_projects", []):
        project["link"] = _safe_url(project.get("link"))
    return data


def render_template(template_id: str, resume_data: ResumeData) -> str:
    template = file_env.get_template(f"{template_id}.html")
    return template.render(**_template_data(resume_data))


def render_custom_template(html_template: str, resume_data: ResumeData) -> str:
    template = string_env.from_string(html_template)
    return template.render(**_template_data(resume_data))


_COVER_LETTER_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Cover Letter</title>
<style>
    @page { size: A4; margin: 20mm 22mm; }
    * { box-sizing: border-box; }
    body {
        margin: 0;
        font-family: Calibri, 'Segoe UI', Arial, sans-serif;
        font-size: 11pt;
        line-height: 1.55;
        color: #1f2937;
    }
    .header { border-bottom: 2px solid #111827; padding-bottom: 10px; margin-bottom: 18px; }
    .name { font-size: 22pt; font-weight: 700; letter-spacing: -0.02em; }
    .contact { margin-top: 6px; font-size: 9pt; color: #4b5563; }
    .date { margin-bottom: 16px; font-size: 10pt; color: #4b5563; }
    .letter { white-space: pre-wrap; }
</style>
</head>
<body>
    <div class="header">
        <div class="name">{{ name }}</div>
        {% if contact_line %}<div class="contact">{{ contact_line }}</div>{% endif %}
    </div>
    <div class="date">{{ today }}</div>
    <div class="letter">{{ letter_text }}</div>
</body>
</html>
"""


def render_cover_letter(
    resume_data: ResumeData,
    letter_text: str,
    job_title: str | None = None,
    company: str | None = None,
) -> str:
    """Render a clean, single-column cover letter PDF page."""
    data = _template_data(resume_data)
    contact_parts = [
        data.get("email"),
        data.get("phone"),
        data.get("location"),
        data.get("linkedin"),
        data.get("github"),
        data.get("portfolio"),
    ]
    contact_line = " | ".join(
        str(part).strip() for part in contact_parts if part and str(part).strip()
    )
    today_value = date.today()
    today = f"{today_value:%B} {today_value.day}, {today_value.year}"
    template = string_env.from_string(_COVER_LETTER_TEMPLATE)
    return template.render(
        **data,
        contact_line=contact_line,
        today=today,
        letter_text=(letter_text or "").strip(),
        job_title=job_title or "",
        company=company or "",
    )
