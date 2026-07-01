"""
Template Engine Service.
Renders resume data into HTML using existing template files.
"""

from __future__ import annotations

import os
from jinja2 import Environment, FileSystemLoader, BaseLoader
from backend.models.schemas import ResumeData

TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")

file_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=False)
string_env = Environment(loader=BaseLoader(), autoescape=False)


def render_template(template_id: str, resume_data: ResumeData) -> str:
    template = file_env.get_template(f"{template_id}.html")
    return template.render(**resume_data.model_dump())


def render_custom_template(html_template: str, resume_data: ResumeData) -> str:
    template = string_env.from_string(html_template)
    return template.render(**resume_data.model_dump())
