"""
AI Engine Service — The Brain.
Handles all Azure OpenAI interactions for resume extraction, JD analysis, and optimization.
Uses GPT-5.3-chat via Azure OpenAI.
"""

import json
import os
import hashlib
from collections import OrderedDict
from openai import AsyncAzureOpenAI
from dotenv import load_dotenv
from models.schemas import ResumeData, JDAnalysis, OptimizedResult

load_dotenv()

# Lazy singleton — avoids module-level initialization issues
_client = None
_resume_cache: OrderedDict[str, dict] = OrderedDict()
_jd_cache: OrderedDict[str, dict] = OrderedDict()
CACHE_MAXSIZE = int(os.getenv("AI_CACHE_MAXSIZE", "100"))

def _get_client() -> AsyncAzureOpenAI:
    global _client
    if _client is None:
        _client = AsyncAzureOpenAI( # Use the Async client
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        )
    return _client

# Make this an async function
async def _call_llm(system_prompt: str, user_prompt: str, temperature: float | None = None) -> str:
    client = _get_client()
    request_args = {
        "model": DEPLOYMENT,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_completion_tokens": 4096,
        "response_format": {"type": "json_object"},
    }
    if temperature is not None:
        request_args["temperature"] = temperature

    # Await the API call so the event loop can handle other users!
    response = await client.chat.completions.create(**request_args) 
    return response.choices[0].message.content

DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-5.3-chat-latest")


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


async def _call_llm(system_prompt: str, user_prompt: str, temperature: float | None = None) -> str:
    """Make a single LLM call and return the response text."""
    client = _get_client()
    request_args = {
        "model": DEPLOYMENT,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_completion_tokens": 4096,
        "response_format": {"type": "json_object"},
    }
    # Some Azure GPT-5 deployments only accept the model default temperature.
    if temperature is not None:
        request_args["temperature"] = temperature

    response = await client.chat.completions.create(**request_args)
    return response.choices[0].message.content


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


def _normalize_resume_payload(data: dict) -> dict:
    """Coerce partial LLM JSON into the stricter ResumeData schema."""
    experience = []
    for item in data.get("experience") or []:
        if not isinstance(item, dict):
            continue
        experience.append(
            {
                "job_title": _string_or_default(item.get("job_title"), "Unknown Role"),
                "company": _string_or_default(item.get("company"), "Unknown Company"),
                "location": _string_or_default(item.get("location")) or None,
                "start_date": _string_or_default(item.get("start_date"), "Unknown"),
                "end_date": _string_or_default(item.get("end_date"), "Unknown"),
                "bullets": _list_of_strings(item.get("bullets")),
            }
        )

    key_projects = []
    for item in data.get("key_projects") or []:
        if not isinstance(item, dict):
            continue
        key_projects.append(
            {
                "name": _string_or_default(item.get("name"), "Untitled Project"),
                "tech_stack": _string_or_default(item.get("tech_stack")) or None,
                "description": _string_or_default(item.get("description")),
                "bullets": _list_of_strings(item.get("bullets")),
                "link": _string_or_default(item.get("link")) or None,
            }
        )

    education = []
    for item in data.get("education") or []:
        if not isinstance(item, dict):
            continue
        education.append(
            {
                "degree": _string_or_default(item.get("degree"), "Unknown Degree"),
                "institution": _string_or_default(item.get("institution"), "Unknown Institution"),
                "location": _string_or_default(item.get("location")) or None,
                "start_date": _string_or_default(item.get("start_date")) or None,
                "end_date": _string_or_default(item.get("end_date")) or None,
                "gpa": _string_or_default(item.get("gpa")) or None,
                "highlights": _list_of_strings(item.get("highlights")),
            }
        )

    return {
        "name": _string_or_default(data.get("name"), "Unknown Candidate"),
        "email": _string_or_default(data.get("email")) or None,
        "phone": _string_or_default(data.get("phone")) or None,
        "linkedin": _string_or_default(data.get("linkedin")) or None,
        "github": _string_or_default(data.get("github")) or None,
        "portfolio": _string_or_default(data.get("portfolio")) or None,
        "location": _string_or_default(data.get("location")) or None,
        "profile_summary": _string_or_default(data.get("profile_summary")),
        "core_skills": _list_of_strings(data.get("core_skills")),
        "experience": experience,
        "key_projects": key_projects,
        "education": education,
        "achievements": _list_of_strings(data.get("achievements")),
    }


