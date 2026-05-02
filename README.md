# ResumeAI

ResumeAI is an AI resume tailoring app with an explainable evaluation layer. It does not just ask an LLM to invent a score. It now returns:

- a deterministic `real_score`
- the LLM's own `llm_score` for comparison
- matched and missing JD keywords
- a human-readable diff showing what changed in the optimized resume

## What Makes It Useful

- **Explainable scoring:** `real_score = 0.6 * keyword_score + 0.4 * semantic_score`
- **Deterministic keyword match:** JD skills/keywords are matched against resume evidence, not guessed by the model
- **Semantic alignment:** JD text is compared against the resume summary and experience using embeddings when configured
- **Diff view:** the API returns updated bullets, added JD keywords, and reordered skills
- **Caching:** repeated resume parsing and JD analysis are cached in memory by text hash
- **PDF output:** Playwright renders the final resume to a consistent downloadable PDF

## Scoring Model

ResumeAI now returns two scores:

- `llm_score`: the model's self-reported score from the optimization step
- `real_score`: the backend's explainable score used by the UI

`real_score` is computed as:

```text
real_score = 0.6 * keyword_score + 0.4 * semantic_score
```

Keyword score is based on exact JD term coverage.

Semantic score compares:

- job description vs resume summary
- job description vs resume experience/projects

When `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` is configured, semantic scoring uses Azure OpenAI embeddings plus cosine similarity. If that deployment is not configured, the backend falls back to deterministic token overlap so the pipeline still works.

## API Response Shape

`/api/resume/generate` now returns:

```json
{
  "match_score": 78,
  "llm_score": 85,
  "real_score": 78,
  "matched_keywords": ["Python", "FastAPI", "AWS"],
  "missing_keywords": ["Kubernetes"],
  "evaluation": {
    "keyword_score": 72,
    "semantic_score": 86,
    "summary_semantic_score": 82,
    "experience_semantic_score": 88,
    "semantic_method": "azure_openai_embeddings"
  },
  "changes": {
    "updated_bullets": [],
    "added_keywords": ["FastAPI", "AWS"],
    "reordered_skills": []
  },
  "optimized_resume": {},
  "pdf_base64": "..."
}
```

## Stack

### Backend
- Python 3.10+
- FastAPI
- Azure OpenAI
- DeepDiff
- Playwright
- Jinja2

### Frontend
- React
- TypeScript
- Vite

## Setup

### Prerequisites
- Node.js 18+
- Python 3.10+
- Azure OpenAI access

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
uvicorn main:app --reload
```

Create `backend/.env`:

```env
AZURE_OPENAI_API_KEY=your_key
AZURE_OPENAI_ENDPOINT=your_endpoint
AZURE_OPENAI_DEPLOYMENT=your_chat_deployment
AZURE_OPENAI_API_VERSION=2024-12-01-preview
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=your_embedding_deployment
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Notes

- JD analysis and resume parsing are cached. Optimization is intentionally not cached because it depends on both documents and template choices.
- The UI highlights additions in green and modifications in yellow so users can see exactly what changed instead of trusting a black-box output.
