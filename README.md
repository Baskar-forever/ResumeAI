# ResumeAI

ResumeAI is an AI-powered resume tailoring platform that helps job seekers customize resumes for specific job descriptions while preserving the accuracy of their original experience.

The project focuses on improving resume relevance, ATS compatibility, and application quality through AI-assisted resume optimization.

## Features

* Resume parsing from PDF
* Job description analysis
* AI-assisted resume tailoring
* ATS-friendly PDF generation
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

Create a `.env` file:

```env
AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_DEPLOYMENT=
```

### Install Dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### Run Application

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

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

