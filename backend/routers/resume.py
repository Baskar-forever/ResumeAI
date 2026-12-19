"""
Resume API Routes.
Handles resume upload, optimization, and PDF generation.
"""

import base64
import json
import asyncio
from contextlib import contextmanager
from time import perf_counter
from fastapi import APIRouter, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from models.schemas import (
    GenerateRequest,
    UploadResponse,
    GenerateResponse,
    PreviewResponse,
    ParseExtractionRequest,
    ParseJDAnalysisRequest,
)
from services import (
    pdf_extractor,
    ai_engine,
    template_engine,
    ai_cloner,
    evaluator,
    docx_generator,
    ats_checker,
    page_fitter,
    model_registry,
)
from services.observability import get_logger, log_event, categorize_error, get_request_id, get_llm_metadata

router = APIRouter(prefix="/api/resume", tags=["resume"])


def _credentials_from_request(request: Request) -> dict:
    try:
        return ai_engine.parse_credentials_header(request.headers.get("x-ai-credentials"))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@contextmanager
def _use_request_model(model_id: str | None, credentials: dict | None = None):
    """Apply the UI-selected model and any BYOK keys inside this request."""
    entry = None
    model_token = None
    with ai_engine.use_request_credentials(credentials or None):
        try:
            if model_id:
                try:
                    entry = model_registry.resolve_request_model(model_id)
                except ValueError as exc:
                    raise HTTPException(400, str(exc))
                model_token = ai_engine.set_model_override(entry["provider"], entry["model"])
            yield entry
        finally:
            if model_token is not None:
                ai_engine.reset_model_override(model_token)


async def _get_jd_analysis(request: GenerateRequest, credentials: dict | None = None):
    """Use the client-provided JD analysis (browser-local models) or call the LLM."""
    if request.jd_analysis is not None:
        return request.jd_analysis
    with _use_request_model(request.model_id, credentials):
        return await ai_engine.analyze_job_description(request.job_description)


async def _get_optimized_result(
    request: GenerateRequest,
    resume_with_links,
    jd_analysis,
    credentials: dict | None = None,
):
    """Finalize a browser-local optimizer result or run server-side optimization."""
    if request.optimized_result is not None:
        return ai_engine.build_optimized_result(
            resume_with_links,
            jd_analysis,
            request.optimized_result,
            user_context=request.user_context,
            confirmed_skills=request.confirmed_skills,
        )
    with _use_request_model(request.model_id, credentials):
        return await ai_engine.optimize_resume(
            resume_with_links,
            jd_analysis,
            request.job_description,
            request.user_context,
            request.confirmed_skills,
        )


