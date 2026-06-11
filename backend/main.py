"""
AI Resume Tailoring Tool — FastAPI Backend
Main entry point.
"""

import asyncio
import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from fastapi.responses import HTMLResponse, FileResponse

load_dotenv()

# Playwright requires a Windows event loop policy with subprocess support.
if os.name == "nt" and hasattr(asyncio, "WindowsProactorEventLoopPolicy"):
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from routers import resume, templates
from services.pdf_generator import shutdown_browser
from services.ai_engine import MAINTENANCE_MODE   # ← single source of truth


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await shutdown_browser()


app = FastAPI(
    title="AI Resume Tailoring Tool",
    description="Upload your resume, paste a job description, and get a tailored PDF in seconds.",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://resumeai.works",
        "https://www.resumeai.works",
        "http://resumeai.works",
        "http://www.resumeai.works",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Maintenance-mode middleware ────────────────────────────────────────────────
# When MAINTENANCE_MODE=true in .env:
#   • /api/health   → still works (for uptime monitors)
#   • /maintenance  → still accessible (so the page loads)
#   • everything else → served from maintenance.html with HTTP 503
@app.middleware("http")
async def maintenance_gate(request: Request, call_next):
    if not MAINTENANCE_MODE:
        return await call_next(request)

    allowed = {"/maintenance", "/api/health", "/robots.txt", "/favicon.ico"}
    path = request.url.path

    # Allow static assets (css, js served from CDN so this mainly covers
    # the Tailwind CDN request the maintenance page itself makes)
    if path in allowed or path.startswith("/static/"):
        return await call_next(request)

    # API callers get a JSON 503 (so mobile/extension shows a proper message)
    if path.startswith("/api/"):
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=503,
            content={
                "detail": "ResumeAI is currently under maintenance. Please try again shortly.",
                "maintenance": True,
            },
        )

    # Browser requests get the maintenance page
    maintenance_path = "/home/ubuntu/ResumeAI/maintenance.html"
    if os.path.exists(maintenance_path):
        with open(maintenance_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read(), status_code=503)

    return HTMLResponse("<h1>Under Maintenance</h1>", status_code=503)


# ── Routers & static files ────────────────────────────────────────────────────
app.include_router(resume.router)
app.include_router(templates.router)
app.mount("/static", StaticFiles(directory="/home/ubuntu/ResumeAI/backend/static"), name="static")


# ── Page routes ───────────────────────────────────────────────────────────────
@app.get("/")
async def serve_landing_page():
    with open("/home/ubuntu/ResumeAI/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/app")
async def serve_app_interface():
    with open("/home/ubuntu/ResumeAI/ui.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/maintenance")
async def serve_maintenance_page():
    """Always accessible — useful to check the maintenance page while site is live."""
    with open("/home/ubuntu/ResumeAI/maintenance.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/privacy")
async def serve_privacy():
    with open("/home/ubuntu/ResumeAI/privacy.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/terms")
async def serve_terms():
    with open("/home/ubuntu/ResumeAI/terms.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/extension-permissions")
async def serve_extension_permissions():
    with open("/home/ubuntu/ResumeAI/extension-permissions.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/sitemap.xml")
async def serve_sitemap():
    return FileResponse("/home/ubuntu/ResumeAI/sitemap.xml", media_type="application/xml")


@app.get("/robots.txt")
async def serve_robots():
    return FileResponse("/home/ubuntu/ResumeAI/robots.txt", media_type="text/plain")


@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy" if not MAINTENANCE_MODE else "maintenance",
        "service": "AI Resume Tailoring Tool",
        "maintenance_mode": MAINTENANCE_MODE,
    }


# ── Optional: serve built frontend dist ──────────────────────────────────────
frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)