def _normalize_jd_analysis_payload(data: dict) -> dict:
    """Coerce partial LLM JSON into the stricter JDAnalysis schema."""
    tone = _string_or_default(data.get("tone"), "professional")
    seniority = _string_or_default(data.get("seniority"), "mid")

    return {
        "job_title": _string_or_default(data.get("job_title"), "Target Role"),
        "company": _string_or_default(data.get("company")) or None,
        "required_skills": _list_of_strings(data.get("required_skills")),
        "preferred_skills": _list_of_strings(data.get("preferred_skills")),
        "key_responsibilities": _list_of_strings(data.get("key_responsibilities")),
        "keywords": _list_of_strings(data.get("keywords")),
        "tone": tone,
        "seniority": seniority,
        "expanded_keywords": _list_of_strings(data.get("expanded_keywords")),
        "aliases": {k: _list_of_strings(v) for k, v in (data.get("aliases") or {}).items()},
        "concept_clusters": {k: _list_of_strings(v) for k, v in (data.get("concept_clusters") or {}).items()},
    }


def _normalize_optimized_result_payload(data: dict) -> dict:
    """Coerce partial LLM JSON into the stricter OptimizedResult schema."""
    match_score = data.get("match_score")
    if not isinstance(match_score, int):
        try:
            match_score = int(match_score)
        except (TypeError, ValueError):
            match_score = 0
    match_score = max(0, min(100, match_score))

    return {
        "resume": _normalize_resume_payload(data.get("resume") or {}),
        "match_score": match_score,
        "matched_keywords": _list_of_strings(data.get("matched_keywords")),
        "missing_keywords": _list_of_strings(data.get("missing_keywords")),
        "suggestions": _list_of_strings(data.get("suggestions")),
        "diff_explanation": _string_or_default(data.get("diff_explanation"), ""),
    }


async def extract_resume_data(raw_text: str) -> ResumeData:
    """
    Parse raw resume text into structured ResumeData JSON using the LLM.
    """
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
    "achievements": ["Award 1", "Certification 1"]- Dont mention projects in achievements. If there is no achievements section in the resume, return an empty array.
}

Rules:
- Extract EVERY piece of information. Do not skip anything.
- If a field is not found, use null for optional fields or empty arrays for lists.
- Keep bullet points concise but complete.
- For skills, extract individual skills as separate items.
- Output ONLY valid JSON. No markdown, no explanations.
- Key project should 3 or 4 that highly relevant to the job description.
Make sure the resumme should 2 pages
"""

    user_prompt = f"Parse this resume:\n\n{raw_text}"
    
    result_json = await _call_llm(system_prompt, user_prompt)
    data = _normalize_resume_payload(_load_llm_json(result_json))
    _cache_set(_resume_cache, cache_key, data)
    return ResumeData(**data)


async def analyze_job_description(jd_text: str) -> JDAnalysis:
    """
    Analyze a job description to extract key requirements, skills, and keywords.
    """
    cache_key = _hash_text(jd_text)
    cached = _cache_get(_jd_cache, cache_key)
    if cached is not None:
        return JDAnalysis(**cached)

    system_prompt = """You are an expert job description analyst. Analyze the job description and extract structured information.

Return a JSON object with EXACTLY these fields:
{
    "job_title": "The job title",
    "company": "Company name if mentioned, null otherwise",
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
- Include both exact terms and common variations (e.g., "ML" and "Machine Learning").
- Be thorough with keywords — aim for 15-30 keywords.
- "expanded_keywords": expand JD keywords with synonyms and related terms but DO NOT invent unrelated skills.
- "aliases": provide a mapping of abbreviations or terms to their aliases.
- "concept_clusters": group related JD keywords into domain clusters. Each cluster name maps to a list of related terms. Only create clusters for terms actually in this JD.
- Output ONLY valid JSON."""

    user_prompt = f"Analyze this job description:\n\n{jd_text}"
    
    result_json = await _call_llm(system_prompt, user_prompt)
    data = _normalize_jd_analysis_payload(_load_llm_json(result_json))
    _cache_set(_jd_cache, cache_key, data)
    return JDAnalysis(**data)


async def optimize_resume(
    resume_data: ResumeData,
    jd_analysis: JDAnalysis,
    job_description: str
) -> OptimizedResult:
    """
    The core magic: optimize resume content to match the job description.
    """
    system_prompt = """You are an expert resume optimizer. Tailor a resume to perfectly match a specific job description.

You will receive the candidate's resume data, JD analysis, and raw JD text.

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

    resume_json = resume_data.model_dump_json()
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
