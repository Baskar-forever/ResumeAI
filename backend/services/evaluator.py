"""
Deterministic resume evaluation and diff summaries.

Hybrid keyword analysis with:
- Static base concept map + dynamic LLM concept clusters (merged)
- Concept coverage upgrade (deep domain match → higher score)
- JD structure awareness (REQUIRED / RESPONSIBILITY / BONUS weighting)
- Missing-required penalty
- Impact-annotated diff generation
"""

from __future__ import annotations

import math
import os
import re
from typing import Any
import datetime
from dotenv import load_dotenv
from openai import AsyncAzureOpenAI

from models.schemas import JDAnalysis, ResumeData
from services import skill_guard

load_dotenv()

_NORMALIZE_PATTERN = re.compile(r"[^a-z0-9+#./& -]+")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_TOKEN_PATTERN = re.compile(r"[a-z0-9+#./&-]+")
_MONTH_PATTERN = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b", re.I)
_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")

_client: AsyncAzureOpenAI | None = None

# ===================================================================
# Tuning knobs — adjust these after running the test suite
# ===================================================================

SECTION_WEIGHTS = {"experience": 1.0, "project": 0.9, "skills": 0.8, "summary": 0.4}

EVIDENCE_MULTIPLIERS = {"experience": 1.0, "project": 0.95, "skills": 0.9, "summary": 0.6}

MATCH_SCORES = {"exact": 1.0, "alias": 0.94, "concept": 0.9, "semantic": 0.64}

CONCEPT_COVERAGE_THRESHOLD = 2   # ≥ N members matched → upgrade
CONCEPT_UPGRADED_SCORE = 0.96    # upgraded concept score

IMPORTANCE_WEIGHTS = {"required": 1.0, "responsibility": 0.8, "bonus": 0.3}

MISSING_REQUIRED_PENALTY_PER_SKILL = 2.0  # percent per missing required skill

WEAK_MATCH_PENALTY = 0.4
SUMMARY_ONLY_PENALTY = 0.75
SEMANTIC_ONLY_PENALTY = 0.5
HARD_REQUIRED_CAP_PER_MISSING = 3

MONTH_LOOKUP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

# ===================================================================
# Base concept map — static domain knowledge
# ===================================================================

BASE_CONCEPT_MAP: dict[str, list[str]] = {
    "nlp": [
        "natural language processing", "llm", "large language model",
        "large language models", "rag", "retrieval augmented generation",
        "langchain", "llamaindex", "llama index", "transformers",
        "hugging face", "huggingface", "bert", "gpt", "text generation",
        "text classification", "sentiment analysis", "named entity recognition",
        "ner", "spacy", "nltk", "tokenization", "word embeddings",
        "sentence transformers", "openai", "chatgpt",
        "prompt engineering", "fine-tuning", "fine tuning",
    ],
    "machine learning": [
        "ml", "deep learning", "dl", "neural network", "neural networks",
        "supervised learning", "unsupervised learning",
        "reinforcement learning", "model training", "model evaluation",
        "scikit-learn", "sklearn", "xgboost", "random forest",
        "regression", "classification", "clustering",
        "feature engineering", "hyperparameter tuning",
        "tensorflow", "pytorch", "keras",
    ],
    "generative ai": [
        "gen ai", "genai", "generative artificial intelligence",
        "llm", "large language model", "chatgpt", "gpt", "openai",
        "stable diffusion", "diffusion models", "text to image",
        "prompt engineering", "ai agents", "agents", "autogen",
        "crewai", "crew ai",
    ],
    "computer vision": [
        "cv", "image classification", "object detection", "yolo",
        "image segmentation", "opencv", "convolutional neural network",
        "cnn", "image processing",
    ],
    "backend": [
        "fastapi", "flask", "django", "rest api", "restful",
        "api development", "microservices", "server-side",
        "express", "node.js", "spring boot",
    ],
    "python": [
        "python3", "python 3", "python programming", "pydantic",
        "asyncio", "uvicorn",
    ],
    "databases": [
        "mysql", "postgresql", "postgres", "sql", "sqlite",
        "mongodb", "nosql", "redis", "database management",
        "data modeling", "orm", "sqlalchemy",
    ],
    "vector databases": [
        "vector db", "vector database", "faiss", "qdrant",
        "pinecone", "weaviate", "milvus", "chroma", "chromadb",
        "embeddings", "embedding store", "similarity search",
    ],
    "cloud": [
        "aws", "azure", "gcp", "google cloud", "cloud computing",
        "cloud infrastructure", "cloud services",
    ],
    "devops": [
        "docker", "kubernetes", "k8s", "ci/cd", "ci cd",
        "jenkins", "github actions", "terraform", "ansible",
        "containerization",
    ],
    "ai apis": [
        "openai", "openai api", "chatgpt", "azure openai",
        "anthropic", "claude", "google ai", "gemini",
        "cohere", "ai integration",
    ],
    "data engineering": [
        "etl", "data pipeline", "data pipelines", "apache spark",
        "airflow", "kafka", "data warehouse", "data lake",
        "data processing", "batch processing", "stream processing",
    ],
    "frontend": [
        "react", "reactjs", "react.js", "angular", "vue",
        "vuejs", "vue.js", "javascript", "typescript", "html",
        "css", "tailwind", "next.js", "nextjs",
    ],
    "automation": [
        "selenium", "playwright", "web scraping", "scripting",
        "task automation", "rpa", "robotic process automation",
        "cron", "scheduling", "workflow automation",
    ],
}

