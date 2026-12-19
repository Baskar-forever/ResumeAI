"""
Pydantic models for the AI Resume Tailoring Tool.
Defines the structured resume data format used throughout the pipeline.
"""

from pydantic import BaseModel, ConfigDict, Field
from typing import Optional


class ExperienceItem(BaseModel):
    """A single work experience entry."""
    job_title: str = Field(..., description="Job title / designation")
    company: str = Field(..., description="Company or organization name")
    location: Optional[str] = Field(None, description="City, State or Remote")
    start_date: str = Field(..., description="Start date (e.g., 'Jan 2022')")
    end_date: str = Field(..., description="End date or 'Present'")
    bullets: list[str] = Field(default_factory=list, description="Achievement bullet points")


class ProjectItem(BaseModel):
    """A single project entry."""
    project_id: Optional[str] = Field(None, description="Stable internal project identifier")
    name: str = Field(..., description="Project name")
    tech_stack: Optional[str] = Field(None, description="Technologies used")
    description: str = Field(..., description="Brief project description")
    bullets: list[str] = Field(default_factory=list, description="Key highlights or achievements")
    link: Optional[str] = Field(None, description="Project URL if available")


class EducationItem(BaseModel):
    """A single education entry."""
    degree: str = Field(..., description="Degree name (e.g., 'B.Tech in Computer Science')")
    institution: str = Field(..., description="University or college name")
    location: Optional[str] = Field(None, description="City, State")
    start_date: Optional[str] = Field(None, description="Start date")
    end_date: Optional[str] = Field(None, description="End date or expected graduation")
    gpa: Optional[str] = Field(None, description="GPA or percentage if notable")
    highlights: list[str] = Field(default_factory=list, description="Notable coursework, honors, etc.")


class ResumeData(BaseModel):
    """
    The master structured resume format.
    Section headings match the user's spec:
    Profile Summary, Core Skills, Experience, Key Projects, Education, Achievements & Awards
    """
    name: str = Field(..., description="Full name")
    email: Optional[str] = Field(None, description="Email address")
    phone: Optional[str] = Field(None, description="Phone number")
    linkedin: Optional[str] = Field(None, description="LinkedIn profile URL")
    github: Optional[str] = Field(None, description="GitHub profile URL")
    portfolio: Optional[str] = Field(None, description="Personal website / portfolio URL")
    location: Optional[str] = Field(None, description="City, State")

    profile_summary: str = Field("", description="Professional summary / profile summary")
    core_skills: list[str] = Field(default_factory=list, description="List of core technical and soft skills")
    experience: list[ExperienceItem] = Field(default_factory=list, description="Work experience entries")
    key_projects: list[ProjectItem] = Field(default_factory=list, description="Notable projects")
    education: list[EducationItem] = Field(default_factory=list, description="Education entries")
    achievements: list[str] = Field(default_factory=list, description="Awards, certifications, achievements")


class JDAnalysis(BaseModel):
    """Structured analysis of a Job Description."""
    job_title: str = Field(..., description="Target job title")
    company: Optional[str] = Field(None, description="Company name if mentioned")
    minimum_years_of_experience: int = Field(0, description="Minimum years of experience required (0 if not specified)")
    required_skills: list[str] = Field(default_factory=list, description="Must-have skills")
    preferred_skills: list[str] = Field(default_factory=list, description="Nice-to-have skills")
    key_responsibilities: list[str] = Field(default_factory=list, description="Core job responsibilities")
    keywords: list[str] = Field(default_factory=list, description="Important keywords for ATS matching")
    tone: str = Field("professional", description="Tone of the JD: formal, startup, technical, etc.")
    seniority: str = Field("mid", description="Seniority level: entry, mid, senior, lead, executive")
    expanded_keywords: list[str] = Field(default_factory=list, description="Expanded synonyms and related terms")
    aliases: dict[str, list[str]] = Field(default_factory=dict, description="Mapping of terms to aliases")
    concept_clusters: dict[str, list[str]] = Field(default_factory=dict, description="LLM-grouped concept clusters")


class OptimizedResult(BaseModel):
    """Result from the AI optimization step."""
    resume: ResumeData
    match_score: int = Field(..., ge=0, le=100, description="LLM self-reported score 0-100")
    matched_keywords: list[str] = Field(default_factory=list, description="Keywords found in resume")
    missing_keywords: list[str] = Field(default_factory=list, description="Keywords missing from resume")
    suggestions: list[str] = Field(default_factory=list, description="Additional improvement suggestions")
    clarifying_questions: list[str] = Field(default_factory=list, description="Questions needed to avoid inventing missing facts")
    diff_explanation: str = Field("", description="Explanation of improvements made")
    omitted_skills: list[str] = Field(default_factory=list, description="Skills removed because the resume and notes did not support them")
    truthfulness_notes: list[str] = Field(default_factory=list, description="Fields restored or claims removed to keep the resume truthful")
    layout_notes: list[str] = Field(default_factory=list, description="Content trimmed or scaled to keep the PDF on one page")


