"""
AI Resume Tailoring Tool — FastAPI Backend
Main entry point.
"""

import asyncio
import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app startup and shutdown events."""
    # Startup: nothing needed (browser launches lazily)
    yield
    # Shutdown: clean up Playwright browser
    await shutdown_browser()


app = FastAPI(
    title="AI Resume Tailoring Tool",
    description="Upload your resume, paste a job description, and get a tailored PDF in seconds.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "https://resumeai.works", "https://www.resumeai.works", "http://resumeai.works", "http://www.resumeai.works"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(resume.router)
app.include_router(templates.router)
app.mount("/static", StaticFiles(directory="/home/ubuntu/ResumeAI/backend/static"), name="static")


@app.get("/")
async def serve_landing_page():
    """Serves the marketing landing page."""
    with open("/home/ubuntu/ResumeAI/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/sitemap.xml")
async def serve_sitemap():
    """Serves the XML sitemap for Google Search Console."""
    return FileResponse("/home/ubuntu/ResumeAI/sitemap.xml", media_type="application/xml")

@app.get("/robots.txt")
async def serve_robots():
    """Serves the robots.txt file for web crawlers."""
    return FileResponse("/home/ubuntu/ResumeAI/robots.txt", media_type="text/plain")

@app.get("/app")
async def serve_app_interface():
    """Serves the actual Resume Builder application."""
    with open("/home/ubuntu/ResumeAI/ui.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "AI Resume Tailoring Tool"}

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


frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
