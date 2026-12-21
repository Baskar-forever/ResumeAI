# ResumeAI

ResumeAI is an AI-powered resume tailoring platform that helps job seekers adapt a resume to a specific job description while preserving factual accuracy.

## What it does

* Parses resumes from PDF, DOCX, TXT, or pasted text
* Lets you choose the AI model in the UI: hosted provider models or open-source models that download once and run privately on your own laptop in the browser
* Lets you bring your own OpenRouter, Mistral, or Azure OpenAI API key: stored only in your browser, expires after 24 hours, and is never saved on the server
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
* AI: Azure OpenAI, Mistral, OpenRouter, optional self-hosted OpenAI-compatible endpoint (Ollama/LM Studio), browser-local open-source models via WebLLM + WebGPU, and browser-stored BYOK keys for OpenRouter, Mistral, and Azure OpenAI
* PDF generation: Playwright + Chromium
* Templating: Jinja2
* Frontend: HTML, Tailwind CSS, JavaScript

## Project Structure

* `backend/main.py` - FastAPI app entry point
* `backend/routers/resume.py` - upload, preview, generate, match, and clone endpoints
* `backend/routers/ai.py` - model catalog (`/api/ai/models`) and shared prompt builder (`/api/ai/prompts`)
* `backend/routers/templates.py` - template metadata and preview routes
* `backend/services/ai_engine.py` - resume parsing, JD analysis, optimization, retries, and provider routing
* `backend/services/model_registry.py` - selectable server and browser-local models
* `backend/static/local_ai.js` - WebLLM/WebGPU runtime for browser-local open-source models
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
# Optional extra OpenRouter models shown in the UI selector (comma-separated)
# OPENROUTER_EXTRA_MODELS=deepseek/deepseek-chat-v3:free,google/gemma-4-31b-it:free
# OPENROUTER_REASONING_ENABLED=false
# OPENROUTER_APP_URL=https://resumeai.works
# OPENROUTER_APP_TITLE=ResumeAI

# Optional model selector default (id from GET /api/ai/models)
# DEFAULT_MODEL_ID=openrouter:openrouter/free

# Optional self-hosted OpenAI-compatible server (Ollama, LM Studio, vLLM)
# LOCAL_LLM_ENDPOINT=http://localhost:11434/v1/chat/completions
# LOCAL_LLM_MODEL=qwen2.5:3b
# LOCAL_LLM_API_KEY=

# Retry/backoff for rate-limited (429) and 5xx provider responses
# LLM_MAX_RETRIES=2
# LLM_RETRY_BACKOFF_SECONDS=2

# Optional browser-local runtime CDN override
# WEBLLM_CDN_URL=https://esm.run/@mlc-ai/web-llm@0.2.89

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
* Rate limits (429): per-minute limits and 5xx errors are retried with exponential backoff plus jitter, honoring `Retry-After` up to 15s (`LLM_MAX_RETRIES`, default 2; `LLM_RETRY_BACKOFF_SECONDS`, default 2). Daily/account limits fail fast and put that provider on a 600s cooldown. Cooled-down providers are skipped and the UI marks them as rate-limited, with a message suggesting you wait, pick another model, or run a local model in your browser.
* `DEFAULT_MODEL_ID` sets the model preselected in the UI selector when that model is available. Otherwise the first available server model is used, falling back to a browser-local model if no server provider is configured.
* `LOCAL_LLM_ENDPOINT` (or `OLLAMA_ENDPOINT`) exposes a self-hosted OpenAI-compatible endpoint such as `ollama serve` with `LOCAL_LLM_MODEL=qwen2.5:3b`. This runs on the backend machine and appears in the selector as a free server model.

### Browser-local models (run on the user's laptop)

The AI model selector in the UI lists open-source models that download once and
run entirely inside the user's browser using WebLLM + WebGPU. No server API key
or server inference is used for these models: the frontend fetches the same
prompt templates from `/api/ai/prompts`, runs inference on the laptop, and sends
the structured result to the backend, which still applies normalization, the
truthfulness guard, one-page fitting, and PDF/DOCX/ATS rendering.