class KeywordMatchItem(BaseModel):
    keyword: str
    type: str = Field(..., description="exact | alias | concept | semantic")
    source: str = Field(..., description="experience | project | skills | summary")

class WeakMatchItem(BaseModel):
    keyword: str
    reason: str

class KeywordAnalysisResult(BaseModel):
    score: int = Field(0, ge=0, le=100)
    fit_level: str = Field("Needs Improvement", description="Strong Match | Good Match | Moderate Match | Needs Improvement")
    matched_count: int = Field(0)
    total_count: int = Field(0)
    confidence: str = Field("Low", description="High | Medium | Low")
    matched_keywords: list[KeywordMatchItem] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    weak_matches: list[WeakMatchItem] = Field(default_factory=list)

class HallucinationDetection(BaseModel):
    hallucination_detected: bool = False
    added_skills: list[str] = Field(default_factory=list)
    added_metrics: list[str] = Field(default_factory=list, description="Numbers in the tailored resume not found in the original or user context")
    unsupported_skill_mentions: list[str] = Field(default_factory=list, description="Job skills mentioned in the tailored resume without evidence in the original resume or notes")
    risk_level: str = Field("low", description="low | medium | high")

class ExperienceAnalysis(BaseModel):
    candidate_years: float = Field(0, ge=0)
    required_years: int = Field(0, ge=0)
    yoe_score: int = Field(0, ge=0, le=100)

class DiffSummaryChanges(BaseModel):
    before: str = ""
    after: str = ""
    change_type: str = ""
    reason: str = ""
    impact: str = ""

class SkillsChanges(BaseModel):
    added: list[str] = Field(default_factory=list)
    reordered: bool = False

class BulletChange(BaseModel):
    before: str = ""
    after: str = ""
    type: str = ""
    reason: str = ""
    impact: str = ""

class ExperienceChange(BaseModel):
    role: str
    changes: list[BulletChange] = Field(default_factory=list)

class ChangeSummary(BaseModel):
    """Readable summary of what changed between resume versions."""
    summary_changes: Optional[DiffSummaryChanges] = None
    skills_changes: SkillsChanges = Field(default_factory=SkillsChanges)
    experience_changes: list[ExperienceChange] = Field(default_factory=list)
    project_changes: list[ExperienceChange] = Field(default_factory=list)
    explanation: str = Field("")

class EvaluationBreakdown(BaseModel):
    """Explainable scoring details returned to the frontend."""
    llm_score: int = Field(..., ge=0, le=100)
    real_score: int = Field(..., ge=0, le=100)
    original_score: int = Field(0, ge=0, le=100)
    keyword_analysis: KeywordAnalysisResult
    experience_analysis: Optional[ExperienceAnalysis] = None
    hallucination: HallucinationDetection
    recruiter_trust_score: int = Field(0, ge=0, le=100)
    ats_score: int = Field(0, ge=0, le=100)
    interview_risk_score: int = Field(0, ge=0, le=100)
    technical_credibility_score: int = Field(0, ge=0, le=100)
    interview_risk_level: str = Field("LOW", description="LOW | MEDIUM | HIGH")
    verified_skills: list[str] = Field(default_factory=list)
    unsupported_skills: list[str] = Field(default_factory=list)
    total_experience_months: int = Field(0, ge=0)
    inferred_title: str = Field("", description="Conservative title inferred from experience")


class LLMProviderUsage(BaseModel):
    """Token usage for one AI provider during a request."""
    model: str = Field("", description="Provider model used")
    calls: int = Field(0, ge=0)
    prompt_tokens: int = Field(0, ge=0)
    completion_tokens: int = Field(0, ge=0)
    estimated_cost_usd: float = Field(0.0, ge=0)


class LLMUsage(BaseModel):
    """Token and estimated-cost summary for one tailoring request."""
    calls: int = Field(0, ge=0)
    prompt_tokens: int = Field(0, ge=0)
    completion_tokens: int = Field(0, ge=0)
    total_tokens: int = Field(0, ge=0)
    estimated_cost_usd: float = Field(0.0, ge=0)
    providers: dict[str, LLMProviderUsage] = Field(default_factory=dict)


class ATSCheck(BaseModel):
    id: str
    label: str
    status: str = Field("pass", description="pass | warn | fail")
    detail: str = ""


