"""
PDF / DOCX / text extraction service.
Extracts resume text without blocking the event loop.
"""

import io

import pdfplumber


def _extract_text_from_pdf_sync(pdf_bytes: bytes) -> str:
    """
    Extract all text from a PDF file.

    Args:
        pdf_bytes: Raw bytes of the uploaded PDF file.

    Returns:
        Extracted text as a single string with pages separated by newlines.
    """
    text_parts = []

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text.strip())

    full_text = "\n\n".join(text_parts)

    if not full_text.strip():
        raise ValueError(
            "Could not extract text from this PDF. "
            "It may be a scanned image. Please paste your resume text instead."
        )
    
    return full_text


def _extract_text_from_docx_sync(docx_bytes: bytes) -> str:
    """Extract paragraphs and table cells from a .docx file."""
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - depends on optional install
        raise ValueError(
            "DOCX support is not installed on the server. "
            "Please upload a PDF or paste your resume text instead."
        ) from exc

    document = Document(io.BytesIO(docx_bytes))
    parts: list[str] = []

    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text.strip())

    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    full_text = "\n".join(parts)
    if not full_text.strip():
        raise ValueError(
            "Could not extract text from this DOCX file. "
            "Please paste your resume text instead."
        )
    return full_text


async def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extract text from a PDF without blocking the event loop."""
    import asyncio
    return await asyncio.to_thread(_extract_text_from_pdf_sync, pdf_bytes)


async def extract_text_from_docx(docx_bytes: bytes) -> str:
    """Extract text from a DOCX without blocking the event loop."""
    import asyncio
    return await asyncio.to_thread(_extract_text_from_docx_sync, docx_bytes)
