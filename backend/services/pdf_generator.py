"""
PDF Generator Service.
Converts rendered HTML to PDF using Playwright (headless Chromium).
Fast, zero-config, and produces pixel-perfect output.
"""

import asyncio
from playwright.async_api import async_playwright


# Singleton browser instance for performance (avoid cold start on every request)
_browser = None
_playwright = None
_browser_lock = asyncio.Lock()


async def _get_browser():
    """Get or create a singleton browser instance for performance."""
    global _browser, _playwright
    async with _browser_lock:
        if _browser is not None and _browser.is_connected():
            return _browser

        try:
            _playwright = await async_playwright().start()
            _browser = await _playwright.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
                timeout=60000,
            )
            return _browser
        except Exception as exc:
            await shutdown_browser()
            raise RuntimeError(
                "Playwright could not launch Chromium. "
                "On Windows, restart the backend after the event-loop fix. "
                "If this persists, run `playwright install chromium` and check local permissions."
            ) from exc


async def generate_pdf(html_content: str) -> bytes:
    """
    Convert rendered HTML to PDF bytes using Playwright.
    
    Args:
        html_content: Complete HTML string (with CSS) to convert.
        
    Returns:
        PDF file as bytes.
    """
    browser = await _get_browser()
    # JavaScript is unnecessary for a resume and would let malicious resume
    # text execute inside the renderer. External requests are blocked so
    # untrusted HTML cannot phone home or probe the internal network.
    page = await browser.new_page(java_script_enabled=False)

    async def _block_external(route):
        url = route.request.url.lower()
        if url.startswith(("data:", "about:", "blob:")):
            await route.continue_()
        else:
            await route.abort()

    try:
        await page.route("**/*", _block_external)
        # 'domcontentloaded' is enough because all CSS is inline.
        await page.set_content(html_content, wait_until="domcontentloaded")
        
        # Generate PDF with print-friendly settings
        pdf_bytes = await page.pdf(
            format="A4",
            print_background=True,
            margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
            prefer_css_page_size=True,
        )
        
        return pdf_bytes
    finally:
        await page.close()


async def shutdown_browser():
    """Clean up browser instance on app shutdown."""
    global _browser, _playwright
    if _browser:
        await _browser.close()
    if _playwright:
        await _playwright.stop()
    _browser = None
    _playwright = None
