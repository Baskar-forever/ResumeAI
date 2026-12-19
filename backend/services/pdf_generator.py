"""
PDF Generator Service.
Converts rendered HTML to PDF using Playwright (headless Chromium).
Fast, zero-config, and produces pixel-perfect output.

Why a dedicated worker thread:
    Playwright launches Chromium as a subprocess, and on Windows only the
    Proactor event loop supports subprocesses. uvicorn's reload/worker mode
    forces the Selector event loop policy, so Chromium launch failed with
    NotImplementedError even though the app requested a Proactor loop (the
    server loop already existed by then). Running Playwright on its own
    thread with its own Proactor loop keeps PDF generation working no matter
    how the server was started.
"""

import asyncio
import os
import threading

from playwright.async_api import async_playwright


_LAUNCH_ERROR = (
    "Playwright could not launch Chromium: {reason}. "
    "Run `playwright install chromium` with the same Python environment that "
    "runs the backend, then restart it. If it still fails, check that the "
    "browser files under the Playwright cache are readable."
)


class _BrowserWorker:
    """Owns a Proactor event loop thread plus the shared browser instance."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._started = threading.Event()
        self._guard = threading.Lock()
        self._browser = None
        self._playwright = None
        self._browser_lock: asyncio.Lock | None = None

    # ── Lifecycle ────────────────────────────────────────────────────────────
    def start(self, timeout: float = 30.0) -> None:
        """Start the worker thread if it is not already running."""
        with self._guard:
            if (
                self._loop is not None
                and self._loop.is_running()
                and self._thread is not None
                and self._thread.is_alive()
            ):
                return
            self._started.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="resumeai-pdf",
                daemon=True,
            )
            self._thread.start()

        if not self._started.wait(timeout):
            raise RuntimeError(
                _LAUNCH_ERROR.format(reason="the PDF worker thread did not start")
            )

    def _run(self) -> None:
        # A policy change only affects loops created afterwards, so it is safe
        # to request Proactor here even when the server uses a Selector loop.
        if os.name == "nt" and hasattr(asyncio, "WindowsProactorEventLoopPolicy"):
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._browser_lock = asyncio.Lock()
        self._loop = loop
        self._started.set()

        try:
            loop.run_forever()
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            self._loop = None
            self._browser_lock = None
            self._browser = None
            self._playwright = None

    # ── Browser (runs on the worker loop) ────────────────────────────────────
    async def get_browser(self):
        if self._browser is not None and self._browser.is_connected():
            return self._browser

        assert self._browser_lock is not None
        async with self._browser_lock:
            if self._browser is not None and self._browser.is_connected():
                return self._browser

            await self.close_browser()
            try:
                self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                    timeout=60000,
                )
            except Exception as exc:
                await self.close_browser()
                raise RuntimeError(
                    _LAUNCH_ERROR.format(reason=str(exc) or exc.__class__.__name__)
                ) from exc
            return self._browser

    async def close_browser(self) -> None:
        browser, playwright = self._browser, self._playwright
        self._browser = None
        self._playwright = None
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                pass
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:
                pass

    # ── Request helper ───────────────────────────────────────────────────────
    def loop(self) -> asyncio.AbstractEventLoop:
        self.start()
        loop = self._loop
        if loop is None or not loop.is_running():
            self.start()
            loop = self._loop
        if loop is None or not loop.is_running():
            raise RuntimeError(
                _LAUNCH_ERROR.format(reason="the PDF event loop is not running")
            )
        return loop


_worker = _BrowserWorker()


async def _render_pdf(html_content: str, scale: float = 1.0) -> bytes:
    browser = await _worker.get_browser()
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

        # Generate PDF with print-friendly settings. Chromium's print scale
        # lets the one-page fitter shrink the layout before content is cut.
        return await page.pdf(
            format="A4",
            print_background=True,
            margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
            prefer_css_page_size=True,
            scale=max(0.1, min(2.0, float(scale))),
        )
    finally:
        await page.close()


async def generate_pdf(html_content: str, scale: float = 1.0) -> bytes:
    """
    Convert rendered HTML to PDF bytes using Playwright.

    Args:
        html_content: Complete HTML string (with CSS) to convert.
        scale: Chromium print scale (1.0 = 100%). Smaller values fit more
            content on a page and are used by the one-page resume fitter.
    """
    loop = _worker.loop()
    future = asyncio.run_coroutine_threadsafe(
        _render_pdf(html_content, scale), loop
    )
    return await asyncio.wrap_future(future)


async def shutdown_browser():
    """Clean up the worker thread and browser instance on app shutdown."""
    loop = _worker._loop
    if loop is None:
        return

    if loop.is_running():
        try:
            await asyncio.wrap_future(
                asyncio.run_coroutine_threadsafe(_worker.close_browser(), loop)
            )
        except Exception:
            pass

    try:
        loop.call_soon_threadsafe(loop.stop)
    except RuntimeError:
        pass

    thread = _worker._thread
    if thread is not None and thread.is_alive():
        await asyncio.to_thread(thread.join, 10)
