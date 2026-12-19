"""AI model catalog and prompt builder endpoints.

The catalog lets the UI offer hosted provider models and open-source models
that download and run locally in the browser. The prompt endpoint returns the
exact prompts used by the server pipeline so browser-local inference produces
the same structured inputs as server-side generation.
"""

from fastapi import APIRouter, HTTPException, Request

from models.schemas import PromptRequest, PromptResponse
from services import ai_engine, model_registry

router = APIRouter(prefix="/api/ai", tags=["ai"])


def _credentials_from_request(request: Request) -> dict:
    try:
        return ai_engine.parse_credentials_header(request.headers.get("x-ai-credentials"))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/models")
async def list_models(request: Request):
    """List selectable server and browser-local models with availability."""
    credentials = _credentials_from_request(request)
    with ai_engine.use_request_credentials(credentials):
        catalog = model_registry.list_models()
    catalog["prompt_version"] = ai_engine.PROMPT_VERSION
    return catalog


@router.post("/prompts", response_model=PromptResponse)
async def build_prompt(prompt_request: PromptRequest, request: Request):
    """Return the system/user prompt for one pipeline stage."""
    credentials = _credentials_from_request(request)
    kind = (prompt_request.kind or "").strip().lower()
    with ai_engine.use_request_credentials(credentials):
        model = None
        if prompt_request.model_id:
            model = model_registry.get_model(prompt_request.model_id)
            if model is None:
                raise HTTPException(400, f"Unknown model: {prompt_request.model_id}")
        compact = bool(
            prompt_request.compact
            or (model is not None and model.get("provider") in ("browser", "local"))
        )
        if kind == "extract":
            raw_text = (prompt_request.raw_text or "").strip()
            if len(raw_text) < 20:
                raise HTTPException(400, "Resume text is too short to extract.")
            system_prompt, user_prompt = ai_engine.build_extract_prompts(raw_text)
            temperature, max_tokens = 0.1, (1800 if compact else 4096)
        elif kind == "jd":
            job_description = (prompt_request.job_description or "").strip()
            if len(job_description) < 20:
                raise HTTPException(400, "Job description is too short to analyze.")
            system_prompt, user_prompt = ai_engine.build_jd_prompts(job_description)
            temperature, max_tokens = 0.1, (900 if compact else 2048)
        elif kind == "optimize":
            if prompt_request.resume_data is None:
                raise HTTPException(400, "resume_data is required for optimization prompts.")
            if prompt_request.jd_analysis is None:
                raise HTTPException(400, "jd_analysis is required for optimization prompts.")
            if not (prompt_request.job_description or "").strip():
                raise HTTPException(400, "job_description is required for optimization prompts.")
            system_prompt, user_prompt = ai_engine.build_optimize_prompts(
                prompt_request.resume_data,
                prompt_request.jd_analysis,
                prompt_request.job_description,
                prompt_request.user_context,
                prompt_request.confirmed_skills,
                compact=compact,
            )
            temperature, max_tokens = 0.1, (1600 if compact else 4096)
        elif kind == "cover_letter":
            if prompt_request.resume_data is None:
                raise HTTPException(400, "resume_data is required for cover letter prompts.")
            if prompt_request.jd_analysis is None:
                raise HTTPException(400, "jd_analysis is required for cover letter prompts.")
            if not (prompt_request.job_description or "").strip():
                raise HTTPException(400, "job_description is required for cover letter prompts.")
            system_prompt, user_prompt = ai_engine.build_cover_letter_prompts(
                prompt_request.resume_data,
                prompt_request.jd_analysis,
                prompt_request.job_description,
                prompt_request.user_context,
                compact=compact,
            )
            temperature, max_tokens = 0.3, (512 if compact else 1024)
        else:
            raise HTTPException(400, "Unknown prompt kind. Use extract, jd, optimize, or cover_letter.")

    return PromptResponse(
        kind=kind,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        compact=compact,
        response_format="json",
    )
