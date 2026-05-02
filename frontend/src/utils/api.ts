const API_BASE = "/api";

export interface ResumeData {
  name: string;
  email?: string;
  phone?: string;
  linkedin?: string;
  github?: string;
  portfolio?: string;
  location?: string;
  profile_summary: string;
  core_skills: string[];
  experience: ExperienceItem[];
  key_projects: ProjectItem[];
  education: EducationItem[];
  achievements: string[];
}

export interface ExperienceItem {
  job_title: string;
  company: string;
  location?: string;
  start_date: string;
  end_date: string;
  bullets: string[];
}

export interface ProjectItem {
  name: string;
  tech_stack?: string;
  description: string;
  bullets: string[];
  link?: string;
}

export interface EducationItem {
  degree: string;
  institution: string;
  location?: string;
  start_date?: string;
  end_date?: string;
  gpa?: string;
  highlights: string[];
}

export interface TemplateInfo {
  id: string;
  name: string;
  description: string;
  best_for: string[];
  ats_score: number;
  font: string;
  accent_color: string;
  preview_gradient: string;
}

export interface GenerateResult {
  match_score: number;
  llm_score: number;
  real_score: number;
  matched_keywords: string[];
  missing_keywords: string[];
  suggestions: string[];
  evaluation: EvaluationBreakdown;
  changes: ChangeSummary;
  pdf_base64: string;
  optimized_resume: ResumeData;
}

export interface EvaluationBreakdown {
  llm_score: number;
  real_score: number;
  keyword_score: number;
  semantic_score: number;
  summary_semantic_score: number;
  experience_semantic_score: number;
  semantic_method: string;
  matched_keywords: string[];
  missing_keywords: string[];
}

export interface TextChange {
  change_type: "added" | "modified";
  section: string;
  context: string;
  before: string;
  after: string;
}

export interface SkillReorderChange {
  skill: string;
  from_position: number;
  to_position: number;
}

export interface ChangeSummary {
  updated_summary: TextChange | null;
  updated_bullets: TextChange[];
  added_keywords: string[];
  reordered_skills: SkillReorderChange[];
  diff_stats: Record<string, number>;
}

export interface UploadResponse {
  resume_data: ResumeData;
  raw_text: string;
}

export interface GenerationStatus {
  stage:
    | "analyzing_jd"
    | "optimizing_resume"
    | "rendering_template"
    | "generating_pdf"
    | "complete";
  message: string;
  progress: number;
}

// Upload resume (PDF or text)
export async function uploadResume(
  file?: File,
  text?: string
): Promise<UploadResponse> {
  const formData = new FormData();
  if (file) {
    formData.append("file", file);
  }
  if (text) {
    formData.append("text", text);
  }

  const res = await fetch(`${API_BASE}/resume/upload`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Upload failed");
  }

  return res.json();
}

// Generate optimized PDF
export async function generateResume(
  resumeData: ResumeData,
  jobDescription: string,
  templateId: string,
  customHtml?: string
): Promise<GenerateResult> {
  const res = await fetch(`${API_BASE}/resume/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      resume_data: resumeData,
      job_description: jobDescription,
      template_id: templateId,
      custom_html: customHtml || null,
    }),
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Generation failed");
  }

  return res.json();
}

// Generate optimized PDF with real backend progress updates.
export async function generateResumeStream(
  resumeData: ResumeData,
  jobDescription: string,
  templateId: string,
  customHtml: string | undefined,
  onStatus: (status: GenerationStatus) => void
): Promise<GenerateResult> {
  const res = await fetch(`${API_BASE}/resume/generate/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({
      resume_data: resumeData,
      job_description: jobDescription,
      template_id: templateId,
      custom_html: customHtml || null,
    }),
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Generation failed");
  }

  if (!res.body) {
    return generateResume(resumeData, jobDescription, templateId, customHtml);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: GenerateResult | null = null;

  const handleEvent = (rawEvent: string) => {
    const lines = rawEvent.split(/\r?\n/);
    const eventType =
      lines
        .find((line) => line.startsWith("event:"))
        ?.slice("event:".length)
        .trim() || "message";
    const dataText = lines
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice("data:".length).trim())
      .join("\n");

    if (!dataText) return;

    const data = JSON.parse(dataText);
    if (eventType === "status") {
      onStatus(data as GenerationStatus);
      return;
    }
    if (eventType === "result") {
      result = data as GenerateResult;
      return;
    }
    if (eventType === "error") {
      throw new Error(data.message || "Generation failed");
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });

    const events = buffer.split(/\r?\n\r?\n/);
    buffer = events.pop() || "";
    for (const event of events) {
      if (event.trim()) handleEvent(event);
    }

    if (done) break;
  }

  if (buffer.trim()) handleEvent(buffer);
  if (!result) throw new Error("Generation finished without a result.");

  return result;
}

// Clone layout from image
export async function cloneLayout(file: File): Promise<string> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/resume/clone-layout`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Clone failed");
  }

  const data = await res.json();
  return data.html_template;
}

// Get available templates
export async function getTemplates(): Promise<TemplateInfo[]> {
  const res = await fetch(`${API_BASE}/templates`);
  if (!res.ok) throw new Error("Failed to fetch templates");
  const data = await res.json();
  return data.templates;
}

// Download PDF from base64
export function downloadPdf(base64: string, filename: string = "resume.pdf") {
  const byteCharacters = atob(base64);
  const byteNumbers = new Array(byteCharacters.length);
  for (let i = 0; i < byteCharacters.length; i++) {
    byteNumbers[i] = byteCharacters.charCodeAt(i);
  }
  const byteArray = new Uint8Array(byteNumbers);
  const blob = new Blob([byteArray], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);

  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