async def _get_cover_letter(
    request: GenerateRequest,
    resume_data,
    jd_analysis,
    credentials: dict | None = None,
):
    """Use a browser-local cover letter or ask the selected server model."""
    if request.cover_letter_text and request.cover_letter_text.strip():
        return request.cover_letter_text.strip()[:8000]
    with _use_request_model(request.model_id, credentials):
        return await ai_engine.generate_cover_letter(
            resume_data,
            jd_analysis,
            request.job_description,
            request.user_context,
        )


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _merge_unique_strings(*groups: list[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for group in groups:
        for value in group:
            normalized = value.strip().lower()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            merged.append(value.strip())
    return merged


def _estimate_tokens(text: str) -> int:
    return max(0, len(text.split()))


def _stage_ms(start: float) -> int:
    return int((perf_counter() - start) * 1000)


def _log_stage(logger, event: str, **fields):
    log_event(logger, event, request_id=get_request_id(), **fields)


async def _build_generation_response(
    original_resume,
    optimized,
    jd_analysis,
    job_description: str,
    pdf_bytes: bytes | None = None,
    user_context: str | None = None,
    confirmed_skills: list[str] | None = None,
    template_id: str | None = None,
    cover_letter: str | None = None,
    cover_letter_error: str | None = None,
    cover_letter_pdf_bytes: bytes | None = None,
    docx_bytes: bytes | None = None,
) -> dict:
    evaluation_context = user_context or ""
    if confirmed_skills:
        confirmed_text = ", ".join(
            skill.strip()
            for skill in confirmed_skills[:50]
            if isinstance(skill, str) and skill.strip() and len(skill) <= 80
        )
        if confirmed_text:
            evaluation_context = (
                f"{evaluation_context}\nConfirmed skills: {confirmed_text}"
                if evaluation_context
                else f"Confirmed skills: {confirmed_text}"
            )

    evaluation = await evaluator.compute_resume_evaluation(
        original_resume,
        optimized.resume,
        jd_analysis,
        llm_score=optimized.match_score,
        user_context=evaluation_context,
    )
    jd_keywords = evaluator._dedupe_terms(
        jd_analysis.required_skills + jd_analysis.keywords + jd_analysis.expanded_keywords
    )
    changes = evaluator.build_diff_summary(
        original_resume,
        optimized.resume,
        jd_keywords=jd_keywords,
        explanation=optimized.diff_explanation,
    )
    suggestions = _merge_unique_strings(
        optimized.suggestions,
    )

    response = {
        "match_score": evaluation["real_score"],
        "llm_score": evaluation["llm_score"],
        "real_score": evaluation["real_score"],
        "suggestions": suggestions,
        "clarifying_questions": optimized.clarifying_questions,
        "evaluation": evaluation,
        "changes": changes,
        "optimized_resume": optimized.resume.model_dump(),
        "omitted_skills": optimized.omitted_skills,
        "truthfulness_notes": optimized.truthfulness_notes,
        "layout_notes": getattr(optimized, "layout_notes", []),
    }

    try:
        response["ats_preflight"] = ats_checker.run_ats_preflight(
            optimized.resume,
            pdf_bytes=pdf_bytes,
            keyword_analysis=evaluation.get("keyword_analysis"),
            template_id=template_id,
        )
    except Exception:
        response["ats_preflight"] = None

    usage = ai_engine.get_llm_usage()
    if usage is not None:
        response["usage"] = usage
    if cover_letter:
        response["cover_letter"] = cover_letter
    if cover_letter_error:
        response["cover_letter_error"] = cover_letter_error
    if cover_letter_pdf_bytes is not None:
        response["cover_letter_pdf_base64"] = base64.b64encode(cover_letter_pdf_bytes).decode("utf-8")
    if docx_bytes is not None:
        response["docx_base64"] = base64.b64encode(docx_bytes).decode("utf-8")
    if pdf_bytes is not None:
        response["pdf_base64"] = base64.b64encode(pdf_bytes).decode("utf-8")

    return response


def _apply_project_links(resume_data, project_link_mappings: dict[str, str] | None):
    return ai_engine._apply_project_link_mappings(resume_data, project_link_mappings)


def _sync_project_links(original_resume, optimized_resume, project_link_mappings: dict[str, str] | None):
    if not project_link_mappings:
        return optimized_resume

    synced = optimized_resume.model_copy(deep=True)
    normalized = {k.strip().lower(): v.strip() for k, v in project_link_mappings.items() if isinstance(k, str) and isinstance(v, str) and v.strip()}
    original_links = { (proj.project_id or proj.name).strip().lower(): proj.link for proj in original_resume.key_projects if proj.link }

    for project in synced.key_projects:
        key = (project.project_id or project.name).strip().lower()
        if key in normalized:
            project.link = normalized[key]
        elif key in original_links and original_links[key]:
            project.link = original_links[key]
    return synced


@router.post("/questions")
async def resume_questions(request: GenerateRequest, http_request: Request):
    """
    Return clarifying questions before resume generation.
    This lets the UI collect evidence before the optimizer rewrites bullets.
    """
    credentials = _credentials_from_request(http_request)
    try:
        with _use_request_model(request.model_id, credentials):
            return await ai_engine.build_pre_generation_checks(
                request.resume_data,
                request.job_description,
                request.user_context,
                jd_analysis=request.jd_analysis,
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Question generation failed: {str(e)}")


@router.post("/parse-result")
async def parse_extraction_result(request: ParseExtractionRequest):
    """Normalize and validate resume extraction from a browser-local model."""
    try:
        resume_data = ai_engine.normalize_resume_result(request.llm_output)
    except Exception as e:
        raise HTTPException(422, f"Could not read the local model's resume JSON: {e}")
    return UploadResponse(resume_data=resume_data, raw_text=request.raw_text)


@router.post("/parse-jd")
async def parse_jd_result(request: ParseJDAnalysisRequest):
    """Normalize and validate JD analysis from a browser-local model."""
    try:
        jd_analysis = ai_engine.normalize_jd_result(request.llm_output)
    except Exception as e:
        raise HTTPException(422, f"Could not read the local model's job analysis JSON: {e}")
    return {"jd_analysis": jd_analysis}


@router.post("/upload", response_model=UploadResponse)
async def upload_resume(
    http_request: Request,
    file: UploadFile = File(None),
    text: str = Form(None),
    selected_model_id: str = Form(None, alias="model_id"),
    text_only: bool = Form(False),
):
    """
    Upload a resume PDF/DOCX/TXT or paste text. Returns structured resume data.
    """
    credentials = _credentials_from_request(http_request)
    if not file and not text:
        raise HTTPException(400, "Please upload a resume file or paste resume text.")

    raw_text = ""
    logger = get_logger("resumeai.resume")
    
    if file:
        filename = (file.filename or "").strip().lower()
        if not filename:
            raise HTTPException(400, "The uploaded file has no name.")

        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(400, "The uploaded file is empty.")
        if len(file_bytes) > 5 * 1024 * 1024:  # 5MB limit
            raise HTTPException(400, "File too large. Maximum 5MB.")

        try:
            extraction_start = perf_counter()
            if filename.endswith(".pdf"):
                if not file_bytes.startswith(b"%PDF-"):
                    raise ValueError("This file does not look like a valid PDF. Please upload the original PDF.")
                raw_text = await pdf_extractor.extract_text_from_pdf(file_bytes)
                content_type = "pdf"
            elif filename.endswith(".docx"):
                # DOCX files are ZIP containers.
                if not file_bytes.startswith(b"PK"):
                    raise ValueError("This file does not look like a valid DOCX. Please upload the original file.")
                raw_text = await pdf_extractor.extract_text_from_docx(file_bytes)
                content_type = "docx"
            elif filename.endswith((".txt", ".md")):
                raw_text = file_bytes.decode("utf-8", errors="ignore").strip()
                content_type = "text"
            else:
                raise HTTPException(400, "Unsupported file type. Please upload a PDF, DOCX, or TXT file.")

            if len(raw_text.strip()) < 50:
                raise ValueError("Could not read enough text from this file. Please paste your resume text instead.")

            _log_stage(
                logger,
                "resume_upload_completed",
                endpoint="/api/resume/upload",
                file_name=file.filename,
                content_type=content_type,
                input_bytes=len(file_bytes),
                extraction_time_ms=_stage_ms(extraction_start),
                resume_tokens=_estimate_tokens(raw_text),
            )
        except ValueError as e:
            _log_stage(
                logger,
                "resume_upload_failed",
                endpoint="/api/resume/upload",
                file_name=file.filename,
                error_type=categorize_error(e),
            )
            raise HTTPException(422, str(e))
        except HTTPException:
            raise
        except Exception as e:
            _log_stage(
                logger,
                "resume_upload_failed",
                endpoint="/api/resume/upload",
                file_name=file.filename,
                error_type=categorize_error(e),
            )
            raise HTTPException(422, f"Could not read this file: {str(e)}")
    else:
        raw_text = (text or "").strip()
        if len(raw_text) < 50:
            raise HTTPException(400, "Resume text is too short. Please provide more content.")
        if len(raw_text) > 100000:
            raise HTTPException(400, "Resume text is too long. Please keep it under 100,000 characters.")

    if text_only:
        return UploadResponse(resume_data=None, raw_text=raw_text)

    # Use AI to parse into structured format
    try:
        parse_start = perf_counter()
        with _use_request_model(selected_model_id, credentials) as model_entry:
            if model_entry and model_entry.get("provider") == "browser":
                raise HTTPException(
                    400,
                    "Browser-local models extract the resume in the browser. "
                    "Call upload with text_only=true and parse the result locally.",
                )
            resume_data = await ai_engine.extract_resume_data(raw_text)
        _log_stage(
            logger,
            "resume_parse_completed",
            endpoint="/api/resume/upload",
            resume_tokens=_estimate_tokens(raw_text),
            parse_time_ms=_stage_ms(parse_start),
        )
    except HTTPException:
        raise
    except Exception as e:
        _log_stage(
            logger,
            "resume_parse_failed",
            endpoint="/api/resume/upload",
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"AI extraction failed: {str(e)}")

    return UploadResponse(resume_data=resume_data, raw_text=raw_text)


@router.post("/generate", response_model=GenerateResponse)
async def generate_resume(request: GenerateRequest, http_request: Request):
    """
    The main pipeline: optimize resume for JD, inject into template, generate PDF.
    This version is optimized for stability and correct data handling.
    """
    credentials = _credentials_from_request(http_request)
    ai_engine.start_llm_usage()
    logger = get_logger("resumeai.resume")
    jd_tokens = _estimate_tokens(request.job_description)
    resume_tokens = _estimate_tokens(request.resume_data.model_dump_json())

    # Step 1: Analyze the job description
    try:
        jd_start = perf_counter()
        jd_analysis = await _get_jd_analysis(request, credentials)
        _log_stage(
            logger,
            "jd_analysis_completed",
            endpoint="/api/resume/generate",
            jd_tokens=jd_tokens,
            jd_time_ms=_stage_ms(jd_start),
        )
    except Exception as e:
        _log_stage(
            logger,
            "jd_analysis_failed",
            endpoint="/api/resume/generate",
            jd_tokens=jd_tokens,
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"JD analysis failed: {str(e)}")

    resume_with_links = _apply_project_links(request.resume_data, request.project_link_mappings)

    # Step 2: Optimize resume content
    # We use request.resume_data which is already available from the upload step
    try:
        optimize_start = perf_counter()
        optimized = await _get_optimized_result(
            request, resume_with_links, jd_analysis, credentials
        )
        _log_stage(
            logger,
            "resume_optimization_completed",
            endpoint="/api/resume/generate",
            **get_llm_metadata(),
            prompt_version=ai_engine.PROMPT_VERSION,
            resume_tokens=resume_tokens,
            jd_tokens=jd_tokens,
            generation_time_ms=_stage_ms(optimize_start),
        )
    except Exception as e:
        _log_stage(
            logger,
            "resume_optimization_failed",
            endpoint="/api/resume/generate",
            provider=ai_engine.AI_PROVIDER,
            prompt_version=ai_engine.PROMPT_VERSION,
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"Resume optimization failed: {str(e)}")

    # Step 3: Render the template and fit the PDF to exactly one page.
    try:
        render_start = perf_counter()
        optimized.resume = _sync_project_links(resume_with_links, optimized.resume, request.project_link_mappings)
        pdf_bytes, printed_resume, layout_notes = await page_fitter.render_one_page_resume(
            optimized.resume,
            request.template_id,
            request.custom_html if request.template_id == "custom" else None,
        )
        optimized.resume = printed_resume
        optimized.layout_notes = layout_notes
        _log_stage(
            logger,
            "template_render_completed",
            endpoint="/api/resume/generate",
            template_id=request.template_id,
            page_count=page_fitter.count_pdf_pages(pdf_bytes),
            layout_notes=layout_notes,
            render_time_ms=_stage_ms(render_start),
        )
    except Exception as e:
        _log_stage(
            logger,
            "template_render_failed",
            endpoint="/api/resume/generate",
            template_id=request.template_id,
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"Template rendering failed: {str(e)}")

    # Step 4: PDF is already generated above; keep a log entry for parity.
    _log_stage(
        logger,
        "pdf_generation_completed",
        endpoint="/api/resume/generate",
        pdf_bytes=len(pdf_bytes),
    )

    # Step 5: Optional cover letter
    cover_letter = None
    cover_letter_error = None
    cover_letter_pdf_bytes = None
    if request.include_cover_letter:
        try:
            cover_start = perf_counter()
            cover_letter = await _get_cover_letter(
                request, optimized.resume, jd_analysis, credentials
            )
            _log_stage(
                logger,
                "cover_letter_completed",
                endpoint="/api/resume/generate",
                cover_letter_time_ms=_stage_ms(cover_start),
                cover_letter_chars=len(cover_letter),
            )
        except Exception as e:
            cover_letter_error = str(e)
            _log_stage(
                logger,
                "cover_letter_failed",
                endpoint="/api/resume/generate",
                error_type=categorize_error(e),
            )

        if cover_letter:
            try:
                cover_html = template_engine.render_cover_letter(
                    optimized.resume,
                    cover_letter,
                    job_title=jd_analysis.job_title,
                    company=jd_analysis.company,
                )
                cover_letter_pdf_bytes = await page_fitter.render_single_page_pdf(cover_html)
            except Exception as e:
                cover_letter_error = f"Cover letter PDF failed: {str(e)}"
                _log_stage(
                    logger,
                    "cover_letter_pdf_failed",
                    endpoint="/api/resume/generate",
                    error_type=categorize_error(e),
                )

    # Step 6: Editable DOCX export
    docx_bytes = None
    try:
        docx_start = perf_counter()
        docx_bytes = docx_generator.generate_resume_docx(optimized.resume)
        _log_stage(
            logger,
            "docx_generation_completed",
            endpoint="/api/resume/generate",
            docx_time_ms=_stage_ms(docx_start),
            docx_bytes=len(docx_bytes),
        )
    except Exception as e:
        _log_stage(
            logger,
            "docx_generation_failed",
            endpoint="/api/resume/generate",
            error_type=categorize_error(e),
        )

    # Step 7: Build and return the final response
    return await _build_generation_response(
        resume_with_links,
        optimized,
        jd_analysis,
        request.job_description,
        pdf_bytes=pdf_bytes,
        user_context=request.user_context,
        confirmed_skills=request.confirmed_skills,
        template_id=request.template_id,
        cover_letter=cover_letter,
        cover_letter_error=cover_letter_error,
        cover_letter_pdf_bytes=cover_letter_pdf_bytes,
        docx_bytes=docx_bytes,
    )


@router.post("/generate/stream")
async def generate_resume_stream(request: GenerateRequest, http_request: Request):
    """
    Stream real generation progress events and finish with the generate result.
    """
    credentials = _credentials_from_request(http_request)
    logger = get_logger("resumeai.resume")
    jd_tokens = _estimate_tokens(request.job_description)

    async def event_stream():
        ai_engine.start_llm_usage()
        try:
            yield _sse_event(
                "status",
                {
                    "stage": "analyzing_jd",
                    "message": "Analyzing job description...",
                    "progress": 15,
                },
            )
            jd_start = perf_counter()
            jd_analysis = await _get_jd_analysis(request, credentials)
            _log_stage(
                logger,
                "jd_analysis_completed",
                endpoint="/api/resume/generate/stream",
                jd_tokens=jd_tokens,
                jd_time_ms=_stage_ms(jd_start),
            )
            resume_with_links = _apply_project_links(request.resume_data, request.project_link_mappings)

            yield _sse_event(
                "status",
                {
                    "stage": "optimizing_resume",
                    "message": "Optimizing resume content...",
                    "progress": 45,
                },
            )
            opt_start = perf_counter()
            optimized = await _get_optimized_result(
                request, resume_with_links, jd_analysis, credentials
            )
            _log_stage(
                logger,
                "resume_optimization_completed",
                endpoint="/api/resume/generate/stream",
                **get_llm_metadata(),
                prompt_version=ai_engine.PROMPT_VERSION,
                generation_time_ms=_stage_ms(opt_start),
            )
            optimized.resume = _sync_project_links(resume_with_links, optimized.resume, request.project_link_mappings)

            cover_letter = None
            cover_letter_error = None
            cover_letter_pdf_bytes = None
            if request.include_cover_letter:
                yield _sse_event(
                    "status",
                    {
                        "stage": "writing_cover_letter",
                        "message": "Writing cover letter...",
                        "progress": 62,
                    },
                )
                try:
                    cover_start = perf_counter()
                    cover_letter = await _get_cover_letter(
                        request, optimized.resume, jd_analysis, credentials
                    )
                    _log_stage(
                        logger,
                        "cover_letter_completed",
                        endpoint="/api/resume/generate/stream",
                        cover_letter_time_ms=_stage_ms(cover_start),
                        cover_letter_chars=len(cover_letter),
                    )
                except Exception as e:
                    cover_letter_error = str(e)
                    _log_stage(
                        logger,
                        "cover_letter_failed",
                        endpoint="/api/resume/generate/stream",
                        error_type=categorize_error(e),
                    )

            yield _sse_event(
                "status",
                {
                    "stage": "rendering_template",
                    "message": "Building your one-page resume...",
                    "progress": 70,
                },
            )
            pdf_start = perf_counter()
            pdf_bytes, printed_resume, layout_notes = await page_fitter.render_one_page_resume(
                optimized.resume,
                request.template_id,
                request.custom_html if request.template_id == "custom" else None,
            )
            optimized.resume = printed_resume
            optimized.layout_notes = layout_notes
            _log_stage(
                logger,
                "pdf_generation_completed",
                endpoint="/api/resume/generate/stream",
                page_count=page_fitter.count_pdf_pages(pdf_bytes),
                layout_notes=layout_notes,
                pdf_time_ms=_stage_ms(pdf_start),
                pdf_bytes=len(pdf_bytes),
            )

            if cover_letter:
                yield _sse_event(
                    "status",
                    {
                        "stage": "generating_cover_letter",
                        "message": "Creating cover letter PDF...",
                        "progress": 92,
                    },
                )
                try:
                    cover_html = template_engine.render_cover_letter(
                        optimized.resume,
                        cover_letter,
                        job_title=jd_analysis.job_title,
                        company=jd_analysis.company,
                    )
                    cover_letter_pdf_bytes = await page_fitter.render_single_page_pdf(cover_html)
                except Exception as e:
                    cover_letter_error = f"Cover letter PDF failed: {str(e)}"
                    _log_stage(
                        logger,
                        "cover_letter_pdf_failed",
                        endpoint="/api/resume/generate/stream",
                        error_type=categorize_error(e),
                    )

            docx_bytes = None
            try:
                docx_bytes = docx_generator.generate_resume_docx(optimized.resume)
                _log_stage(
                    logger,
                    "docx_generation_completed",
                    endpoint="/api/resume/generate/stream",
                    docx_bytes=len(docx_bytes),
                )
            except Exception as e:
                _log_stage(
                    logger,
                    "docx_generation_failed",
                    endpoint="/api/resume/generate/stream",
                    error_type=categorize_error(e),
                )

            response_data = await _build_generation_response(
                resume_with_links,
                optimized,
                jd_analysis,
                request.job_description,
                pdf_bytes=pdf_bytes,
                user_context=request.user_context,
                confirmed_skills=request.confirmed_skills,
                template_id=request.template_id,
                cover_letter=cover_letter,
                cover_letter_error=cover_letter_error,
                cover_letter_pdf_bytes=cover_letter_pdf_bytes,
                docx_bytes=docx_bytes,
            )

            yield _sse_event(
                "status",
                {
                    "stage": "complete",
                    "message": "Resume ready.",
                    "progress": 100,
                },
            )
            yield _sse_event("result", response_data)
        except Exception as e:
            _log_stage(
                logger,
                "stream_generation_failed",
                endpoint="/api/resume/generate/stream",
                error_type=categorize_error(e),
            )
            yield _sse_event("error", {"message": str(e)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/clone-layout")
async def clone_layout(
    file: UploadFile = File(...),
):
    """
    Upload a resume image/PDF to clone its layout using AI Vision.
    Returns generated HTML template string.
    """
    filename = file.filename.lower()
    file_bytes = await file.read()

    if len(file_bytes) > 10 * 1024 * 1024:  # 10MB limit
        raise HTTPException(400, "File too large. Maximum 10MB.")

    # Determine if it's an image or PDF
    if filename.endswith(".pdf"):
        # Convert PDF to image first
        try:
            image_bytes = await ai_cloner.convert_pdf_to_image(file_bytes)
            mime_type = "image/png"
        except Exception as e:
            raise HTTPException(500, f"PDF to image conversion failed: {str(e)}")
    elif filename.endswith((".png", ".jpg", ".jpeg", ".webp")):
        image_bytes = file_bytes
        if filename.endswith(".png"):
            mime_type = "image/png"
        elif filename.endswith(".webp"):
            mime_type = "image/webp"
        else:
            mime_type = "image/jpeg"
    else:
        raise HTTPException(400, "Unsupported file format. Use PNG, JPG, or PDF.")

    # Use AI Vision to clone the layout
    try:
        html_template = await ai_cloner.clone_layout_from_image(image_bytes, mime_type)
    except Exception as e:
        raise HTTPException(500, f"Layout cloning failed: {str(e)}")

    return {"html_template": html_template}


@router.post("/preview", response_model=PreviewResponse)
async def preview_resume(request: GenerateRequest, http_request: Request):
    """
    Generate HTML preview without creating PDF.
    Faster for live preview in the browser.
    """
    credentials = _credentials_from_request(http_request)
    ai_engine.start_llm_usage()
    logger = get_logger("resumeai.resume")
    # Analyze & optimize
    try:
        jd_analysis = await _get_jd_analysis(request, credentials)
        resume_with_links = _apply_project_links(request.resume_data, request.project_link_mappings)
        optimized = await _get_optimized_result(
            request, resume_with_links, jd_analysis, credentials
        )
    except Exception as e:
        _log_stage(
            logger,
            "preview_failed",
            endpoint="/api/resume/preview",
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"Optimization failed: {str(e)}")

    # Render HTML
    try:
        optimized.resume = _sync_project_links(resume_with_links, optimized.resume, request.project_link_mappings)
        if request.template_id == "custom" and request.custom_html:
            html = template_engine.render_custom_template(
                request.custom_html, optimized.resume
            )
        else:
            html = template_engine.render_template(
                request.template_id, optimized.resume
            )
    except Exception as e:
        _log_stage(
            logger,
            "preview_render_failed",
            endpoint="/api/resume/preview",
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"Template rendering failed: {str(e)}")

    response_data = await _build_generation_response(
        resume_with_links,
        optimized,
        jd_analysis,
        request.job_description,
        user_context=request.user_context,
        confirmed_skills=request.confirmed_skills,
        template_id=request.template_id,
    )
    response_data["html"] = html
    return response_data

@router.post("/match")
async def match_resume(request: GenerateRequest, http_request: Request):
    """Fast endpoint: Only calculates the match score without generating a PDF or rewriting."""
    credentials = _credentials_from_request(http_request)
    ai_engine.start_llm_usage()
    logger = get_logger("resumeai.resume")
    try:
        # 1. Analyze the JD
        jd_analysis = await _get_jd_analysis(request, credentials)
        
        # 2. Evaluate the Master Resume against the JD (Pass original_resume for both)
        evaluation = await evaluator.compute_resume_evaluation(
            original_resume=request.resume_data,
            optimized_resume=request.resume_data, # Use the same resume, no tailoring
            jd_analysis=jd_analysis,
            llm_score=0,
            user_context=request.user_context or "",
        )
        
        return {"evaluation": evaluation, "usage": ai_engine.get_llm_usage()}
    except Exception as e:
        _log_stage(
            logger,
            "match_failed",
            endpoint="/api/resume/match",
            error_type=categorize_error(e),
        )
        raise HTTPException(500, f"Match calculation failed: {str(e)}")