| Model ID | Model | One-time download | GPU memory | Notes |
| --- | --- | --- | --- | --- |
| `browser:qwen2.5-1.5b` | Qwen2.5 1.5B Instruct | ~1.2 GB | ~1.9 GB | Smallest/fastest, basic quality |
| `browser:llama-3.2-3b` | Llama 3.2 3B Instruct | ~2.0 GB | ~2.9 GB | Balanced quality |
| `browser:phi-3.5-mini` | Phi-3.5 Mini Instruct | ~2.3 GB | ~5.5 GB | Strong structured JSON output |
| `browser:deepseek-r1-7b` | DeepSeek-R1 Distill Qwen 7B | ~4.5 GB | ~5.9 GB | Best local quality, slowest; thinking blocks are stripped |

Requirements and caveats:

* A WebGPU-capable desktop browser (recent Chrome, Edge, or Safari 18+) with
  hardware acceleration enabled. Phones/tablets are intentionally blocked from
  browser-local models because they usually lack enough GPU memory and stable
  WebGPU; hosted models work normally on them. If WebGPU is unavailable or the
  browser is using a software renderer (SwiftShader/llvmpipe), the selector
  disables local options and explains why.
* On desktops with 2 or fewer logical CPU threads or 4 GB or less reported RAM,
  browser-local models are still selectable but show a low-power warning and
  recommend Qwen2.5 1.5B or a hosted model. In-browser inference always uses
  the GPU (WebGPU), never the CPU; for CPU-only machines use a hosted model or
  a self-hosted Ollama endpoint.
* x86_64 and arm64 desktops (for example Intel/AMD and Apple Silicon) both work
  with browser-local models when WebGPU is available and the GPU has enough
  memory. CPU architecture is shown for diagnostics only and does not gate
  local models.
* Models are cached by the browser after the first download (sizes above are
  approximate). All four use a 4,096-token context, so compact prompts are used
  automatically; very long resumes or job descriptions may need shortening.
* Local inference speed depends on the laptop GPU. Larger models such as the
  7B DeepSeek model are substantially slower than hosted APIs.
* The WebLLM runtime is loaded from `WEBLLM_CDN_URL` (default
  `https://esm.run/@mlc-ai/web-llm@0.2.89`), so the browser needs network access
  to that CDN the first time. Model weights come from Hugging Face MLC caches.
* Browser models are rejected if an endpoint tries to run them server-side; the
  UI always precomputes their results and sends them for final guardrails and
  rendering.
* OpenRouter reasoning is disabled by default (`OPENROUTER_REASONING_ENABLED=false`), because reasoning models can spend the entire token budget thinking and return no text. Set it to `true` to allow reasoning again; the app retries once without reasoning if a response comes back empty.
* `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` is optional and used for semantic scoring when present.
* Token and cost values in API responses are estimates. Update the `*_COST_PER_1M` rates to match your provider contract.
* OpenRouter returns the exact cost for each call. Free models report `$0`, even if the optional `OPENROUTER_*_COST_PER_1M` rates are set.
* The displayed usage covers the generation request: job-description analysis, resume optimization, and the optional cover letter. Resume upload parsing is a separate request and is not included in that total.
* Set `include_cover_letter: true` in a generate request to also produce a cover letter and cover-letter PDF.

#### Device compatibility and proof

See [`docs/LOCAL_AI_PROOF.md`](docs/LOCAL_AI_PROOF.md) for the full
compatibility matrix, how low-CPU/low-RAM and x86_64/ARM64 detection work,
what happens on phones, and an honest list of what the automated tests prove
versus what still requires a physical device. The proof suites can be run with:

```powershell
node tests\test_local_ai_runtime.mjs
.venv\Scripts\python.exe tests\proof_ui_devices.py
```

