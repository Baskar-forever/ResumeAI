# ResumeAI

ResumeAI is an AI-powered resume tailoring platform that helps job seekers customize resumes for specific job descriptions while preserving the accuracy of their original experience.

The project focuses on improving resume relevance, ATS compatibility, and application quality through AI-assisted resume optimization.

## Features

* Resume parsing from PDF or pasted text
* Job description analysis
* Clarifying questions before generation
* AI-assisted resume tailoring
* ATS-friendly PDF generation
* Live streaming generation progress
* Fast resume matching and scoring
* Browser extension integration (Microsoft Edge)
* FastAPI-based asynchronous backend
* Privacy-focused processing

## Technology Stack

### Backend

* Python
* FastAPI
* AsyncIO

### AI

* Azure OpenAI

### PDF Generation

* Playwright
* Headless Chromium

### Frontend

* HTML
* Tailwind CSS
* JavaScript

### Infrastructure

* Oracle Cloud Free Tier

## Architecture

User Upload
↓
Resume Parsing
↓
Job Description Analysis
↓
AI Tailoring Engine
↓
Resume Generation
↓
PDF Export

## Quick Start

### Clone Repository

```bash
git clone https://github.com/YOUR_USERNAME/ResumeAI.git
cd ResumeAI
```

### Environment Variables

Create a `.env` file in `backend/`:

```env
AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_DEPLOYMENT=
AZURE_OPENAI_API_VERSION=2024-12-01-preview
AI_PROVIDER=azure_fallback
MISTRAL_API_KEY=
MISTRAL_MODEL=mistral-small-latest
MAINTENANCE_MODE=false
```

### Install Dependencies

```bash
cd backend
pip install -r requirements.txt
playwright install chromium
```

### Run Application

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

If you run from the repo root, set `PYTHONPATH=.` or use the `backend.main:app` import path exactly as shown above.

## API Endpoints

Core resume workflow:

* `POST /api/resume/upload` - upload a PDF resume or paste text
* `POST /api/resume/questions` - generate clarifying questions before optimization
* `POST /api/resume/preview` - return HTML preview plus evaluation data
* `POST /api/resume/generate` - generate optimized resume PDF
* `POST /api/resume/generate/stream` - stream generation progress over SSE
* `POST /api/resume/match` - compute match score without rewriting the resume
* `POST /api/resume/clone-layout` - clone a resume layout from image or PDF

Supporting routes:

* `GET /api/templates` - list available templates
* `GET /api/templates/{template_id}/preview` - render a template preview
* `GET /api/health` - health check
* `GET /maintenance` - maintenance page

## Browser Extension

ResumeAI includes a Microsoft Edge extension that helps streamline resume tailoring directly from supported job application pages.

Supported platforms currently include:

* LinkedIn
* Indeed

## Roadmap

* Gemini support
* Additional LLM providers
* Bring Your Own API Key (BYOK)
* OpenRouter integration
* Extension enhancements
* More automated tests for the resume pipeline
* Open-source community contributions

## Demo

Website:
https://resumeai.works

Privacy Policy:
https://resumeai.works/privacy

Terms of Service:
https://resumeai.works/terms

Extension Permissions:
https://resumeai.works/extension-permissions

## Disclaimer

ResumeAI is designed to assist with resume customization and does not guarantee interviews, job offers, employment outcomes, or ATS rankings.

Users are responsible for reviewing generated content before submitting applications.

## Author

Baskar R

LinkedIn: [<your-linkedin>](https://www.linkedin.com/in/baskar-g-ceo/)

## License

MIT License
