"""
Deterministic resume evaluation and diff summaries.
"""

from __future__ import annotations

import math
import os
import re
from typing import Any

from deepdiff import DeepDiff
from dotenv import load_dotenv
from openai import AzureOpenAI

from models.schemas import JDAnalysis, ResumeData

load_dotenv()

_NORMALIZE_PATTERN = re.compile(r"[^a-z0-9+#./& -]+")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_TOKEN_PATTERN = re.compile(r"[a-z0-9+#./&-]+")
_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")

_client: AzureOpenAI | None = None


def _get_client() -> AzureOpenAI:
    global _client
    if _client is None:
        _client = AzureOpenAI(
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        )
    return _client


def _normalize_phrase(text: str) -> str:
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


def _contains_phrase(corpus: str, phrase: str) -> bool:
    normalized_corpus = _normalize_phrase(corpus)
    normalized_phrase = _normalize_phrase(phrase)
    if not normalized_corpus or not normalized_phrase:
        return False
    return f" {normalized_phrase} " in f" {normalized_corpus} "


def _resume_search_space(resume: ResumeData) -> str:
    parts = [
        resume.profile_summary,
        " ".join(resume.core_skills),
        " ".join(resume.achievements),
    ]

    for item in resume.experience:
        parts.extend([item.job_title, item.company, " ".join(item.bullets)])

    for item in resume.key_projects:
        parts.extend(
            [
                item.name,
                item.tech_stack or "",
                item.description,
                " ".join(item.bullets),
            ]
        )

    for item in resume.education:
        parts.extend([item.degree, item.institution, " ".join(item.highlights)])

    return "\n".join(part for part in parts if part)


def _resume_summary_text(resume: ResumeData) -> str:
    return "\n".join(part for part in [resume.profile_summary, " ".join(resume.core_skills)] if part)


def _resume_experience_text(resume: ResumeData) -> str:
    parts: list[str] = []

    for item in resume.experience:
        parts.append(
            "\n".join(
                part
                for part in [
                    item.job_title,
                    item.company,
                    " ".join(item.bullets),
                ]
                if part
            )
        )

    for item in resume.key_projects:
        parts.append(
            "\n".join(
                part
                for part in [
                    item.name,
                    item.tech_stack or "",
                    item.description,
                    " ".join(item.bullets),
                ]
                if part
            )
        )

    return "\n\n".join(part for part in parts if part)


def _extract_resume_keyword_hits(resume: ResumeData, jd_keywords: list[str]) -> list[str]:
    matched_keywords: list[str] = []
    search_space = _resume_search_space(resume)

    for keyword in _dedupe_terms(jd_keywords):
        if _contains_phrase(search_space, keyword):
            matched_keywords.append(keyword)

    return matched_keywords


def compute_keyword_match(resume_skills: list[str], jd_keywords: list[str]) -> dict[str, Any]:
    resume_map: dict[str, str] = {}
    for skill in resume_skills:
        normalized = _normalize_phrase(skill)
        if normalized and normalized not in resume_map:
            resume_map[normalized] = skill.strip()

    jd_map: dict[str, str] = {}
    for keyword in jd_keywords:
        normalized = _normalize_phrase(keyword)
        if normalized and normalized not in jd_map:
            jd_map[normalized] = keyword.strip()

    resume_set = set(resume_map)
    jd_set = set(jd_map)

    matched_keys = sorted(resume_set.intersection(jd_set))
    missing_keys = sorted(jd_set - resume_set)
    score = int((len(matched_keys) / max(len(jd_set), 1)) * 100)

    return {
        "score": score,
        "matched": [jd_map[key] for key in matched_keys],
        "missing": [jd_map[key] for key in missing_keys],
    }


def _cosine_similarity(vector1: list[float], vector2: list[float]) -> float:
    if len(vector1) != len(vector2) or not vector1:
        return 0.0

    dot_product = sum(left * right for left, right in zip(vector1, vector2))
    magnitude1 = math.sqrt(sum(value * value for value in vector1))
    magnitude2 = math.sqrt(sum(value * value for value in vector2))

    if magnitude1 == 0 or magnitude2 == 0:
        return 0.0

    return dot_product / (magnitude1 * magnitude2)


def _token_overlap_score(text1: str, text2: str) -> int:
    tokens1 = _tokenize(text1)
    tokens2 = _tokenize(text2)

    if not tokens1 or not tokens2:
        return 0

    score = len(tokens1.intersection(tokens2)) / len(tokens1.union(tokens2))
    return int(round(score * 100))


def _semantic_similarity_details(text1: str, text2: str) -> dict[str, Any]:
    if not text1.strip() or not text2.strip():
        return {"score": 0, "method": "empty_text"}

    if _EMBEDDING_DEPLOYMENT:
        try:
            client = _get_client()
            response = client.embeddings.create(
                model=_EMBEDDING_DEPLOYMENT,
                input=[text1, text2],
            )
            similarity = _cosine_similarity(
                response.data[0].embedding,
                response.data[1].embedding,
            )
            score = int(round(max(0.0, min(1.0, similarity)) * 100))
            return {"score": score, "method": "azure_openai_embeddings"}
        except Exception:
            pass

    return {
        "score": _token_overlap_score(text1, text2),
        "method": "token_overlap_fallback",
    }


def semantic_similarity(text1: str, text2: str) -> int:
    return _semantic_similarity_details(text1, text2)["score"]


