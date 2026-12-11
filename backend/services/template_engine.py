"""
Template Engine Service.
Renders resume data into HTML using existing template files.
"""

from __future__ import annotations

import os
import re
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