# ===================================================================
# Text helpers
# ===================================================================



def _get_client() -> AsyncAzureOpenAI:
    global _client
    if _client is None:
        _client = AsyncAzureOpenAI(
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        )
    return _client


def _normalize_phrase(text: str) -> str:
    if not text:
        return ""
    cleaned = _NORMALIZE_PATTERN.sub(" ", text.lower())
    return _WHITESPACE_PATTERN.sub(" ", cleaned).strip()


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(_normalize_phrase(text)))


def _dedupe_terms(values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values:
        normalized = _normalize_phrase(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(value.strip())
    return deduped


def _infer_date(value: str) -> datetime.date | None:
    if not value:
        return None
    text = value.strip().lower()
    if any(token in text for token in ("present", "current", "now")):
        return datetime.date.today()
    year_match = re.search(r"(19|20)\d{2}", text)
    if not year_match:
        return None
    year = int(year_match.group(0))
    month = 1
    month_match = _MONTH_PATTERN.search(text)
    if month_match:
        month = MONTH_LOOKUP.get(month_match.group(0)[:4], MONTH_LOOKUP.get(month_match.group(0)[:3], 1))
    return datetime.date(year, month, 1)


def _month_delta(start: datetime.date, end: datetime.date) -> int:
    return max(0, (end.year - start.year) * 12 + (end.month - start.month) + 1)


def _experience_months(experience_list) -> int:
    total_months = 0
    for exp in experience_list:
        start = _infer_date(getattr(exp, "start_date", "") or "")
        end = _infer_date(getattr(exp, "end_date", "") or "")
        if start and end:
            total_months += _month_delta(start, end)
        elif start:
            total_months += _month_delta(start, datetime.date.today())
    return total_months


def _contains_phrase(corpus: str, phrase: str) -> bool:
    normalized_corpus = _normalize_phrase(corpus)
    normalized_phrase = _normalize_phrase(phrase)
    if not normalized_corpus or not normalized_phrase:
        return False
    return f" {normalized_phrase} " in f" {normalized_corpus} "


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    if len(v1) != len(v2) or not v1:
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    m1 = math.sqrt(sum(a * a for a in v1))
    m2 = math.sqrt(sum(b * b for b in v2))
    if m1 == 0 or m2 == 0:
        return 0.0
    return dot / (m1 * m2)


def _token_overlap_score(text1: str, text2: str) -> int:
    t1, t2 = _tokenize(text1), _tokenize(text2)
    if not t1 or not t2:
        return 0
    return int(round(len(t1 & t2) / len(t1 | t2) * 100))


async def _semantic_similarity_scores(texts: list[str], reference: str) -> list[int]:
    """Compare several keywords to one reference text with a single embedding call.

    Falls back to token overlap when embeddings are not configured or fail.
    Batching keeps the free tier affordable: one request instead of one per keyword.
    """
    if not texts:
        return []
    if not reference.strip():
        return [0 for _ in texts]

    if _EMBEDDING_DEPLOYMENT:
        try:
            client = _get_client()
            inputs = [(text if text.strip() else " ") for text in texts] + [reference]
            resp = await client.embeddings.create(
                model=_EMBEDDING_DEPLOYMENT,
                input=inputs,
            )
            vectors = [item.embedding for item in resp.data]
            if len(vectors) == len(inputs):
                reference_vector = vectors[-1]
                return [
                    int(round(max(0.0, min(1.0, _cosine_similarity(vector, reference_vector))) * 100))
                    for vector in vectors[:-1]
                ]
        except Exception:
            pass

    return [_token_overlap_score(text, reference) for text in texts]




def _calculate_candidate_yoe(experience_list) -> float:
    """Safely estimates total years of experience from a list of ExperienceItems."""
    return _experience_months(experience_list) / 12.0


def _infer_title_from_experience(experience_list) -> str:
    """Use the candidate's most recent real title instead of guessing from months.

    The old version always said "AI Engineer", which made trust/risk metrics
    wrong for every non-AI resume.
    """
    for exp in experience_list or []:
        title = (getattr(exp, "job_title", "") or "").strip()
        if title and title.lower() not in {"unknown role", "unknown", "n/a"}:
            return title
    return "Professional"


def _normalize_skill_term(value: str) -> str:
    return _normalize_phrase(value)


def _collect_evidence_text(resume: ResumeData) -> str:
    """Text that proves a skill is actually used.

    The skills list itself is intentionally excluded: a skill merely being
    listed is a claim, not evidence. Otherwise every listed skill verifies
    itself and the trust metrics become meaningless.
    """
    parts = [
        resume.profile_summary,
        " ".join(
            f"{exp.job_title} {exp.company} {' '.join(exp.bullets)}"
            for exp in resume.experience
        ),
        " ".join(
            f"{proj.name} {proj.tech_stack or ''} {proj.description} {' '.join(proj.bullets)}"
            for proj in resume.key_projects
        ),
        " ".join(
            f"{edu.degree} {edu.institution} {' '.join(edu.highlights)}"
            for edu in resume.education
        ),
        " ".join(resume.achievements),
    ]
    return " ".join(p for p in parts if p)


def _verify_skills(resume: ResumeData) -> tuple[list[str], list[str]]:
    evidence = _collect_evidence_text(resume)
    verified: list[str] = []
    unsupported: list[str] = []
    seen: set[str] = set()

    for skill in resume.core_skills:
        norm = _normalize_skill_term(skill)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        if _contains_phrase(evidence, skill):
            verified.append(skill)
        else:
            unsupported.append(skill)
    return verified, unsupported

# ===================================================================
# Concept map: merge base + LLM dynamic clusters
# ===================================================================


def _merge_concept_maps(
    llm_clusters: dict[str, list[str]],
) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Merge BASE_CONCEPT_MAP with LLM-provided clusters.

    Returns (merged_map, reverse_map).
    LLM clusters only *extend* the base map — they never override it.
    """
    merged: dict[str, list[str]] = {}
    for concept, members in BASE_CONCEPT_MAP.items():
        merged[concept] = list(members)

    for concept, members in llm_clusters.items():
        nc = _normalize_phrase(concept)
        if nc in merged:
            existing = set(_normalize_phrase(m) for m in merged[nc])
            for m in members:
                nm = _normalize_phrase(m)
                if nm and nm not in existing:
                    merged[nc].append(m)
                    existing.add(nm)
        else:
            merged[nc] = list(members)

    reverse: dict[str, str] = {}
    for concept, members in merged.items():
        nc = _normalize_phrase(concept)
        reverse[nc] = nc
        for member in members:
            nm = _normalize_phrase(member)
            if nm:
                reverse[nm] = nc
    return merged, reverse


def _count_concept_hits(
    concept_name: str,
    merged_map: dict[str, list[str]],
    corpus: str,
) -> int:
    """Count how many members of a concept group appear in the corpus."""
    members = merged_map.get(concept_name, [])
    hits = 0
    for member in members:
        if _contains_phrase(corpus, member):
            hits += 1
    if _contains_phrase(corpus, concept_name):
        hits += 1
    return hits


def _concept_match_in_corpus(
    keyword_normalized: str,
    corpus: str,
    reverse_map: dict[str, str],
    merged_map: dict[str, list[str]],
) -> bool:
    """Check if keyword can be matched via concept mapping.

    Also handles multi-word JD keywords like 'backend development'
    by checking if any concept name is contained in the keyword.
    """
    # Direct lookup
    concept = reverse_map.get(keyword_normalized)

    # Fallback: check if any concept name is a substring of the keyword
    # e.g. 'backend development' contains concept 'backend'
    if not concept:
        for cname in merged_map:
            if cname in keyword_normalized or keyword_normalized in cname:
                concept = cname
                break

    if not concept:
        return False
    members = merged_map.get(concept, [])
    for member in members:
        if _contains_phrase(corpus, member):
            return True
    if _contains_phrase(corpus, concept):
        return True
    return False


# ===================================================================
# Section extraction
# ===================================================================


def _section_texts(resume: ResumeData) -> dict[str, str]:
    return {
        "experience": " ".join(
            f"{i.job_title} {i.company} {' '.join(i.bullets)}"
            for i in resume.experience
        ),
        "project": " ".join(
            f"{i.name} {i.tech_stack or ''} {i.description} {' '.join(i.bullets)}"
            for i in resume.key_projects
        ),
        "skills": " ".join(resume.core_skills),
        "summary": resume.profile_summary,
    }


# ===================================================================
# Classify JD keywords by importance
# ===================================================================


def _classify_jd_keywords(
    jd: JDAnalysis,
) -> list[tuple[str, str]]:
    """Return [(keyword, importance)] with importance in {required, responsibility, bonus}.

    Keywords from required_skills → required
    Keywords from key_responsibilities (extracted) → responsibility
    Keywords from preferred_skills → bonus
    Remaining keywords → required (conservative default)
    """
    seen: set[str] = set()
    classified: list[tuple[str, str]] = []

    for skill in jd.required_skills:
        n = _normalize_phrase(skill)
        if n and n not in seen:
            seen.add(n)
            classified.append((skill.strip(), "required"))

    for kw in jd.keywords:
        n = _normalize_phrase(kw)
        if n and n not in seen:
            seen.add(n)
            classified.append((kw.strip(), "required"))

    for kw in jd.key_responsibilities:
        n = _normalize_phrase(kw)
        if n and n not in seen:
            seen.add(n)
            classified.append((kw.strip(), "responsibility"))

    for skill in jd.preferred_skills:
        n = _normalize_phrase(skill)
        if n and n not in seen:
            seen.add(n)
            classified.append((skill.strip(), "bonus"))

    for kw in jd.expanded_keywords:
        n = _normalize_phrase(kw)
        if n and n not in seen:
            seen.add(n)
            classified.append((kw.strip(), "bonus"))

    return classified


# ===================================================================
# Main scoring engine
# ===================================================================


async def compute_hybrid_keyword_analysis(
    resume: ResumeData,
    jd_analysis: JDAnalysis,
) -> dict[str, Any]:
    """Hybrid keyword analysis with concept mapping, coverage upgrade,
    importance weighting, and missing-required penalty."""

    # 1) Merge concept maps
    merged_map, reverse_map = _merge_concept_maps(jd_analysis.concept_clusters)

    # 2) Classify keywords by importance
    classified = _classify_jd_keywords(jd_analysis)
    if not classified:
        return {
            "score": 0, "fit_level": "Needs Improvement",
            "matched_count": 0, "total_count": 0, "confidence": "Low",
            "matched_keywords": [], "missing_keywords": [], "weak_matches": [],
        }

    # 3) Build alias lookup
    aliases_map: dict[str, list[str]] = {}
    for k, v in jd_analysis.aliases.items():
        nk = _normalize_phrase(k)
        aliases_map[nk] = [_normalize_phrase(a) for a in v]
        for a in v:
            na = _normalize_phrase(a)
            if na not in aliases_map:
                aliases_map[na] = []
            if nk not in aliases_map[na]:
                aliases_map[na].append(nk)

    sections = _section_texts(resume)
    full_text = " ".join(sections.values())

    matched_results: list[dict[str, str]] = []
    missing_keywords: list[str] = []
    weak_matches: list[dict[str, str]] = []
    missing_required_count = 0
    pending_semantic: list[tuple[str, str, str]] = []  # (jd_kw, importance, normalized)

    # Track concept hits for coverage upgrade
    concept_hits: dict[str, int] = {}

    total_weighted = 0.0
    max_possible = 0.0
    weak_penalty = 0.0

    for jd_kw, importance in classified:
        norm_kw = _normalize_phrase(jd_kw)
        if not norm_kw:
            continue

        imp_weight = IMPORTANCE_WEIGHTS.get(importance, 0.8)

        best_score = 0.0
        best_type: str | None = None
        best_source: str | None = None
        search_aliases = set(aliases_map.get(norm_kw, []))

        for source, text in sections.items():
            if not text:
                continue
            match_type: str | None = None
            score = 0.0

            # Exact
            if _contains_phrase(text, norm_kw):
                match_type, score = "exact", MATCH_SCORES["exact"]
            else:
                # Alias
                if any(a and _contains_phrase(text, a) for a in search_aliases):
                    match_type, score = "alias", MATCH_SCORES["alias"]
                elif _concept_match_in_corpus(norm_kw, text, reverse_map, merged_map):
                    match_type, score = "concept", MATCH_SCORES["concept"]

            if match_type:
                weighted = score * SECTION_WEIGHTS[source] * EVIDENCE_MULTIPLIERS[source]
                if weighted > best_score:
                    best_score = weighted
                    best_type = match_type
                    best_source = source

        max_possible += SECTION_WEIGHTS["experience"] * imp_weight

        if best_type:
            # Record concept hit for coverage upgrade
            concept = reverse_map.get(norm_kw)
            if concept and best_type == "concept":
                concept_hits[concept] = concept_hits.get(concept, 0) + 1

            total_weighted += best_score * imp_weight
            matched_results.append({
                "keyword": jd_kw, "type": best_type, "source": best_source,
            })

            if best_source == "summary" and best_type not in ("exact", "alias"):
                weak_matches.append({"keyword": jd_kw, "reason": "only mentioned in summary"})
                weak_penalty += SUMMARY_ONLY_PENALTY
            elif best_source == "skills":
                weak_penalty += WEAK_MATCH_PENALTY
        else:
            pending_semantic.append((jd_kw, importance, norm_kw))

    # 3b) Semantic fallback in one batch (avoids one API call per keyword)
    if pending_semantic and full_text.strip():
        semantic_scores = await _semantic_similarity_scores(
            [item[2] for item in pending_semantic], full_text
        )
        for (jd_kw, importance, _norm_kw), semantic_score in zip(pending_semantic, semantic_scores):
            imp_weight = IMPORTANCE_WEIGHTS.get(importance, 0.8)
            if semantic_score >= 60:
                semantic_weighted = (
                    MATCH_SCORES["semantic"]
                    * SECTION_WEIGHTS["experience"]
                    * EVIDENCE_MULTIPLIERS["summary"]
                )
                total_weighted += semantic_weighted * imp_weight
                matched_results.append({
                    "keyword": jd_kw, "type": "semantic", "source": "experience",
                })
                weak_matches.append({
                    "keyword": jd_kw,
                    "reason": "semantic similarity only, not exact text",
                })
                weak_penalty += SEMANTIC_ONLY_PENALTY
            else:
                missing_keywords.append(jd_kw)
                if importance == "required":
                    missing_required_count += 1
    elif pending_semantic:
        for jd_kw, importance, _norm_kw in pending_semantic:
            missing_keywords.append(jd_kw)
            if importance == "required":
                missing_required_count += 1

    # 4) Concept coverage upgrade
    coverage_bonus = 0.0
    for concept, hit_count in concept_hits.items():
        if hit_count >= CONCEPT_COVERAGE_THRESHOLD:
            upgrade_delta = (CONCEPT_UPGRADED_SCORE - MATCH_SCORES["concept"])
            coverage_bonus += upgrade_delta * hit_count * 0.5

    # 5) Calculate raw score
    raw_score = (total_weighted + coverage_bonus) / max(max_possible, 1) * 100

    # 6) Apply missing-required penalty
    penalty = (
        missing_required_count * MISSING_REQUIRED_PENALTY_PER_SKILL
        + weak_penalty
    )
    final_score = int(round(max(0, min(100, raw_score - penalty))))

    if missing_required_count > 0:
        final_score = min(final_score, max(0, 100 - missing_required_count * HARD_REQUIRED_CAP_PER_MISSING))

    # 7) Fit level
    matched_count = len(matched_results)
    total_count = len(classified)

    if final_score >= 80 and missing_required_count == 0:
        fit_level, confidence = "Strong Match", "High"
    elif final_score >= 60:
        fit_level, confidence = "Good Match", "Medium"
    elif final_score >= 40:
        fit_level, confidence = "Moderate Match", "Medium"
    else:
        fit_level, confidence = "Needs Improvement", "Low"

    return {
        "score": final_score,
        "fit_level": fit_level,
        "matched_count": matched_count,
        "total_count": total_count,
        "confidence": confidence,
        "matched_keywords": matched_results,
        "missing_keywords": missing_keywords,
        "weak_matches": weak_matches,
    }


# ===================================================================
# Hallucination detection
# ===================================================================


_METRIC_PATTERN = re.compile(
    r"(?:[$₹€£]\s*)?\d[\d,]*(?:\.\d+)?\s*"
    r"(?:%|percent|x|hours?|hrs?|days?|weeks?|months?|years?|users?|customers?|"
    r"requests?|ms|milliseconds?|seconds?|secs?|transactions?|records?|downloads?)",
    re.IGNORECASE,
)

_METRIC_UNIT_ALIASES = {
    "percent": "%",
    "hour": "h", "hours": "h", "hr": "h", "hrs": "h",
    "second": "s", "seconds": "s", "sec": "s", "secs": "s",
    "millisecond": "ms", "milliseconds": "ms",
    "year": "yr", "years": "yr",
    "user": "user", "users": "user",
    "customer": "customer", "customers": "customer",
    "request": "request", "requests": "request",
    "transaction": "transaction", "transactions": "transaction",
    "record": "record", "records": "record",
    "download": "download", "downloads": "download",
    "day": "d", "days": "d", "week": "w", "weeks": "w",
    "month": "mo", "months": "mo",
}


def _metric_tokens(text: str) -> set[str]:
    """Extract quantified claims (percentages, currency, counts with units)."""
    tokens: set[str] = set()
    for match in _METRIC_PATTERN.finditer(text or ""):
        raw = match.group(0).lower().replace(",", "").replace(" ", "")
        unit_match = re.search(r"[a-z%]+$", raw)
        if unit_match:
            unit = unit_match.group(0)
            raw = raw[: -len(unit)] + _METRIC_UNIT_ALIASES.get(unit, unit)
        tokens.add(raw)
    return tokens


def check_hallucination(
    original: ResumeData,
    optimized: ResumeData,
    context_text: str = "",
    jd_analysis: JDAnalysis | None = None,
) -> dict[str, Any]:
    orig = set(_normalize_phrase(s) for s in original.core_skills if s)
    evidence_text = _collect_evidence_text(original) + " " + (context_text or "")
    added = [
        s for s in optimized.core_skills
        if _normalize_phrase(s) not in orig
        and not _contains_phrase(evidence_text, s)
    ]

    original_metrics = _metric_tokens(_collect_evidence_text(original)) | _metric_tokens(context_text)
    optimized_metrics = _metric_tokens(_collect_evidence_text(optimized))
    added_metrics = sorted(optimized_metrics - original_metrics)

    unsupported_mentions = (
        skill_guard.unsupported_jd_skill_mentions(
            original,
            optimized,
            jd_analysis,
            user_context=context_text,
        )
        if jd_analysis is not None
        else []
    )

    if len(added) >= 5 or len(added_metrics) >= 3 or len(unsupported_mentions) >= 3:
        risk = "high"
    elif added or added_metrics or unsupported_mentions:
        risk = "medium"
    else:
        risk = "low"

    return {
        "hallucination_detected": bool(added or added_metrics or unsupported_mentions),
        "added_skills": added,
        "added_metrics": added_metrics,
        "unsupported_skill_mentions": unsupported_mentions,
        "risk_level": risk,
    }


# ===================================================================
# Top-level evaluation
# ===================================================================


async def compute_resume_evaluation(
    original_resume: ResumeData,
    optimized_resume: ResumeData,
    jd_analysis: JDAnalysis,
    llm_score: int,
    user_context: str = "",
) -> dict[str, Any]:
    
    # Calculate Keyword score
    orig_kw = await compute_hybrid_keyword_analysis(original_resume, jd_analysis)
    opt_kw = await compute_hybrid_keyword_analysis(optimized_resume, jd_analysis)
    
    # Calculate Experience Score and conservative title
    total_months = _experience_months(optimized_resume.experience)
    candidate_yoe = total_months / 12.0
    required_yoe = getattr(jd_analysis, 'minimum_years_of_experience', 0)
    inferred_title = _infer_title_from_experience(optimized_resume.experience)
    has_parseable_dates = any(
        _infer_date(getattr(exp, "start_date", "") or "")
        for exp in optimized_resume.experience
    )
    
    # If required is 0, give full credit. If dates could not be parsed, use a
    # neutral value instead of punishing the candidate with a 0.
    if required_yoe <= 0:
        yoe_score = 100
    elif has_parseable_dates:
        yoe_score = int(min(100, (candidate_yoe / required_yoe) * 100))
    elif optimized_resume.experience:
        yoe_score = 50
    else:
        yoe_score = 0

    # Blend the Keyword Score (80% weight) and the YoE Score (20% weight).
    # Use the same formula for the original resume so the UI comparison is fair;
    # previously original_score was keyword-only while real_score included YoE.
    blended_real_score = int((opt_kw["score"] * 0.8) + (yoe_score * 0.2))
    blended_original_score = int((orig_kw["score"] * 0.8) + (yoe_score * 0.2))
    
    hal = check_hallucination(
        original_resume,
        optimized_resume,
        context_text=user_context or "",
        jd_analysis=jd_analysis,
    )
    verified_skills, unsupported_skills = _verify_skills(optimized_resume)

    skill_support_ratio = len(verified_skills) / max(1, len(optimized_resume.core_skills))
    interview_risk_score = 100 - min(100, int(round((blended_real_score * 0.6) + (skill_support_ratio * 40))))
    if any(token in _normalize_phrase(f"{jd_analysis.seniority} {jd_analysis.job_title}") for token in {"lead", "principal", "staff", "architect"}):
        interview_risk_score = min(100, interview_risk_score + 10)
    if inferred_title != jd_analysis.job_title and jd_analysis.minimum_years_of_experience and candidate_yoe < jd_analysis.minimum_years_of_experience:
        interview_risk_score = min(100, interview_risk_score + 15)

    # Numbers that are not supported by the original resume are an interview risk.
    if hal["added_metrics"]:
        interview_risk_score = min(100, interview_risk_score + min(20, len(hal["added_metrics"]) * 5))

    if interview_risk_score >= 70:
        interview_risk_level = "HIGH"
    elif interview_risk_score >= 40:
        interview_risk_level = "MEDIUM"
    else:
        interview_risk_level = "LOW"

    recruiter_trust_score = max(0, min(100, 100 - (len(unsupported_skills) * 8) - (20 if interview_risk_level == "HIGH" else 0)))
    ats_score = max(0, min(100, int(round((opt_kw["score"] * 0.7) + (len(verified_skills) / max(1, len(optimized_resume.core_skills)) * 30)))))
    experience_factor = min(1.0, total_months / 60.0)  # 5+ years = full credit
    technical_credibility_score = max(0, min(100, int(round(
        (len(verified_skills) / max(1, len(optimized_resume.core_skills))) * 60
        + experience_factor * 40
    ))))
    
    return {
        "llm_score": llm_score,
        "real_score": blended_real_score,  # Now includes YoE!
        "original_score": blended_original_score,
        "original_keyword_score": orig_kw["score"],
        "keyword_analysis": opt_kw,
        "experience_analysis": {
            "candidate_years": round(candidate_yoe, 1),
            "required_years": required_yoe,
            "yoe_score": yoe_score
        },
        "hallucination": hal,
        "recruiter_trust_score": recruiter_trust_score,
        "ats_score": ats_score,
        "interview_risk_score": interview_risk_score,
        "technical_credibility_score": technical_credibility_score,
        "interview_risk_level": interview_risk_level,
        "verified_skills": verified_skills,
        "unsupported_skills": unsupported_skills,
        "total_experience_months": total_months,
        "inferred_title": inferred_title,
    }


# ===================================================================
# Diff with WHY + IMPACT
# ===================================================================


def _detect_added_keywords_in_text(
    before: str, after: str, jd_keywords: list[str],
) -> list[str]:
    added: list[str] = []
    for kw in jd_keywords:
        nk = _normalize_phrase(kw)
        if not nk:
            continue
        if not _contains_phrase(before, nk) and _contains_phrase(after, nk):
            added.append(kw)
    return _dedupe_terms(added)


def _generate_change_reason(added_kws: list[str], change_type: str) -> str:
    if not added_kws:
        return ("New content added to strengthen the resume"
                if change_type == "added"
                else "Improved action verbs and quantified achievements")
    kw_str = ", ".join(added_kws[:4])
    if len(added_kws) > 4:
        kw_str += f" (+{len(added_kws) - 4} more)"
    return f"Added JD-relevant keywords: {kw_str}"


def _estimate_impact(added_kws: list[str], total: int) -> str:
    if total == 0:
        return "+0%"
    pct = min(int(round(len(added_kws) / total * 100)), 15)
    return f"+{pct}% score" if pct > 0 else "Style improvement"


def build_diff_summary(
    original_resume: ResumeData,
    optimized_resume: ResumeData,
    jd_keywords: list[str] | None = None,
    explanation: str = "",
) -> dict[str, Any]:
    if jd_keywords is None:
        jd_keywords = []
    total_jd = len(jd_keywords)

    # Summary
    summary_changes = None
    if _normalize_phrase(original_resume.profile_summary) != _normalize_phrase(optimized_resume.profile_summary):
        akw = _detect_added_keywords_in_text(
            original_resume.profile_summary, optimized_resume.profile_summary, jd_keywords)
        ct = "modified" if original_resume.profile_summary else "added"
        summary_changes = {
            "before": original_resume.profile_summary, "after": optimized_resume.profile_summary,
            "change_type": ct, "reason": _generate_change_reason(akw, ct),
            "impact": _estimate_impact(akw, total_jd),
        }

    # Skills
    orig_sk = set(_normalize_phrase(s) for s in original_resume.core_skills if s)
    added_skills = [s for s in optimized_resume.core_skills if _normalize_phrase(s) not in orig_sk]
    reordered = (not added_skills
                 and len(orig_sk) == len(set(_normalize_phrase(s) for s in optimized_resume.core_skills if s))
                 and original_resume.core_skills != optimized_resume.core_skills)

    # Bullets helper
    def _bullet_changes(orig_items, opt_items, name_fn):
        changes_out = []
        for i, opt in enumerate(opt_items):
            orig = orig_items[i] if i < len(orig_items) else None
            ob = orig.bullets if orig else []
            ch = []
            for j, ob2 in enumerate(opt.bullets):
                bef = ob[j] if j < len(ob) else ""
                if bef != ob2:
                    akw = _detect_added_keywords_in_text(bef, ob2, jd_keywords)
                    ct = "enhanced" if bef else "added"
                    ch.append({"before": bef, "after": ob2, "type": ct,
                               "reason": _generate_change_reason(akw, ct),
                               "impact": _estimate_impact(akw, total_jd)})
            if ch:
                changes_out.append({"role": name_fn(opt), "changes": ch})
        return changes_out

    return {
        "summary_changes": summary_changes,
        "skills_changes": {"added": added_skills, "reordered": reordered},
        "experience_changes": _bullet_changes(
            original_resume.experience, optimized_resume.experience,
            lambda x: x.job_title),
        "project_changes": _bullet_changes(
            original_resume.key_projects, optimized_resume.key_projects,
            lambda x: x.name),
        "explanation": explanation,
    }
