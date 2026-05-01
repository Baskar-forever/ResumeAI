"""
Pydantic models for the AI Resume Tailoring Tool.
Defines the structured resume data format used throughout the pipeline.
"""

from pydantic import BaseModel, Field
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
    required_skills: list[str] = Field(default_factory=list, description="Must-have skills")
    preferred_skills: list[str] = Field(default_factory=list, description="Nice-to-have skills")
    key_responsibilities: list[str] = Field(default_factory=list, description="Core job responsibilities")
    keywords: list[str] = Field(default_factory=list, description="Important keywords for ATS matching")
    tone: str = Field("professional", description="Tone of the JD: formal, startup, technical, etc.")
    seniority: str = Field("mid", description="Seniority level: entry, mid, senior, lead, executive")


class OptimizedResult(BaseModel):
    """Result from the AI optimization step."""
    resume: ResumeData
    match_score: int = Field(..., ge=0, le=100, description="Keyword match percentage 0-100")
    matched_keywords: list[str] = Field(default_factory=list, description="Keywords found in resume")
    missing_keywords: list[str] = Field(default_factory=list, description="Keywords missing from resume")
    suggestions: list[str] = Field(default_factory=list, description="Additional improvement suggestions")


class GenerateRequest(BaseModel):
    """Request body for the /api/resume/generate endpoint."""
    resume_data: ResumeData
    job_description: str
    template_id: str = Field("classic", description="Template ID: classic, modern, developer, or custom")
    custom_html: Optional[str] = Field(None, description="Custom HTML template from AI cloner")


class UploadResponse(BaseModel):
    """Response from the /api/resume/upload endpoint."""
    resume_data: ResumeData
    raw_text: str = Field("", description="Extracted raw text from PDF")
