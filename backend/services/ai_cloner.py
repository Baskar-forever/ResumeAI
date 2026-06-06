"""
AI Layout Cloner Service.
Uses GPT Vision via Azure OpenAI to analyze a resume image and generate HTML/CSS.
"""

import base64
import asyncio
import os
from openai import AsyncAzureOpenAI
from dotenv import load_dotenv

load_dotenv()

_client = None

async def _get_client() -> AsyncAzureOpenAI:
    global _client
    if _client is None:
        _client = AsyncAzureOpenAI( # Use Async client
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        )
    return _client

DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-5.3-chat")


async def clone_layout_from_image(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """
    Analyze a resume image and generate HTML/CSS that replicates its layout.
    """
    base64_image = base64.b64encode(image_bytes).decode("utf-8")
    
    system_prompt = """You are an expert Frontend Developer specializing in converting document layouts into clean HTML and CSS for PDF generation.

Analyze the provided resume image and generate a SINGLE HTML file with embedded CSS that replicates its layout.

RULES:
1. Use semantic HTML5 tags
2. Use CSS that works well with print/PDF rendering (prefer float-based layouts)
3. Use Jinja2 template syntax for data placeholders:
   - {{ name }}, {{ email }}, {{ phone }}, {{ linkedin }}, {{ github }}, {{ location }}
   - {{ profile_summary }}
   - {% for skill in core_skills %} {{ skill }} {% endfor %}
   - {% for exp in experience %} {{ exp.job_title }}, {{ exp.company }}, {{ exp.start_date }}, {{ exp.end_date }}, {% for bullet in exp.bullets %} {{ bullet }} {% endfor %} {% endfor %}
   - {% for proj in key_projects %} {{ proj.name }}, {{ proj.tech_stack }}, {{ proj.description }} {% endfor %}
   - {% for edu in education %} {{ edu.degree }}, {{ edu.institution }} {% endfor %}
   - {% for achievement in achievements %} {{ achievement }} {% endfor %}
4. Match fonts, spacing, colors as closely as possible
5. Output ONLY the complete HTML starting with <!DOCTYPE html>. No markdown, no explanations."""

    client = _get_client()
    response = await client.chat.completions.create(
        model=DEPLOYMENT,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Analyze this resume image and generate the HTML/CSS template with Jinja2 placeholders."
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{base64_image}",
                            "detail": "high"
                        }
                    }
                ]
            }
        ],
        max_completion_tokens=8192,
    )
    
    html_content = response.choices[0].message.content
    
    # Clean up markdown code fences if present
    if html_content.startswith("```"):
        lines = html_content.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        html_content = "\n".join(lines)
    
    return html_content.strip()


async def convert_pdf_to_image(pdf_bytes: bytes) -> bytes:
    """Convert first page of a PDF to PNG image using pdf2image."""
    from pdf2image import convert_from_bytes
    import io
    
    images = await asyncio.to_thread(
        convert_from_bytes,
        pdf_bytes,
        first_page=1,
        last_page=1,
        dpi=200,
    )
    
    if not images:
        raise ValueError("Could not convert PDF to image.")
    
    img_buffer = io.BytesIO()
    images[0].save(img_buffer, format="PNG")
    img_buffer.seek(0)
    
    return img_buffer.read()
