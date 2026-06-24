"""
AI Engine Service — The Brain.
Handles resume extraction, JD analysis, and optimization.

Provider priority (automatic fallback):
  1. Azure OpenAI  (primary)
  2. Mistral AI    (fallback when Azure quota is exhausted / unavailable)

Maintenance mode:
  Set  MAINTENANCE_MODE=true  in .env to serve the maintenance page
  globally without touching any other code.
"""

import json
import os
import hashlib
from collections import OrderedDict
from openai import AsyncAzureOpenAI, RateLimitError, APIStatusError
from dotenv import load_dotenv
from models.schemas import ResumeData, JDAnalysis, OptimizedResult

load_dotenv()

# ── Maintenance flag ──────────────────────────────────────────────────────────
# Set MAINTENANCE_MODE=true in your .env to take the site offline gracefully.
MAINTENANCE_MODE: bool = os.getenv("MAINTENANCE_MODE", "false").lower() == "true"

# ── Cache ─────────────────────────────────────────────────────────────────────
_resume_cache: OrderedDict[str, dict] = OrderedDict()
_jd_cache: OrderedDict[str, dict] = OrderedDict()
CACHE_MAXSIZE = int(os.getenv("AI_CACHE_MAXSIZE", "100"))

# ── Azure client (lazy) ───────────────────────────────────────────────────────
_azure_client: AsyncAzureOpenAI | None = None
AZURE_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT")

def _get_azure_client() -> AsyncAzureOpenAI:
    global _azure_client
    if _azure_client is None:
        _azure_client = AsyncAzureOpenAI(
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        )
    return _azure_client


# ── Mistral client (lazy, via openai-compatible SDK) ─────────────────────────
# Mistral exposes an OpenAI-compatible /v1/chat/completions endpoint.
# pip install mistralai   OR just use httpx directly — we use httpx here
# so you don't need an extra package.
import httpx

MISTRAL_API_KEY  = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL    = os.getenv("MISTRAL_MODEL", "mistral-small-latest")
MISTRAL_ENDPOINT = "https://api.mistral.ai/v1/chat/completions"

_mistral_available: bool = bool(MISTRAL_API_KEY)

# ── Provider mode ─────────────────────────────────────────────────────────────
# AI_PROVIDER controls which LLM is used:
#   "azure"          → Azure only, no fallback (default when Azure has balance)
#   "mistral"        → Mistral only, Azure is never touched
#   "azure_fallback" → Try Azure first, fall back to Mistral on quota/errors
#
# Set in .env:
#   AI_PROVIDER=mistral          ← use this while Azure quota is zero
#   AI_PROVIDER=azure_fallback   ← use this normally for resilience
#   AI_PROVIDER=azure            ← use this if you want Azure-only strict mode
AI_PROVIDER: str = os.getenv("AI_PROVIDER", "azure_fallback").lower()


