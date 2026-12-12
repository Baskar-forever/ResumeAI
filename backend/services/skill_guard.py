"""Truthfulness guard for tailored resumes.

The optimizer is allowed to *reorder* and *rephrase* what the candidate already
has. It is not allowed to turn a job requirement into a candidate skill. This
module enforces that rule in code instead of trusting the LLM prompt:

* ``filter_unverified_skills`` removes skills from the tailored resume unless
  the original resume, the candidate's notes, or an explicit confirmation
  supports them.
* ``find_skill_gaps`` lists job requirements the candidate has no evidence for
  so the UI can ask before generation.
* ``revert_unsupported_skill_claims`` restores the original summary / project
  tech stack when a rewrite mentions an unsupported job skill.

Only tight synonyms and abbreviations belong in ``_ALIAS_GROUPS``. Related but
different technologies must stay separate: evidence of Docker must not prove
Kubernetes, and evidence of Git must not prove GitHub.
"""

from __future__ import annotations

import re

from models.schemas import JDAnalysis, ResumeData


_NORMALIZE_PATTERN = re.compile(r"[^a-z0-9+#./ &-]+")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_LEADING_SKILL_WORDS = re.compile(
    r"^(?:hands[- ]on\s+(?:experience|knowledge)\s+(?:with|in)|"
    r"experience\s+(?:with|in)|knowledge\s+of|proficiency\s+in|"
    r"proficient\s+in|familiarity\s+with|familiar\s+with|expertise\s+in|"
    r"strong\s+knowledge\s+of|strong|advanced|expert)\s+",
    re.IGNORECASE,
)
_NON_SKILL_TERM = re.compile(
    r"\b(?:years?|yrs?|degree|bachelor'?s?|master'?s?|phd|doctorate|diploma)\b",
    re.IGNORECASE,
)

# Tight synonym groups only. Do not add "docker/kubernetes" style clusters:
# they cause false positives that make the guard lie in the other direction.
_ALIAS_GROUPS: list[frozenset[str]] = [
    frozenset({"javascript", "js"}),
    frozenset({"typescript", "ts"}),
    frozenset({"python", "python3"}),
    frozenset({"node.js", "nodejs", "node js"}),
    frozenset({"react", "react.js", "reactjs"}),
    frozenset({"next.js", "nextjs", "next js"}),
    frozenset({"vue.js", "vuejs"}),
    frozenset({"kubernetes", "k8s"}),
    frozenset({"postgresql", "postgres", "psql"}),
    frozenset({"amazon web services", "aws"}),
    frozenset({"google cloud platform", "google cloud", "gcp"}),
    frozenset({"microsoft azure", "azure"}),
    frozenset({"machine learning", "ml"}),
    frozenset({"artificial intelligence", "ai"}),
    frozenset({"natural language processing", "nlp"}),
    frozenset({"continuous integration continuous deployment", "ci/cd", "ci cd", "cicd"}),
    frozenset({"rest api", "rest apis", "restful api", "restful apis", "restful"}),
    frozenset({"structured query language", "sql"}),
    frozenset({"html5", "html"}),
    frozenset({"css3", "css"}),
    frozenset({"c++", "cpp"}),
    frozenset({"c#", "c sharp"}),
    frozenset({"power bi", "powerbi"}),
    frozenset({"microsoft sql server", "sql server", "mssql", "ms sql"}),
    frozenset({".net", "dotnet", "dot net"}),
    frozenset({"spring boot", "springboot"}),
    frozenset({"tensorflow", "tensor flow"}),
    frozenset({"scikit-learn", "scikit learn", "sklearn"}),
    frozenset({"fastapi", "fast api"}),
    frozenset({"github actions", "gh actions"}),
    frozenset({"search engine optimization", "seo"}),
    frozenset({"customer relationship management", "crm"}),
    frozenset({"quality assurance", "qa"}),
    frozenset({"user experience", "ux"}),
    frozenset({"user interface", "ui"}),
    frozenset({"application programming interface", "api"}),
    frozenset({"application programming interfaces", "apis"}),
]

_ALIAS_LOOKUP: dict[str, frozenset[str]] = {}
for _group in _ALIAS_GROUPS:
    for _term in _group:
        _ALIAS_LOOKUP[_term] = _group

