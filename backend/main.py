"""
AI Resume Tailoring Tool — FastAPI Backend
Main entry point.
"""

import asyncio
import os
from pathlib import Path
from contextlib import asynccontextmanager
import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from fastapi.responses import HTMLResponse, FileResponse

load_dotenv()

# Playwright requires a Windows event loop policy with subprocess support.
if os.name == "nt" and hasattr(asyncio, "WindowsProactorEventLoopPolicy"):
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from backend.routers import resume, templates
from backend.services.pdf_generator import shutdown_browser
from backend.services.ai_engine import MAINTENANCE_MODE   # ← single source of truth
from backend.services.observability import (
    configure_logging,
    new_request_id,
    set_request_id,
    reset_request_id,
    get_logger,
    log_event,
    now_ms,
)

configure_logging()

# Dynamically find the project directories
BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent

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
@app.middleware("http")
async def maintenance_gate(request: Request, call_next):
    if not MAINTENANCE_MODE:
        return await call_next(request)

    allowed = {"/maintenance", "/api/health", "/robots.txt", "/favicon.ico"}
    path = request.url.path

    if path in allowed or path.startswith("/static/"):
        return await call_next(request)

    if path.startswith("/api/"):
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=503,
            content={
                "detail": "ResumeAI is currently under maintenance. Please try again shortly.",
                "maintenance": True,
            },
        )

    maintenance_path = ROOT_DIR / "maintenance.html"
    if os.path.exists(maintenance_path):
        with open(maintenance_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read(), status_code=503)

    return HTMLResponse("<h1>Under Maintenance</h1>", status_code=503)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or new_request_id()
    token = set_request_id(request_id)
    start_ms = now_ms()
    logger = get_logger("resumeai.request")

    try:
        response = await call_next(request)
        duration_ms = now_ms() - start_ms
        response.headers["x-request-id"] = request_id
        log_event(
            logger,
            "request_completed",
            request_id=request_id,
            endpoint=request.url.path,
            method=request.method,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response
    except Exception as exc:
        duration_ms = now_ms() - start_ms
        log_event(
            logger,
            "request_failed",
            request_id=request_id,
            endpoint=request.url.path,
            method=request.method,
            duration_ms=duration_ms,
            error_type=exc.__class__.__name__,
        )
        raise
    finally:
        reset_request_id(token)


# ── Routers & static files ────────────────────────────────────────────────────
app.include_router(resume.router)
app.include_router(templates.router)
app.mount("/static", StaticFiles(directory=BACKEND_DIR / "static"), name="static")


# ── Page routes ───────────────────────────────────────────────────────────────
@app.get("/")
async def serve_landing_page():
    with open(ROOT_DIR / "index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/app")
async def serve_app_interface():
    with open(ROOT_DIR / "ui.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/maintenance")
async def serve_maintenance_page():
    with open(ROOT_DIR / "maintenance.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/privacy")
async def serve_privacy():
    with open(ROOT_DIR / "privacy.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/terms")
async def serve_terms():
    with open(ROOT_DIR / "terms.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/extension-permissions")
async def serve_extension_permissions():
    with open(ROOT_DIR / "extension-permissions.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/sitemap.xml")
async def serve_sitemap():
    return FileResponse(ROOT_DIR / "sitemap.xml", media_type="application/xml")


@app.get("/robots.txt")
async def serve_robots():
    return FileResponse(ROOT_DIR / "robots.txt", media_type="text/plain")


@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy" if not MAINTENANCE_MODE else "maintenance",
        "service": "AI Resume Tailoring Tool",
        "maintenance_mode": MAINTENANCE_MODE,
    }


# ── Optional: serve built frontend dist ──────────────────────────────────────
frontend_dist = ROOT_DIR / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
