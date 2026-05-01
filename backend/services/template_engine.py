"""
Template Engine Service.
Renders resume data into HTML using Jinja2 templates.
"""

import os
from jinja2 import Environment, FileSystemLoader, BaseLoader
from models.schemas import ResumeData


# Templates directory
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")

# Jinja2 environment for file-based templates
file_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=False,  # We control the HTML, no need for auto-escaping
)

# Jinja2 environment for string-based templates (AI-generated)
string_env = Environment(
    loader=BaseLoader(),
    autoescape=False,
)


def render_template(template_id: str, resume_data: ResumeData) -> str:
    """
    Render a pre-built template with resume data.
    
    Args:
        template_id: Template identifier ('classic', 'modern', 'developer')
        resume_data: Structured resume data to inject
        
    Returns:
        Rendered HTML string
    """
    template_file = f"{template_id}.html"
    template = file_env.get_template(template_file)
    
    # Convert Pydantic model to dict for Jinja2
    data = resume_data.model_dump()
    
    return template.render(**data)


def render_custom_template(html_template: str, resume_data: ResumeData) -> str:
    """
    Render an AI-generated custom HTML template with resume data.
    
    Args:
        html_template: Raw HTML string with Jinja2 placeholders
        resume_data: Structured resume data to inject
        
    Returns:
        Rendered HTML string
    """
    template = string_env.from_string(html_template)
    data = resume_data.model_dump()
    
    return template.render(**data)