# Short terms that are also ordinary words ("go to market", "R&D",
# "C-level"). They only count when the candidate explicitly lists them.
_STRICT_SKILLS = {"c", "r", "go"}

_NEGATION_CUE = re.compile(
    r"\b(?:no|not|never|without|don'?t|do not|doesn'?t|does not|didn'?t|"
    r"did not|haven'?t|have not|hasn'?t|has not|lack|lacks|lacking|zero|"
    r"none|unfamiliar|willing to learn|planning to learn|currently learning|"
    r"no experience)\b",
    re.IGNORECASE,
)
_CONTRAST_SPLIT = re.compile(r"\b(?:but|however|although|though|yet|while)\b", re.IGNORECASE)


def normalize_phrase(text: str) -> str:
    """Lowercase and collapse punctuation so phrase matching is stable."""
    if not text:
        return ""
    cleaned = _NORMALIZE_PATTERN.sub(" ", text.lower()).replace("-", " ")
    return _WHITESPACE_PATTERN.sub(" ", cleaned).strip()


def _plural_variants(term: str) -> set[str]:
    variants = {term}
    if term.endswith("s") and len(term) > 3:
        variants.add(term[:-1])
    elif len(term) > 2:
        variants.add(term + "s")
    return variants


def skill_variants(skill: str) -> set[str]:
    """Safe spelling/synonym variants of one skill label."""
    base = normalize_phrase(skill)
    if not base:
        return set()

    variants: set[str] = set()
    group = _ALIAS_LOOKUP.get(base)
    if group:
        variants.update(group)
    else:
        variants.add(base)

    expanded: set[str] = set()
    for variant in variants:
        expanded.update(_plural_variants(variant))
    return expanded


def skill_key(skill: str) -> tuple[str, ...]:
    """Deduplication key that treats known aliases as the same skill."""
    base = normalize_phrase(skill)
    group = _ALIAS_LOOKUP.get(base)
    if group:
        return tuple(sorted(group))
    return (base,)


def skill_listed(skill: str, skills: list[str] | None) -> bool:
    """Return True if ``skill`` is explicitly listed in ``skills``."""
    key = skill_key(skill)
    return any(
        isinstance(candidate, str) and skill_key(candidate) == key
        for candidate in (skills or [])
    )


def _is_allowed(
    skill: str,
    normalized_corpus: str,
    trusted_skills: list[str] | None = None,
) -> bool:
    if normalize_phrase(skill) in _STRICT_SKILLS:
        return skill_listed(skill, trusted_skills)
    return is_skill_supported(skill, normalized_corpus)


def is_skill_supported(skill: str, corpus: str) -> bool:
    """Return True only if ``corpus`` contains a safe variant of ``skill``.

    Word boundaries are checked with a regex instead of space padding so a
    trailing period or comma (``"Kubernetes."``) still matches, while
    ``"sql"`` does not match inside ``"mysql"``.
    """
    corpus_norm = normalize_phrase(corpus)
    if not corpus_norm:
        return False

    for variant in skill_variants(skill):
        pattern = rf"(?<![a-z0-9+#]){re.escape(variant)}(?![a-z0-9+#])"
        if re.search(pattern, corpus_norm):
            return True
    return False


def collect_resume_evidence(resume: ResumeData) -> str:
    """Text that can prove a skill came from the candidate.

    Company names and locations are deliberately excluded: they produce false
    positives for short skill names. The skills list is included separately by
    ``collect_allowed_text`` because a listed skill is the candidate's claim.
    """
    parts: list[str] = [resume.profile_summary]

    parts.extend(
        f"{exp.job_title} {' '.join(exp.bullets)}"
        for exp in resume.experience
    )
    parts.extend(
        " ".join(
            part
            for part in (
                proj.name,
                proj.tech_stack or "",
                proj.description,
                " ".join(proj.bullets),
            )
            if part
        )
        for proj in resume.key_projects
    )
    parts.extend(
        f"{edu.degree} {edu.institution} {' '.join(edu.highlights)}"
        for edu in resume.education
    )
    parts.extend(resume.achievements)
    return " ".join(part for part in parts if part)


