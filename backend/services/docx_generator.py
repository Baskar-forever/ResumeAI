"""
DOCX Generator Service.

Builds an editable, ATS-friendly DOCX version of the tailored resume.
The layout intentionally stays simple: one column, real text, no tables,
text boxes, or images.
"""

from __future__ import annotations

from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from models.schemas import ResumeData

ACCENT = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x4B, 0x55, 0x63)


def _add_bottom_border(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "CBD5E1")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _add_heading(document, title: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(10)
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run(title.upper())
    run.bold = True
    run.font.size = Pt(10.5)
    run.font.color.rgb = ACCENT
    _add_bottom_border(paragraph)


def _add_bullets(document, bullets: list[str]) -> None:
    for bullet in bullets:
        if not bullet or not bullet.strip():
            continue
        paragraph = document.add_paragraph(bullet.strip(), style="List Bullet")
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.05


def _add_entry_header(document, left: str, right: str = "") -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(7)
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.tab_stops.add_tab_stop(
        Inches(7.3), WD_TAB_ALIGNMENT.RIGHT
    )
    run = paragraph.add_run(left)
    run.bold = True
    if right:
        paragraph.add_run("\t")
        date_run = paragraph.add_run(right)
        date_run.font.size = Pt(9.5)
        date_run.font.color.rgb = MUTED


def _format_date_range(start: str | None, end: str | None) -> str:
    start_text = (start or "").strip()
    end_text = (end or "").strip()
    if start_text and end_text:
        return f"{start_text} – {end_text}"
    return start_text or end_text


def generate_resume_docx(resume: ResumeData) -> bytes:
    """Generate a clean, editable DOCX and return the file bytes."""
    document = Document()

    section = document.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.6)
    section.right_margin = Inches(0.6)

    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.05
    try:
        r_pr = normal.element.get_or_add_rPr()
        r_fonts = r_pr.get_or_add_rFonts()
        r_fonts.set(qn("w:eastAsia"), "Calibri")
    except AttributeError:
        pass

    document.core_properties.title = f"{resume.name} - Resume"
    document.core_properties.author = resume.name or "ResumeAI"

    # Name and contact line
    name_paragraph = document.add_paragraph()
    name_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_paragraph.paragraph_format.space_after = Pt(2)
    name_run = name_paragraph.add_run(resume.name or "Candidate")
    name_run.bold = True
    name_run.font.size = Pt(20)
    name_run.font.color.rgb = ACCENT

    contact_parts = [
        resume.email,
        resume.phone,
        resume.location,
        resume.linkedin,
        resume.github,
        resume.portfolio,
    ]
    contact_line = " | ".join(part.strip() for part in contact_parts if part and part.strip())
    if contact_line:
        contact_paragraph = document.add_paragraph()
        contact_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        contact_paragraph.paragraph_format.space_after = Pt(4)
        contact_run = contact_paragraph.add_run(contact_line)
        contact_run.font.size = Pt(9)
        contact_run.font.color.rgb = MUTED

    if resume.profile_summary.strip():
        _add_heading(document, "Professional Summary")
        document.add_paragraph(resume.profile_summary.strip())

    if resume.core_skills:
        _add_heading(document, "Core Skills")
        document.add_paragraph(", ".join(skill.strip() for skill in resume.core_skills if skill.strip()))

    if resume.experience:
        _add_heading(document, "Professional Experience")
        for experience in resume.experience:
            left = experience.job_title
            if experience.company:
                left = f"{left} | {experience.company}"
            if experience.location:
                left = f"{left} | {experience.location}"
            _add_entry_header(
                document,
                left,
                _format_date_range(experience.start_date, experience.end_date),
            )
            _add_bullets(document, experience.bullets)

    if resume.key_projects:
        _add_heading(document, "Key Projects")
        for project in resume.key_projects:
            _add_entry_header(document, project.name)
            if project.tech_stack:
                tech_paragraph = document.add_paragraph()
                tech_paragraph.paragraph_format.space_after = Pt(2)
                tech_run = tech_paragraph.add_run(project.tech_stack)
                tech_run.italic = True
                tech_run.font.size = Pt(9.5)
                tech_run.font.color.rgb = MUTED
            if project.description.strip():
                document.add_paragraph(project.description.strip())
            _add_bullets(document, project.bullets)
            if project.link:
                link_paragraph = document.add_paragraph()
                link_paragraph.paragraph_format.space_after = Pt(2)
                link_run = link_paragraph.add_run(project.link)
                link_run.font.size = Pt(9)
                link_run.font.color.rgb = MUTED

    if resume.education:
        _add_heading(document, "Education")
        for education in resume.education:
            dates = _format_date_range(education.start_date, education.end_date)
            if education.gpa:
                dates = f"{dates} | GPA: {education.gpa}".strip(" |")
            _add_entry_header(
                document,
                f"{education.degree} | {education.institution}",
                dates,
            )
            _add_bullets(document, education.highlights)

    if resume.achievements:
        _add_heading(document, "Achievements & Awards")
        _add_bullets(document, resume.achievements)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