async def _call_mistral(system_prompt: str, user_prompt: str) -> str:
    """Call Mistral API using its OpenAI-compatible endpoint."""
    if not MISTRAL_API_KEY:
        raise RuntimeError("Mistral API key not configured.")

    payload = {
        "model": MISTRAL_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        "max_tokens": 4096,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {MISTRAL_API_KEY}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(MISTRAL_ENDPOINT, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


# ── Unified LLM caller with fallback ─────────────────────────────────────────
async def _call_llm(system_prompt: str, user_prompt: str, temperature: float | None = None) -> str:
    """
    Unified LLM caller — behaviour is controlled by AI_PROVIDER in .env:

      "mistral"        → Mistral only (use while Azure quota is zero)
      "azure"          → Azure only, raises immediately on any failure
      "azure_fallback" → Azure first, Mistral on quota/error (default)
    """
    provider = AI_PROVIDER

    # ── Mistral-only mode ────────────────────────────────────────────────────
    if provider == "mistral":
        if not _mistral_available:
            raise RuntimeError(
                "AI_PROVIDER=mistral but MISTRAL_API_KEY is not set in .env."
            )
        print("[AI Engine] Mode: Mistral-only")
        return await _call_mistral(system_prompt, user_prompt)

    # ── Azure-only mode ───────────────────────────────────────────────────────
    if provider == "azure":
        print("[AI Engine] Mode: Azure-only")
        client = _get_azure_client()
        request_args = {
            "model": AZURE_DEPLOYMENT,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            "max_completion_tokens": 4096,
            "response_format": {"type": "json_object"},
        }
        if temperature is not None:
            request_args["temperature"] = temperature
        response = await client.chat.completions.create(**request_args)
        return response.choices[0].message.content

    # ── Azure-with-Mistral-fallback mode (default) ────────────────────────────
    print("[AI Engine] Mode: Azure → Mistral fallback")
    try:
        client = _get_azure_client()
        request_args = {
            "model": AZURE_DEPLOYMENT,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            "max_completion_tokens": 4096,
            "response_format": {"type": "json_object"},
        }
        if temperature is not None:
            request_args["temperature"] = temperature
        response = await client.chat.completions.create(**request_args)
        return response.choices[0].message.content

    except (RateLimitError, APIStatusError) as azure_err:
        print(f"[AI Engine] Azure failed ({azure_err}), switching to Mistral…")
    except Exception as azure_err:
        print(f"[AI Engine] Azure unexpected error ({azure_err}), switching to Mistral…")

    if not _mistral_available:
        raise RuntimeError(
            "Azure quota exhausted and MISTRAL_API_KEY is not set. "
            "Add it to .env or set AI_PROVIDER=mistral."
        )
    try:
        result = await _call_mistral(system_prompt, user_prompt)
        print("[AI Engine] Mistral fallback succeeded.")
        return result
    except Exception as mistral_err:
        raise RuntimeError(
            f"Both providers failed. Last Mistral error: {mistral_err}"
        )


# ── Cache helpers ─────────────────────────────────────────────────────────────
def _hash_text(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _cache_get(cache: OrderedDict[str, dict], key: str) -> dict | None:
    value = cache.get(key)
    if value is None:
        return None
    cache.move_to_end(key)
    return value


def _cache_set(cache: OrderedDict[str, dict], key: str, value: dict) -> None:
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > CACHE_MAXSIZE:
        cache.popitem(last=False)


# ── JSON helpers ──────────────────────────────────────────────────────────────
def _string_or_default(value, default: str = "") -> str:
    if isinstance(value, str):
        return value.strip()
    return default


def _list_of_strings(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _load_llm_json(result_json: str) -> dict:
    """Parse LLM JSON even if it is wrapped in markdown fences."""
    clean_json = result_json.strip()
    if clean_json.startswith("```"):
        lines = clean_json.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        clean_json = "\n".join(lines).strip()

    try:
        data = json.loads(clean_json)
    except json.JSONDecodeError:
        start = clean_json.find("{")
        end = clean_json.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        data = json.loads(clean_json[start : end + 1])

    if not isinstance(data, dict):
        raise ValueError("LLM response must be a JSON object.")
    return data


# ── Normalizers (unchanged from original) ─────────────────────────────────────
def _normalize_resume_payload(data: dict) -> dict:
    experience = []
    for item in data.get("experience") or []:
        if not isinstance(item, dict):
            continue
        experience.append({
            "job_title": _string_or_default(item.get("job_title"), "Unknown Role"),
            "company":   _string_or_default(item.get("company"),   "Unknown Company"),
            "location":  _string_or_default(item.get("location"))  or None,
            "start_date":_string_or_default(item.get("start_date"),"Unknown"),
            "end_date":  _string_or_default(item.get("end_date"),  "Unknown"),
            "bullets":   _list_of_strings(item.get("bullets")),
        })

    key_projects = []
    for item in data.get("key_projects") or []:
        if not isinstance(item, dict):
            continue
        key_projects.append({
            "name":        _string_or_default(item.get("name"),  "Untitled Project"),
            "tech_stack":  _string_or_default(item.get("tech_stack")) or None,
            "description": _string_or_default(item.get("description")),
            "bullets":     _list_of_strings(item.get("bullets")),
            "link":        _string_or_default(item.get("link")) or None,
        })

    education = []
    for item in data.get("education") or []:
        if not isinstance(item, dict):
            continue
        education.append({
            "degree":      _string_or_default(item.get("degree"),      "Unknown Degree"),
            "institution": _string_or_default(item.get("institution"), "Unknown Institution"),
            "location":    _string_or_default(item.get("location"))    or None,
            "start_date":  _string_or_default(item.get("start_date"))  or None,
            "end_date":    _string_or_default(item.get("end_date"))     or None,
            "gpa":         _string_or_default(item.get("gpa"))         or None,
            "highlights":  _list_of_strings(item.get("highlights")),
        })

    return {
        "name":            _string_or_default(data.get("name"), "Unknown Candidate"),
        "email":           _string_or_default(data.get("email"))     or None,
        "phone":           _string_or_default(data.get("phone"))     or None,
        "linkedin":        _string_or_default(data.get("linkedin"))  or None,
        "github":          _string_or_default(data.get("github"))    or None,
        "portfolio":       _string_or_default(data.get("portfolio")) or None,
        "location":        _string_or_default(data.get("location"))  or None,
        "profile_summary": _string_or_default(data.get("profile_summary")),
        "core_skills":     _list_of_strings(data.get("core_skills")),
        "experience":      experience,
        "key_projects":    key_projects,
        "education":       education,
        "achievements":    _list_of_strings(data.get("achievements")),
    }


def _normalize_jd_analysis_payload(data: dict) -> dict:
    min_yoe = data.get("minimum_years_of_experience", 0)
    if not isinstance(min_yoe, int):
        try: min_yoe = int(min_yoe)
        except: min_yoe = 0
    return {
        "job_title":          _string_or_default(data.get("job_title"), "Target Role"),
        "minimum_years_of_experience": min_yoe,
        "company":            _string_or_default(data.get("company")) or None,
        "required_skills":    _list_of_strings(data.get("required_skills")),
        "preferred_skills":   _list_of_strings(data.get("preferred_skills")),
        "key_responsibilities":_list_of_strings(data.get("key_responsibilities")),
        "keywords":           _list_of_strings(data.get("keywords")),
        "tone":               _string_or_default(data.get("tone"), "professional"),
        "seniority":          _string_or_default(data.get("seniority"), "mid"),
        "expanded_keywords":  _list_of_strings(data.get("expanded_keywords")),
        "aliases":            {k: _list_of_strings(v) for k, v in (data.get("aliases") or {}).items()},
        "concept_clusters":   {k: _list_of_strings(v) for k, v in (data.get("concept_clusters") or {}).items()},
    }


def _normalize_optimized_result_payload(data: dict) -> dict:
    match_score = data.get("match_score")
    if not isinstance(match_score, int):
        try:
            match_score = int(match_score)
        except (TypeError, ValueError):
            match_score = 0
    match_score = max(0, min(100, match_score))

    return {
        "resume":           _normalize_resume_payload(data.get("resume") or {}),
        "match_score":      match_score,
        "matched_keywords": _list_of_strings(data.get("matched_keywords")),
        "missing_keywords": _list_of_strings(data.get("missing_keywords")),
        "suggestions":      _list_of_strings(data.get("suggestions")),
        "diff_explanation": _string_or_default(data.get("diff_explanation"), ""),
    }


# ── Public API ────────────────────────────────────────────────────────────────
async def extract_resume_data(raw_text: str) -> ResumeData:
    cache_key = _hash_text(raw_text)
    cached = _cache_get(_resume_cache, cache_key)
    if cached is not None:
        return ResumeData(**cached)

    system_prompt = """You are an expert resume parser. Extract ALL information from the resume text into a structured JSON format.
    
Return a JSON object with EXACTLY these fields:
{
    "name": "Full Name",
    "email": "email@example.com",
    "phone": "+1234567890",
    "linkedin": "linkedin.com/in/...",
    "github": "github.com/...",
    "portfolio": "website.com",
    "location": "City, State",
    "profile_summary": "A professional summary paragraph...",
    "core_skills": ["Skill 1", "Skill 2"],
    "experience": [
        {
            "job_title": "Software Engineer",
            "company": "Company Name",
            "location": "City, State",
            "start_date": "Jan 2022",
            "end_date": "Present",
            "bullets": ["Achievement 1...", "Achievement 2..."]
        }
    ],
    "key_projects": [
        {
            "name": "Project Name",
            "tech_stack": "Python, React, AWS",
            "description": "Brief description",
            "bullets": ["Highlight 1...", "Highlight 2..."],
            "link": "https://..."
        }
    ],
    "education": [
        {
            "degree": "B.Tech in Computer Science",
            "institution": "University Name",
            "location": "City",
            "start_date": "2018",
            "end_date": "2022",
            "gpa": "8.5/10",
            "highlights": ["Dean's List"]
        }
    ],
    "achievements": ["Award 1", "Certification 1"]
}

Rules:
- Extract EVERY piece of information. Do not skip anything.
- If a field is not found, use null for optional fields or empty arrays for lists.
- Keep bullet points concise but complete.
- For skills, extract individual skills as separate items.
- Output ONLY valid JSON. No markdown, no explanations.
- Key project should 3 or 4 that are highly relevant to the job description.
- Make sure the resume should be 2 pages.
- Do not mention projects in achievements. If there is no achievements section, return an empty array.
"""
    user_prompt = f"Parse this resume:\n\n{raw_text}"
    result_json = await _call_llm(system_prompt, user_prompt)
    data = _normalize_resume_payload(_load_llm_json(result_json))
    _cache_set(_resume_cache, cache_key, data)
    return ResumeData(**data)


async def analyze_job_description(jd_text: str) -> JDAnalysis:
    cache_key = _hash_text(jd_text)
    cached = _cache_get(_jd_cache, cache_key)
    if cached is not None:
        return JDAnalysis(**cached)

    system_prompt = """You are an expert job description analyst. Analyze the job description and extract structured information.

Return a JSON object with EXACTLY these fields:
{
    "job_title": "The job title",
    "company": "Company name if mentioned, null otherwise",
    "minimum_years_of_experience": 3 ,
    "required_skills": ["Must-have skill 1", "Must-have skill 2"],
    "preferred_skills": ["Nice-to-have skill 1"],
    "key_responsibilities": ["Responsibility 1"],
    "keywords": ["keyword1", "keyword2"],
    "tone": "formal | startup | technical | creative",
    "seniority": "entry | mid | senior | lead | executive",
    "expanded_keywords": ["synonym1", "synonym2"],
    "aliases": {
        "ml": ["machine learning"],
        "nlp": ["natural language processing"]
    },
    "concept_clusters": {
        "nlp": ["llm", "rag", "transformers", "langchain"],
        "backend": ["fastapi", "flask", "django", "rest api"],
        "databases": ["mysql", "postgresql", "sql"]
    }
}

Rules:
- "keywords" should include ALL important terms an ATS would look for.
- Include both exact terms and common variations.
- Be thorough with keywords — aim for 15-30 keywords.
- Output ONLY valid JSON."""

    user_prompt = f"Analyze this job description:\n\n{jd_text}"
    result_json = await _call_llm(system_prompt, user_prompt)
    data = _normalize_jd_analysis_payload(_load_llm_json(result_json))
    _cache_set(_jd_cache, cache_key, data)
    return JDAnalysis(**data)


async def optimize_resume(
    resume_data: ResumeData,
    jd_analysis: JDAnalysis,
    job_description: str,
) -> OptimizedResult:
    system_prompt = """You are an expert resume optimizer. Tailor a resume to perfectly match a specific job description.

Rules:
- REWRITE bullet points to highlight JD-relevant experiences
- Use ACTION VERBS (Led, Developed, Implemented, Optimized)
- QUANTIFY achievements (%, $, numbers)
- INCORPORATE JD keywords naturally
- REORDER core_skills to front-load JD-relevant skills
- ADAPT profile_summary for this role
- Do NOT fabricate experience or skills
- Keep all factual info (dates, company names) UNCHANGED

Return JSON:
{
    "resume": { ...full optimized ResumeData... },
    "match_score": 85,
    "matched_keywords": ["keyword1", "keyword2"],
    "missing_keywords": ["keyword3"],
    "suggestions": ["Consider adding X certification"],
    "diff_explanation": "Explain in 2-3 lines what improvements were made and why."
}

Output ONLY valid JSON."""

    resume_json      = resume_data.model_dump_json()
    jd_analysis_json = jd_analysis.model_dump_json()

    user_prompt = f"""Resume Data:
{resume_json}

Job Description Analysis:
{jd_analysis_json}

Raw Job Description:
{job_description}

Optimize this resume for the job."""

    result_json = await _call_llm(system_prompt, user_prompt)
    data = _normalize_optimized_result_payload(_load_llm_json(result_json))
    return OptimizedResult(**data)