def compute_resume_evaluation(
    resume: ResumeData,
    jd_analysis: JDAnalysis,
    job_description: str,
    llm_score: int,
) -> dict[str, Any]:
    jd_keywords = _dedupe_terms(jd_analysis.required_skills + jd_analysis.keywords)
    resume_keyword_hits = _extract_resume_keyword_hits(resume, jd_keywords)
    keyword_match = compute_keyword_match(resume_keyword_hits, jd_keywords)

    summary_similarity = _semantic_similarity_details(job_description, _resume_summary_text(resume))
    experience_similarity = _semantic_similarity_details(job_description, _resume_experience_text(resume))

    semantic_score = int(
        round(
            (summary_similarity["score"] * 0.35)
            + (experience_similarity["score"] * 0.65)
        )
    )
    real_score = int(round((0.6 * keyword_match["score"]) + (0.4 * semantic_score)))

    method = (
        "azure_openai_embeddings"
        if summary_similarity["method"] == "azure_openai_embeddings"
        or experience_similarity["method"] == "azure_openai_embeddings"
        else "token_overlap_fallback"
    )

    return {
        "llm_score": llm_score,
        "real_score": real_score,
        "keyword_score": keyword_match["score"],
        "semantic_score": semantic_score,
        "summary_semantic_score": summary_similarity["score"],
        "experience_semantic_score": experience_similarity["score"],
        "semantic_method": method,
        "matched_keywords": keyword_match["matched"],
        "missing_keywords": keyword_match["missing"],
    }


def build_evaluation_suggestions(evaluation: dict[str, Any]) -> list[str]:
    suggestions: list[str] = []
    missing_keywords = evaluation["missing_keywords"]

    if missing_keywords:
        suggestions.append(
            f"Add direct evidence for these missing JD terms: {', '.join(missing_keywords[:5])}."
        )
    if evaluation["keyword_score"] < 70:
        suggestions.append("Move the highest-value JD skills into Core Skills and the first two experience bullets.")
    if evaluation["semantic_score"] < 70:
        suggestions.append("Tighten the summary and recent bullets so they mirror the JD responsibilities more directly.")

    return suggestions


def _keyword_added_between_versions(keyword: str, original_text: str, optimized_text: str) -> bool:
    return not _contains_phrase(original_text, keyword) and _contains_phrase(optimized_text, keyword)


def _diff_stats(diff: DeepDiff) -> dict[str, int]:
    return {
        "values_changed": len(diff.get("values_changed", {})),
        "items_added": len(diff.get("iterable_item_added", {})) + len(diff.get("dictionary_item_added", {})),
        "items_removed": len(diff.get("iterable_item_removed", {})) + len(diff.get("dictionary_item_removed", {})),
    }


def _collect_bullet_changes(
    section: str,
    original_items: list[Any],
    optimized_items: list[Any],
    context_builder,
) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []

    for index, optimized_item in enumerate(optimized_items):
        original_item = original_items[index] if index < len(original_items) else None
        original_bullets = original_item.bullets if original_item else []
        optimized_bullets = optimized_item.bullets
        context = context_builder(optimized_item)

        for bullet_index, optimized_bullet in enumerate(optimized_bullets):
            before = original_bullets[bullet_index] if bullet_index < len(original_bullets) else ""
            if before.strip() == optimized_bullet.strip():
                continue

            changes.append(
                {
                    "change_type": "modified" if before else "added",
                    "section": section,
                    "context": context,
                    "before": before,
                    "after": optimized_bullet,
                }
            )

    return changes


def _collect_reordered_skills(original_skills: list[str], optimized_skills: list[str]) -> list[dict[str, Any]]:
    original_positions = {
        _normalize_phrase(skill): index
        for index, skill in enumerate(original_skills)
        if _normalize_phrase(skill)
    }
    reordered: list[dict[str, Any]] = []

    for new_index, skill in enumerate(optimized_skills):
        normalized = _normalize_phrase(skill)
        if normalized not in original_positions:
            continue

        old_index = original_positions[normalized]
        if new_index < old_index:
            reordered.append(
                {
                    "skill": skill,
                    "from_position": old_index + 1,
                    "to_position": new_index + 1,
                }
            )

    return reordered


def build_diff_summary(
    original_resume: ResumeData,
    optimized_resume: ResumeData,
    jd_keywords: list[str],
) -> dict[str, Any]:
    diff = DeepDiff(
        original_resume.model_dump(),
        optimized_resume.model_dump(),
        ignore_order=True,
    )

    updated_summary: dict[str, str] | None = None
    if _normalize_phrase(original_resume.profile_summary) != _normalize_phrase(optimized_resume.profile_summary):
        updated_summary = {
            "change_type": "modified",
            "section": "Profile Summary",
            "context": "Profile summary",
            "before": original_resume.profile_summary,
            "after": optimized_resume.profile_summary,
        }

    updated_bullets = _collect_bullet_changes(
        "Experience",
        original_resume.experience,
        optimized_resume.experience,
        lambda item: f"{item.job_title} at {item.company}",
    )
    updated_bullets.extend(
        _collect_bullet_changes(
            "Project",
            original_resume.key_projects,
            optimized_resume.key_projects,
            lambda item: item.name,
        )
    )

    original_text = _resume_search_space(original_resume)
    optimized_text = _resume_search_space(optimized_resume)
    added_keywords = [
        keyword
        for keyword in _dedupe_terms(jd_keywords)
        if _keyword_added_between_versions(keyword, original_text, optimized_text)
    ]

    return {
        "updated_summary": updated_summary,
        "updated_bullets": updated_bullets[:8],
        "added_keywords": added_keywords,
        "reordered_skills": _collect_reordered_skills(
            original_resume.core_skills,
            optimized_resume.core_skills,
        ),
        "diff_stats": _diff_stats(diff),
    }