### Bring your own API keys (BYOK)

The public site uses shared server keys by default, so free-tier quotas (for
example OpenRouter's shared free models) can return `429 Too Many Requests`. The
**AI Models & API Keys** panel (also reachable from "Use your own API key" in the
model selector on step 1, step 4, and the sidebar) lets each visitor save their
own keys for:

* **OpenRouter** - API key plus an optional model override (default `openrouter/free`)
* **Mistral AI** - API key plus an optional model override (default `mistral-small-latest`)
* **Azure OpenAI** - API key, `https://<resource>.openai.azure.com` endpoint, deployment name, and optional API version

How keys are handled:

* Keys are stored only in the browser's `localStorage` under `resumeai_byok_v1`
  with a timestamp. They automatically expire after 24 hours; expired keys are
  pruned on page load and by a timer while the page stays open.
* For AI requests, the browser sends the active keys in an `X-AI-Credentials`
  header (base64-encoded JSON) to the same origin. The backend keeps them in a
  per-request context only, never logs them, and never writes them to disk or a
  database. No backend environment variable is required for BYOK.
* Azure endpoints are validated server-side and must be HTTPS Microsoft Azure
  hosts (`.openai.azure.com`, `.cognitiveservices.azure.com`,
  `.services.ai.azure.com`, and sovereign equivalents) to prevent SSRF.
* With a user key supplied, `/api/ai/models` marks that provider's model with
  `using_user_key: true`, and the selector labels it "your key". User keys take
  precedence over server keys for the same provider. BYOK calls are not blocked
  by server-wide provider cooldowns, and their failures do not trigger a global
  cooldown.
* Keys live unencrypted in browser storage for the duration of their 24-hour
  lifetime. Use restricted or spend-limited keys and clear them on shared
  computers ("Clear all keys" in the panel). Browser-local WebGPU models need no
  API key at all.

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

* `POST /api/resume/upload` - upload a PDF/DOCX/TXT resume or paste resume text; accepts `model_id` to pick a server model, or `text_only=true` to return raw text for browser-local extraction
* `POST /api/resume/parse-result` - normalize browser-local resume extraction JSON
* `POST /api/resume/parse-jd` - normalize browser-local job-description analysis JSON
* `POST /api/resume/questions` - generate clarifying questions before tailoring (accepts `model_id` or precomputed `jd_analysis`)
* `POST /api/resume/preview` - return HTML preview plus evaluation data
* `POST /api/resume/generate` - generate an optimized PDF, DOCX, ATS preflight, and optional cover letter (accepts `model_id`, or precomputed `jd_analysis`/`optimized_result`/`cover_letter_text` from browser-local models)
* `POST /api/resume/generate/stream` - stream generation progress over Server-Sent Events
* `POST /api/resume/match` - compute match score only, without rewriting
* `POST /api/resume/clone-layout` - clone a resume layout from PDF or image

### AI model routes

* `GET /api/ai/models` - list server and browser-local models with cost, location, download/VRAM requirements, availability, and `using_user_key` when the request supplies a BYOK key
* `POST /api/ai/prompts` - return the system/user prompt for one pipeline stage (`extract`, `jd`, `optimize`, `cover_letter`), with compact prompts for browser-local models

AI routes and resume routes accept an optional `X-AI-Credentials` header with
base64-encoded JSON, for example:

```json
{
  "openrouter": {"api_key": "sk-or-...", "model": "openrouter/free"},
  "mistral": {"api_key": "...", "model": "mistral-small-latest"},
  "azure": {
    "api_key": "...",
    "endpoint": "https://your-resource.openai.azure.com",
    "deployment": "gpt-4o-mini",
    "api_version": "2024-12-01-preview"
  }
}
```

The header is limited to 16 KB and validated per request; malformed headers or
invalid Azure endpoints return `400` with a clear message. Keys are request
scoped and never persisted.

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
