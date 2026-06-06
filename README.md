# ResumeAI: AI-Powered Resume Tailoring

ResumeAI is a high-performance, stateless SaaS platform that helps job seekers land more interviews by instantly tailoring their master resumes to specific job descriptions. 

Built for speed and ATS (Applicant Tracking System) compatibility, ResumeAI uses advanced semantic analysis to highlight relevant skills and experience without fabricating information.

## Key Features

*   **Precision-Tailoring Engine**: Uses semantic mapping to align your experience with job-specific keywords.
*   **ATS-Optimized Formatting**: Generates pixel-perfect PDFs designed for maximum readability by automated recruiting software.
*   **Impact Quantification**: Automatically restructures experience bullets to prioritize measurable outcomes and action verbs.
*   **Privacy-First Architecture**: Stateless processing means your data is never stored on a server; it is processed in memory and discarded.
*   **Hallucination Prevention**: Strict constraints ensure the AI never fabricates skills or history.

## Technology Stack

*   **Backend**: FastAPI (Python) for asynchronous, high-concurrency request handling.
*   **AI Engine**: Azure OpenAI (GPT-5.3-chat) for semantic extraction and optimization.
*   **PDF Engine**: Headless Chromium (Playwright) for precise, print-optimized document rendering.
*   **Frontend**: Tailwind CSS for a modern, responsive user interface.

## Quick Start

1.  **Clone the repository**:
```bash
    git clone [https://github.com/yourusername/ResumeAI.git](https://github.com/yourusername/ResumeAI.git)
    cd ResumeAI
    ```

2.  **Environment Setup**:
    Create a `.env` file in the `backend/` directory with your Azure OpenAI credentials:
```env
    AZURE_OPENAI_ENDPOINT=your_endpoint
    AZURE_OPENAI_API_KEY=your_key
    AZURE_OPENAI_DEPLOYMENT=gpt-5.3-chat
    ```

3.  **Install Dependencies**:
```bash
    pip install -r requirements.txt
    playwright install chromium
    ```

4.  **Run the Backend**:
```bash
    python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
    ```

## Our Approach

ResumeAI bridges the gap between your actual experience and recruiter expectations through four pillars:
*   **Semantic JD Mapping**: Uses concept clustering to understand the context of job requirements.
*   **Hallucination Prevention**: Enforces strict factual constraints so your resume remains truthful.
*   **ATS-Ready Structure**: Standardized, clean HTML templates ensuring perfect parsing.
*   **Impact Quantification**: Restructures content to highlight measurable achievements.

## License

This project is proprietary software developed by Baskar R.