class ATSPreflight(BaseModel):
    """Heuristic ATS readiness checks for the generated resume."""
    score: int = Field(0, ge=0, le=100)
    status: str = Field("warn", description="pass | warn | fail")
    page_count: Optional[int] = Field(None, ge=0)
    checks: list[ATSCheck] = Field(default_factory=list)
    summary: str = ""


class GenerateRequest(BaseModel):
    """Request body for the /api/resume/generate endpoint."""
    model_config = ConfigDict(protected_namespaces=())

    resume_data: ResumeData
    job_description: str = Field(..., min_length=50, max_length=30000)
    template_id: str = Field("classic", description="Template ID: classic, modern, developer, or custom")
    custom_html: Optional[str] = Field(None, max_length=200000, description="Custom HTML template from AI cloner")
    user_context: Optional[str] = Field(None, max_length=20000, description="User-provided clarifications, links, or evidence for optimization")
    confirmed_skills: list[str] = Field(default_factory=list, max_length=50, description="Skills the candidate explicitly confirmed they have")
    project_link_mappings: dict[str, str] = Field(default_factory=dict, description="Map project name to URL")
    include_cover_letter: bool = Field(False, description="Also write a cover letter from the same resume facts")
    model_id: Optional[str] = Field(None, max_length=200, description="Model selected in the UI; omit for the server default")
    jd_analysis: Optional[JDAnalysis] = Field(None, description="Pre-computed JD analysis from a browser-local model")
    optimized_result: Optional[dict] = Field(None, description="Pre-computed optimizer result from a browser-local model")
    cover_letter_text: Optional[str] = Field(None, max_length=8000, description="Pre-computed cover letter from a browser-local model")


class PreviewResponse(BaseModel):
    """Response for HTML preview generation."""
    html: Optional[str] = Field(None, description="Rendered HTML preview")
    match_score: int = Field(..., ge=0, le=100, description="Alias of the real explainable score")
    llm_score: int = Field(..., ge=0, le=100)
    real_score: int = Field(..., ge=0, le=100)
    suggestions: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    evaluation: EvaluationBreakdown
    changes: ChangeSummary
    optimized_resume: ResumeData
    omitted_skills: list[str] = Field(default_factory=list, description="Skills left out because the resume and notes did not support them")
    truthfulness_notes: list[str] = Field(default_factory=list, description="Changes made to prevent unsupported claims")
    layout_notes: list[str] = Field(default_factory=list, description="Content trimmed or scaled to keep the resume on one page")
    ats_preflight: Optional[ATSPreflight] = None
    usage: Optional[LLMUsage] = None
    cover_letter: Optional[str] = None
    cover_letter_error: Optional[str] = None


class GenerateResponse(PreviewResponse):
    """Response for PDF generation."""
    pdf_base64: str = Field(..., description="Base64-encoded PDF output")
    docx_base64: Optional[str] = Field(None, description="Base64-encoded editable DOCX output")
    cover_letter_pdf_base64: Optional[str] = Field(None, description="Base64-encoded cover letter PDF")


class UploadResponse(BaseModel):
    """Response from the /api/resume/upload endpoint."""
    resume_data: Optional[ResumeData] = None
    raw_text: str = Field("", description="Extracted raw text from PDF")


class ParseExtractionRequest(BaseModel):
    """Normalize a resume extraction produced by a browser-local model."""
    raw_text: str = Field(..., min_length=1, max_length=100000)
    llm_output: dict | str = Field(..., description="Raw JSON object or JSON text from the local model")


class ParseJDAnalysisRequest(BaseModel):
    """Normalize a JD analysis produced by a browser-local model."""
    llm_output: dict | str = Field(..., description="Raw JSON object or JSON text from the local model")


class PromptRequest(BaseModel):
    """Request the exact prompt used by the server pipeline, for local inference."""
    model_config = ConfigDict(protected_namespaces=())

    kind: str = Field(..., description="extract | jd | optimize | cover_letter")
    raw_text: Optional[str] = Field(None, max_length=100000)
    job_description: Optional[str] = Field(None, max_length=30000)
    resume_data: Optional[ResumeData] = Field(None)
    jd_analysis: Optional[JDAnalysis] = Field(None)
    user_context: Optional[str] = Field(None, max_length=20000)
    confirmed_skills: list[str] = Field(default_factory=list, max_length=50)
    model_id: Optional[str] = Field(None, max_length=200)
    compact: bool = Field(False, description="Use a shorter prompt for small-context local models")


class PromptResponse(BaseModel):
    kind: str
    system_prompt: str
    user_prompt: str
    temperature: float = 0.1
    max_tokens: int = 2048
    compact: bool = False
    response_format: str = "json"
