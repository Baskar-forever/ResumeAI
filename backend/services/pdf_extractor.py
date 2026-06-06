"""
PDF Text Extraction Service.
Extracts text content from uploaded PDF files using pdfplumber.
"""

import io
import asyncio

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


async def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """
    Extract text without blocking the event loop.
    """
    return await asyncio.to_thread(_extract_text_from_pdf_sync, pdf_bytes)
