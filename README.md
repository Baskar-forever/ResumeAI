# ResumeAI

ResumeAI is an AI-powered resume tailoring platform that helps job seekers adapt a resume to a specific job description while preserving factual accuracy.

## What it does

* Parses resumes from PDF, DOCX, TXT, or pasted text
* Analyzes job descriptions for required and preferred skills
* Asks clarifying questions before rewriting content
* Shows job skills your resume does not evidence and lets you confirm only the ones you actually have
* Tailors resume content with AI while a truthfulness guard blocks unsupported skills from being added
* Fits every generated resume PDF to exactly one A4 page, trimming only the least relevant content when needed
* Renders ATS-friendly resume templates
* Generates PDF output with Playwright
* Exports an editable DOCX copy of the tailored resume
* Optionally writes a matching cover letter and cover-letter PDF
* Runs an ATS preflight check (page count, text extraction, contact info, dates, keyword coverage)
* Reports exact token usage and an estimated API cost for each tailored resume
* Streams generation progress over SSE
* Computes a fast match score without rewriting the resume
* Supports a browser extension workflow for supported job sites

## Truthfulness guard

A job description is a list of what the employer wants, not proof of what the
candidate knows. The optimizer therefore treats missing job skills as gaps,
never as facts:

* The evidence step lists required/preferred skills that are absent from the
  resume. The candidate can tick only the ones they can defend in an interview.
* `backend/services/skill_guard.py` filters the tailored `core_skills` against
  the original resume, the candidate's notes, and those confirmations. A
  requirement the candidate has no evidence for cannot be added by a model.
* If a rewrite puts an unsupported skill into the summary or a project tech
  stack, that field is restored to the original text.
* Mentions inside bullets are flagged in the review panel instead of being
  silently rewritten, so the candidate can remove or substantiate them.
* Every omitted skill is returned as `omitted_skills` and shown in the UI.

## One-page policy

Every generated resume PDF is checked after rendering and must be exactly one
A4 page. If the content is too long, `backend/services/page_fitter.py` first
tightens section spacing, then scales the layout down to a readable floor, and
only then trims the least relevant bullets, projects, or older roles. Trimming
never adds or rewrites facts. The final trimmed resume is what the UI, PDF, and
DOCX all use, and the changes are reported as `layout_notes`.

## Tech Stack

* Backend: Python, FastAPI, AsyncIO
* AI: Azure OpenAI with Mistral and OpenRouter free-model fallback
* PDF generation: Playwright + Chromium
* Templating: Jinja2
* Frontend: HTML, Tailwind CSS, JavaScript

## Project Structure

* `backend/main.py` - FastAPI app entry point
* `backend/routers/resume.py` - upload, preview, generate, match, and clone endpoints
* `backend/routers/templates.py` - template metadata and preview routes
* `backend/services/ai_engine.py` - resume parsing, JD analysis, and optimization
* `backend/services/pdf_generator.py` - HTML to PDF rendering
* `backend/services/page_fitter.py` - guarantees every resume PDF is one page
* `backend/services/docx_generator.py` - editable DOCX export
* `backend/services/ats_checker.py` - deterministic ATS preflight checks
* `backend/services/template_engine.py` - template rendering
* `backend/services/evaluator.py` - score and diff logic
* `backend/services/skill_guard.py` - blocks unsupported skills and detects unverified claim mentions
* `backend/services/observability.py` - structured request/LLM logging
* `backend/models/schemas.py` - request and response models

## Quick Start

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/ResumeAI.git
cd ResumeAI
```

### 2. Configure environment variables

Create `backend/.env`:

```env
AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_DEPLOYMENT=
AZURE_OPENAI_API_VERSION=2024-12-01-preview
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=

AI_PROVIDER=azure_fallback
MISTRAL_API_KEY=
MISTRAL_MODEL=mistral-small-latest

# OpenRouter free models ($0). Create a key at https://openrouter.ai/keys
OPENROUTER_API_KEY=
OPENROUTER_MODEL=openrouter/free
# OPENROUTER_REASONING_ENABLED=false
# OPENROUTER_APP_URL=https://resumeai.works
# OPENROUTER_APP_TITLE=ResumeAI

PROMPT_VERSION=2026-06-30.1
AI_CACHE_MAXSIZE=100
AI_CACHE_TTL_SECONDS=1800
MAINTENANCE_MODE=false

# Optional estimate rates (USD per 1M tokens). Keep them in sync with billing.
AZURE_INPUT_COST_PER_1M=0.15
AZURE_OUTPUT_COST_PER_1M=0.60
MISTRAL_INPUT_COST_PER_1M=0.10
MISTRAL_OUTPUT_COST_PER_1M=0.30