def remove_negated_claims(text: str, candidate_skills: list[str]) -> str:
    """Drop clauses where the candidate says they lack a skill.

    Free-text notes are useful evidence, but "I don't know Kubernetes" must not
    become permission to list Kubernetes. Clauses are split on contrast words
    first so "I don't know X, but I do know Y" keeps Y.
    """
    if not text or not candidate_skills:
        return text or ""

    kept: list[str] = []
    sentences = re.split(r"(?<=[.!?;])\s+|\n+", text)
    for sentence in sentences:
        for clause in _CONTRAST_SPLIT.split(sentence):
            clause = clause.strip()
            if not clause:
                continue
            mentions_skill = any(
                is_skill_supported(skill, clause) for skill in candidate_skills
            )
            if mentions_skill and _NEGATION_CUE.search(clause):
                continue
            kept.append(clause)
    return " ".join(kept)


def collect_allowed_text(
    resume: ResumeData,
    user_context: str | None = None,
    confirmed_skills: list[str] | None = None,
    candidate_skills: list[str] | None = None,
) -> str:
    """Everything the candidate has actually claimed or confirmed."""
    context = (
        remove_negated_claims(user_context or "", candidate_skills or [])
        if candidate_skills
        else (user_context or "")
    )
    parts = [
        collect_resume_evidence(resume),
        " ".join(resume.core_skills),
        context,
        " ".join(confirmed_skills or []),
    ]
    return " ".join(part for part in parts if part)


def _clean_skill_label(term: str) -> str:
    cleaned = _WHITESPACE_PATTERN.sub(" ", (term or "").strip())
    cleaned = _LEADING_SKILL_WORDS.sub("", cleaned).strip(" .,:;-")
    return cleaned


def _is_plausible_skill(term: str) -> bool:
    if not term or len(term) > 60 or len(term.split()) > 6:
        return False
    if _NON_SKILL_TERM.search(term):
        return False
    return True