# Optional abuse protection (in-memory, per worker)
RATE_LIMIT_PER_MINUTE=40
TRUST_PROXY_HEADERS=false
```

Notes:

* `AI_PROVIDER=azure_fallback` tries Azure first, then Mistral, then OpenRouter.
* `AI_PROVIDER=azure` forces Azure only.
* `AI_PROVIDER=mistral` forces Mistral only.
* `AI_PROVIDER=openrouter` forces OpenRouter only. `free` and `openrouter_free` are accepted aliases.
* `OPENROUTER_MODEL=openrouter/free` routes each request to a free model. You can also pin a specific free model such as `meta/muse-ember-1.1:free` or `google/gemma-4-31b-it:free`.
* OpenRouter reasoning is disabled by default (`OPENROUTER_REASONING_ENABLED=false`), because reasoning models can spend the entire token budget thinking and return no text. Set it to `true` to allow reasoning again; the app retries once without reasoning if a response comes back empty.
* `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` is optional and used for semantic scoring when present.
* Token and cost values in API responses are estimates. Update the `*_COST_PER_1M` rates to match your provider contract.
* OpenRouter returns the exact cost for each call. Free models report `$0`, even if the optional `OPENROUTER_*_COST_PER_1M` rates are set.
* The displayed usage covers the generation request: job-description analysis, resume optimization, and the optional cover letter. Resume upload parsing is a separate request and is not included in that total.
* Set `include_cover_letter: true` in a generate request to also produce a cover letter and cover-letter PDF.

### 3. Install dependencies

```bash
cd backend
pip install -r requirements.txt
playwright install chromium
```

### 4. Run the app

From the `backend` folder:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Or from the repository root:

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Open <http://localhost:8000/app>. The backend adds its own folder to the
Python path and loads `backend/.env` explicitly, so both commands work.

> No system Poppler install is needed: PDF-to-image conversion for layout
> cloning uses PyMuPDF, which installs from `pip`.

For a production Linux host:

```bash
cd backend
gunicorn main:app -k uvicorn.workers.UvicornWorker -w 2 -b 0.0.0.0:8000
```

Keep the worker count low: each worker starts its own Chromium instance for PDF
rendering, so memory grows quickly on small free-tier hosts.

On Windows, PDF rendering runs on a dedicated Proactor thread inside each
worker. That keeps `--reload` and `--workers` working, because uvicorn switches
Windows to the Selector event loop in those modes and the Selector loop cannot
launch Chromium's subprocess.

## API Endpoints

### Resume workflow

* `POST /api/resume/upload` - upload a PDF/DOCX/TXT resume or paste resume text
* `POST /api/resume/questions` - generate clarifying questions before tailoring
* `POST /api/resume/preview` - return HTML preview plus evaluation data
* `POST /api/resume/generate` - generate an optimized PDF, DOCX, ATS preflight, and optional cover letter
* `POST /api/resume/generate/stream` - stream generation progress over Server-Sent Events
* `POST /api/resume/match` - compute match score only, without rewriting
* `POST /api/resume/clone-layout` - clone a resume layout from PDF or image

### Supporting routes

* `GET /api/templates` - list available templates
* `GET /api/templates/{template_id}/preview` - render a template preview
* `GET /api/health` - health check
* `GET /maintenance` - maintenance page
* `GET /privacy` - privacy policy
* `GET /terms` - terms of service
* `GET /extension-permissions` - extension permissions page
* `GET /robots.txt` - robots file
* `GET /sitemap.xml` - sitemap

## Templates

Available template IDs:

* `classic`
* `classic_blue`
* `modern`
* `developer`
* `compact`

## Browser Extension

ResumeAI includes a Microsoft Edge extension that helps users tailor resumes directly from supported job application pages.

Supported platforms currently include:

* LinkedIn
* Indeed

## Development Notes

* The backend is designed to run from `backend/main.py`.
* The app uses request-scoped logging and includes an `x-request-id` response header.
* Resume generation is structured as:
  * upload
  * JD analysis
  * optimization
  * template rendering
  * PDF generation
* Clarifying questions are used to avoid inventing missing facts.

## Roadmap

* Gemini support
* Additional LLM providers
* Bring Your Own API Key (BYOK)
* Extension enhancements
* More automated tests for the resume pipeline

## Demo

* Website: https://resumeai.works
* Privacy Policy: https://resumeai.works/privacy
* Terms of Service: https://resumeai.works/terms
* Extension Permissions: https://resumeai.works/extension-permissions

## Disclaimer

ResumeAI is designed to assist with resume customization and does not guarantee interviews, job offers, employment outcomes, or ATS rankings.

Users are responsible for reviewing generated content before submitting applications.

## Author

Baskar R

LinkedIn: [Baskar R](https://www.linkedin.com/in/baskar-g-ceo/)

## License

MIT License