def filter_unverified_skills(
    resume: ResumeData,
    allowed_text: str,
    confirmed_skills: list[str] | None = None,
    original_core_skills: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    """Drop unsupported skills and add explicitly confirmed ones.

    Returns ``(kept, removed)``. ``resume.core_skills`` is updated in place.
    """
    normalized_allowed = normalize_phrase(allowed_text)
    trusted_skills = [
        *(original_core_skills if original_core_skills is not None else resume.core_skills),
        *(confirmed_skills or []),
    ]
    kept: list[str] = []
    removed: list[str] = []
    seen: set[tuple[str, ...]] = set()

    for raw_skill in resume.core_skills:
        skill = (raw_skill or "").strip()
        if not skill:
            continue
        key = skill_key(skill)
        if key in seen:
            continue
        seen.add(key)
        if _is_allowed(skill, normalized_allowed, trusted_skills):
            kept.append(skill)
        else:
            removed.append(skill)

    # The candidate ticked these in the evidence step. That is an explicit
    # first-person confirmation, so they may be listed even without a bullet.
    for raw_skill in confirmed_skills or []:
        skill = (raw_skill or "").strip()
        if not skill or len(skill) > 80:
            continue
        key = skill_key(skill)
        if key in seen:
            continue
        seen.add(key)
        kept.append(skill)

    resume.core_skills = kept
    return kept, removed


def find_skill_gaps(
    resume: ResumeData,
    jd_analysis: JDAnalysis,
    user_context: str | None = None,
) -> list[str]:
    """Job skills the candidate has not evidenced anywhere yet."""
    candidate_skills = [*jd_analysis.required_skills, *jd_analysis.preferred_skills]
    allowed = normalize_phrase(
        collect_allowed_text(
            resume,
            user_context,
            candidate_skills=candidate_skills,
        )
    )
    seen: set[tuple[str, ...]] = set()
    gaps: list[str] = []

    for raw_term in candidate_skills:
        term = _clean_skill_label(raw_term)
        if not _is_plausible_skill(term):
            continue
        key = skill_key(term)
        if key in seen:
            continue
        seen.add(key)
        if not _is_allowed(term, allowed, resume.core_skills):
            gaps.append(term)

    return gaps[:20]


def _text_mentions_any(text: str, terms: list[str]) -> list[str]:
    # Ambiguous one-word skills such as "R" or "Go" are deliberately skipped
    # here: matching them against prose would treat "R&D" or "go to market"
    # as a skill claim.
    return [
        term
        for term in terms
        if normalize_phrase(term) not in _STRICT_SKILLS
        and is_skill_supported(term, text)
    ]


def revert_unsupported_skill_claims(
    original: ResumeData,
    optimized: ResumeData,
    jd_analysis: JDAnalysis,
    allowed_text: str,
    extra_terms: list[str] | None = None,
    trusted_skills: list[str] | None = None,
) -> list[str]:
    """Restore fields where a rewrite turned a job requirement into a claim.

    Only skill-list-shaped fields are restored automatically. Bullet text is
    left untouched here because rewriting it could damage real achievements;
    the evaluator flags those mentions for review instead.
    """
    notes: list[str] = []
    unsupported_terms: list[str] = []
    seen: set[tuple[str, ...]] = set()
    allowed = normalize_phrase(allowed_text)
    trusted = [*(trusted_skills if trusted_skills is not None else original.core_skills)]

    candidates = [
        *jd_analysis.required_skills,
        *jd_analysis.preferred_skills,
        *(extra_terms or []),
    ]
    for raw_term in candidates:
        term = _clean_skill_label(raw_term)
        if not _is_plausible_skill(term):
            continue
        key = skill_key(term)
        if key in seen:
            continue
        seen.add(key)
        if not _is_allowed(term, allowed, trusted):
            unsupported_terms.append(term)

    if not unsupported_terms:
        return notes

    summary_mentions = _text_mentions_any(optimized.profile_summary, unsupported_terms)
    if summary_mentions:
        optimized.profile_summary = original.profile_summary
        notes.append(
            "Kept your original summary because the AI added "
            f"{', '.join(summary_mentions)} without evidence in your resume."
        )

    original_projects = {
        (proj.project_id or proj.name).strip().lower(): proj
        for proj in original.key_projects
    }
    for index, project in enumerate(optimized.key_projects):
        project_key = (project.project_id or project.name).strip().lower()
        mentions = _text_mentions_any(project.tech_stack or "", unsupported_terms)
        if not mentions:
            continue
        source = original_projects.get(project_key)
        if source is None and index < len(original.key_projects):
            source = original.key_projects[index]
        if source is not None and (source.tech_stack or "") != (project.tech_stack or ""):
            project.tech_stack = source.tech_stack
            notes.append(
                f"Restored the original tech stack for {project.name} because "
                f"the rewrite added {', '.join(mentions)} without evidence."
            )

    return notes


def unsupported_jd_skill_mentions(
    original: ResumeData,
    optimized: ResumeData,
    jd_analysis: JDAnalysis,
    user_context: str | None = None,
    confirmed_skills: list[str] | None = None,
) -> list[str]:
    """JD skills that appear in the tailored resume but nowhere in the evidence.

    This catches skill names inserted into bullets, which the hard skill-list
    filter cannot safely rewrite.
    """
    candidate_skills = [*jd_analysis.required_skills, *jd_analysis.preferred_skills]
    allowed = normalize_phrase(
        collect_allowed_text(
            original,
            user_context,
            confirmed_skills,
            candidate_skills=candidate_skills,
        )
    )
    trusted = [*original.core_skills, *(confirmed_skills or [])]
    optimized_text = " ".join(
        [
            collect_resume_evidence(optimized),
            " ".join(optimized.core_skills),
        ]
    )
    mentions: list[str] = []
    seen: set[tuple[str, ...]] = set()

    for raw_term in [*jd_analysis.required_skills, *jd_analysis.preferred_skills]:
        term = _clean_skill_label(raw_term)
        if not _is_plausible_skill(term):
            continue
        if normalize_phrase(term) in _STRICT_SKILLS:
            continue
        key = skill_key(term)
        if key in seen:
            continue
        seen.add(key)
        if _is_allowed(term, allowed, trusted):
            continue
        if is_skill_supported(term, optimized_text):
            mentions.append(term)

    return mentions
