"""Proof tests for mobile, low-CPU, WebGPU-unavailable, and WebLLM recovery UX.

Starts the real FastAPI app on a free local port and runs Chromium through
Playwright. It does NOT run real WebGPU inference; it proves the shipped
local_ai.js / main.js behavior against emulated devices and a fake WebLLM module.

Run from the repository root with the project's virtualenv:
    .venv\\Scripts\\python.exe tests\\proof_ui_devices.py
"""

import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
BASE_URL = os.getenv("PROOF_BASE_URL", "").rstrip("/")
SERVER_ID = "openrouter:openrouter/free"
BROWSER_QWEN = "browser:qwen2.5-1.5b"
BROWSER_DEEPSEEK = "browser:deepseek-r1-7b"
QWEN_RUNTIME_ID = "Qwen2.5-1.5B-Instruct-q4f32_1-MLC"
RESUME = {
    "name": "Mobile Candidate",
    "email": "mobile@example.com",
    "phone": "+1 555 0100",
    "location": "Remote",
    "profile_summary": "Backend engineer with 3 years of Python and FastAPI experience.",
    "core_skills": ["Python", "FastAPI"],
    "experience": [
        {
            "job_title": "Backend Engineer",
            "company": "Acme",
            "location": "Remote",
            "start_date": "Jan 2023",
            "end_date": "Present",
            "bullets": ["Built REST APIs with Python and FastAPI."],
        }
    ],
    "key_projects": [],
    "education": [],
    "achievements": [],
}
JD_TEXT = (
    "We are hiring a Backend Engineer to build reliable Python and FastAPI APIs. "
    "You will work with product teams and improve API reliability."
)
PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)
RESULT = {
    "match_score": 82,
    "llm_score": 82,
    "real_score": 82,
    "suggestions": [],
    "clarifying_questions": [],
    "evaluation": {
        "llm_score": 82,
        "real_score": 82,
        "original_score": 64,
        "keyword_analysis": {
            "score": 82,
            "fit_level": "Good Match",
            "matched_count": 1,
            "total_count": 1,
            "confidence": "Medium",
            "matched_keywords": [{"keyword": "Python", "type": "exact"}],
            "missing_keywords": [],
            "weak_matches": [],
        },
        "experience_analysis": {"candidate_years": 3.0, "required_years": 2, "yoe_score": 100},
        "hallucination": {
            "hallucination_detected": False,
            "added_skills": [],
            "added_metrics": [],
            "risk_level": "low",
        },
        "recruiter_trust_score": 90,
        "ats_score": 80,
        "interview_risk_score": 25,
        "technical_credibility_score": 85,
        "interview_risk_level": "LOW",
        "verified_skills": ["Python"],
        "unsupported_skills": [],
        "total_experience_months": 36,
        "inferred_title": "Backend Engineer",
    },
    "changes": {},
    "optimized_resume": {**RESUME, "core_skills": ["Python", "FastAPI"]},
    "omitted_skills": [],
    "truthfulness_notes": [],
    "layout_notes": [],
    "pdf_base64": base64.b64encode(PDF_BYTES).decode(),
    "docx_base64": base64.b64encode(b"PK\x03\x04fake docx").decode(),
    "cover_letter": "",
    "cover_letter_pdf_base64": None,
    "ats_preflight": None,
    "usage": {
        "calls": 1,
        "prompt_tokens": 1000,
        "completion_tokens": 300,
        "total_tokens": 1300,
        "estimated_cost_usd": 0.0,
        "providers": {},
    },
}
SSE = (
    'event: status\ndata: {"stage":"optimizing_resume","message":"Tailoring locally...","progress":50}\n\n'
    f'event: result\ndata: {json.dumps(RESULT)}\n\n'
)


def make_catalog(webllm_url):
    return {
        "models": [
            {
                "id": SERVER_ID,
                "provider": "openrouter",
                "provider_label": "OpenRouter",
                "model": "openrouter/free",
                "label": "OpenRouter Free Router",
                "family": "OpenRouter",
                "location": "server",
                "cost": "Free",
                "params_b": None,
                "download_mb": 0,
                "vram_mb": 0,
                "context_window": None,
                "speed": "Fast",
                "quality": "Good",
                "description": "Free tier via OpenRouter.",
                "available": True,
                "status": "ready",
                "status_reason": "",
            },
            {
                "id": BROWSER_QWEN,
                "provider": "browser",
                "provider_label": "On your laptop",
                "model": QWEN_RUNTIME_ID,
                "label": "Qwen2.5 1.5B (local)",
                "family": "Qwen2.5",
                "location": "device",
                "cost": "Free",
                "params_b": 1.5,
                "download_mb": 1200,
                "vram_mb": 1900,
                "context_window": 4096,
                "speed": "Fast",
                "quality": "Basic",
                "description": "Smallest and fastest local open-source model.",
                "available": True,
                "status": "ready",
                "status_reason": "",
            },
            {
                "id": BROWSER_DEEPSEEK,
                "provider": "browser",
                "provider_label": "On your laptop",
                "model": "DeepSeek-R1-Distill-Qwen-7B-q4f32_1-MLC",
                "label": "DeepSeek R1 Distill 7B (local)",
                "family": "DeepSeek",
                "location": "device",
                "cost": "Free",
                "params_b": 7.0,
                "download_mb": 4500,
                "vram_mb": 5900,
                "context_window": 4096,
                "speed": "Slow",
                "quality": "Strong",
                "description": "Largest local option; slower and needs more GPU memory.",
                "available": True,
                "status": "ready",
                "status_reason": "",
            },
        ],
        "default_model_id": SERVER_ID,
        "webllm_url": webllm_url,
        "webllm_requirement": "A WebGPU browser.",
    }


def gpu_init_script(description="AMD Radeon RX 6600", vendor="amd", architecture="rdna-2"):
    info = json.dumps({
        "vendor": vendor,
        "architecture": architecture,
        "device": "",
        "description": description,
    })
    return (
        "Object.defineProperty(navigator, 'gpu', { configurable: true, value: { "
        f"requestAdapter: async () => ({{ info: {info}, requestAdapterInfo: async () => ({info}) }})"
        "} });"
    )


def hardware_init_script(threads, memory_gb, arm_high_entropy=False):
    bits = [
        f"Object.defineProperty(navigator, 'hardwareConcurrency', {{ configurable: true, get: () => {threads} }});",
        f"Object.defineProperty(navigator, 'deviceMemory', {{ configurable: true, get: () => {memory_gb} }});",
    ]
    if arm_high_entropy:
        bits.append(
            "Object.defineProperty(navigator, 'userAgentData', { configurable: true, value: { "
            "mobile: false, "
            "getHighEntropyValues: async () => ({ architecture: 'arm', bitness: '64', platformVersion: '14', model: '' })"
            "} });"
        )
    return "\n".join(bits)


def install_routes(page, base, catalog):
    def handle(route):
        url = route.request.url
        if url.endswith("/api/ai/models"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps(catalog))
        elif url.endswith("/api/ai/prompts"):
            body = route.request.post_data_json or {}
            route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "kind": body.get("kind"),
                "system_prompt": "stub system prompt",
                "user_prompt": "stub user prompt",
                "temperature": 0.1,
                "max_tokens": 900,
                "compact": True,
                "response_format": "json",
            }))
        elif url.endswith("/api/resume/upload"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "resume_data": RESUME,
                "raw_text": "Mobile Candidate\nBackend engineer with Python and FastAPI experience.",
            }))
        elif url.endswith("/api/resume/questions"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "clarifying_questions": [],
                "skill_gaps": [],
            }))
        elif url.endswith("/api/resume/generate/stream"):
            route.fulfill(status=200, content_type="text/event-stream", body=SSE)
        else:
            route.continue_()

    page.route("**/api/**", handle)


def new_tracked_page(browser, context_kwargs, init_scripts):
    context = browser.new_context(**context_kwargs)
    for script in init_scripts:
        context.add_init_script(script)
    page = context.new_page()
    page.set_default_navigation_timeout(90000)
    page.set_default_timeout(45000)
    dialogs = []
    page_errors = []
    console_errors = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    return context, page, dialogs, page_errors, console_errors


def overflow_report(page):
    return page.evaluate(
        """() => {
            const w = window.innerWidth;
            const bad = [];
            for (const el of document.querySelectorAll('body *')) {
                if (el.closest('#sidebar')) continue;
                const s = getComputedStyle(el);
                if (s.display === 'none' || s.visibility === 'hidden' || s.position === 'fixed') continue;
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) continue;
                if (r.right > w + 1 || r.left < -1) {
                    bad.push({ tag: el.tagName, id: el.id, cls: el.className && String(el.className).slice(0, 60),
                               left: Math.round(r.left), right: Math.round(r.right) });
                }
            }
            return { width: w, scrollWidth: document.documentElement.scrollWidth, bad: bad.slice(0, 5) };
        }"""
    )


def assert_clean(overflow, label):
    assert overflow["scrollWidth"] <= overflow["width"] + 1, (label, overflow)
    assert not overflow["bad"], (label, overflow)


def run_mobile_flow(browser, base, catalog):
    context, page, dialogs, page_errors, console_errors = new_tracked_page(
        browser,
        {
            "viewport": {"width": 390, "height": 844},
            "device_scale_factor": 3,
            "is_mobile": True,
            "has_touch": True,
            "user_agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
            ),
        },
        [],
    )
    install_routes(page, base, catalog)
    page.goto(base + "/app", wait_until="networkidle")

    caps = page.evaluate("window.ResumeAILocal.detectDeviceCapabilities()")
    assert caps["mobile"] is True, caps
    assert caps["webgpu"] is False, caps
    assert caps["localModelSupport"]["level"] == "blocked", caps
    assert "Phones and tablets usually have too little GPU memory" in caps["localModelSupport"]["reason"], caps
    assert "browser-local models need a desktop browser" in caps["localModelSupport"]["reason"], caps
    assert caps["summary"].startswith("Phone/tablet"), caps

    note = page.locator("#step-1 .device-capability-note").inner_text()
    assert "Phone/tablet" in note, note
    assert "browser-local models are disabled on phones/tablets" in note, note
    assert page.locator("#model-select").input_value() == SERVER_ID
    browser_option = page.locator(f"#model-select option[value='{BROWSER_QWEN}']")
    assert browser_option.evaluate("el => el.disabled") is True
    option_text = browser_option.inner_text()
    assert "desktop only" in option_text and "not for phones" not in option_text, option_text
    group_label = page.locator("#model-select optgroup").last.get_attribute("label")
    assert "requires a desktop with WebGPU" in group_label, group_label
    assert page.locator("#step-1 .model-status").is_hidden()
    assert_clean(overflow_report(page), "mobile step 1")

    # The mobile drawer button toggles once (a duplicate listener used to cancel it out).
    sidebar = page.locator("#sidebar")
    assert "-translate-x-full" in (sidebar.get_attribute("class") or "")
    page.click("#menu-toggle")
    assert "-translate-x-full" not in (sidebar.get_attribute("class") or "")
    page.wait_for_function("document.getElementById('sidebar').getBoundingClientRect().x >= -1")
    box = sidebar.bounding_box()
    assert box and box["x"] >= -1 and box["width"] <= 390, box
    page.mouse.click(380, 500)
    assert "-translate-x-full" in (sidebar.get_attribute("class") or "")

    # Hosted model pipeline still works on the phone-sized viewport.
    page.click("#tab-paste")
    page.fill("#resume-text-input", "Mobile Candidate\nBackend engineer with Python and FastAPI experience.")
    page.click("#btn-next-1")
    page.wait_for_selector("#step-2:not(.hidden)")
    assert_clean(overflow_report(page), "mobile step 2")
    page.fill("#jd-input", JD_TEXT)
    page.click("#btn-next-2")
    page.wait_for_selector("#step-3:not(.hidden)")
    page.wait_for_function("document.querySelector('#clarifying-questions-step').innerText.includes('No clarification')")
    page.click("#btn-next-3")
    page.wait_for_selector("#step-4:not(.hidden)")
    grid_columns = page.eval_on_selector("#template-grid", "el => getComputedStyle(el).gridTemplateColumns")
    assert len(grid_columns.split()) == 1, grid_columns
    assert_clean(overflow_report(page), "mobile step 4")
    page.click("#btn-next-4")
    page.wait_for_selector("#step-5:not(.hidden)", timeout=15000)
    assert page.locator("#review-score").inner_text() == "82"
    assert_clean(overflow_report(page), "mobile step 5")

    assert not dialogs, dialogs
    assert not page_errors, page_errors
    assert not console_errors, console_errors
    context.close()
    print("PASS mobile phone viewport: local models disabled, hosted flow works, menu/layout clean")


def run_low_power_and_arm_flow(browser, base, catalog):
    context, page, dialogs, page_errors, console_errors = new_tracked_page(
        browser,
        {"viewport": {"width": 1366, "height": 900}},
        [
            hardware_init_script(2, 4, arm_high_entropy=True),
            gpu_init_script("AMD Radeon Graphics", "amd", "rdna-2"),
        ],
    )
    install_routes(page, base, catalog)
    page.goto(base + "/app", wait_until="networkidle")

    caps = page.evaluate("window.ResumeAILocal.detectDeviceCapabilities()")
    assert caps["mobile"] is False, caps
    assert caps["architecture"] == "arm64", caps
    assert caps["cpuThreads"] == 2 and caps["memoryGb"] == 4, caps
    assert caps["lowPower"] is True, caps
    assert caps["localModelSupport"]["level"] == "limited", caps
    assert "2 CPU threads" in caps["localModelSupport"]["reason"], caps
    assert "4 GB RAM" in caps["localModelSupport"]["reason"], caps
    assert "arm64" in caps["summary"], caps

    note = page.locator("#step-1 .device-capability-note").inner_text()
    assert "arm64" in note and "2 CPU threads" in note and "4 GB RAM" in note, note
    assert "Browser-local models can run but will be slow" in note, note
    assert page.locator("#model-select").input_value() == SERVER_ID
    browser_option = page.locator(f"#model-select option[value='{BROWSER_QWEN}']")
    assert browser_option.evaluate("el => el.disabled") is False
    assert "slow on this device" in browser_option.inner_text(), browser_option.inner_text()

    page.select_option("#model-select", BROWSER_QWEN)
    assert page.locator(".model-location-badge").inner_text().strip().lower() == "on your laptop"
    status = page.locator("#step-1 .model-status")
    assert status.is_visible()
    assert "Low-power device detected" in status.inner_text(), status.inner_text()
    assert "Qwen2.5 1.5B" in status.inner_text()
    assert_clean(overflow_report(page), "low-power desktop")

    assert not dialogs and not page_errors and not console_errors, (dialogs, page_errors, console_errors)
    context.close()
    print("PASS low-CPU/low-RAM ARM64 desktop: limited warning, Qwen allowed, hosted fallback")


def run_ready_desktop_and_runtime_flow(browser, base):
    context, page, dialogs, page_errors, console_errors = new_tracked_page(
        browser,
        {"viewport": {"width": 1440, "height": 900}},
        [
            hardware_init_script(8, 8),
            gpu_init_script("AMD Radeon RX 6600", "amd", "rdna-2"),
        ],
    )
    catalog = make_catalog(base + "/fake-webllm.mjs")
    page.route(
        "**/fake-webllm.mjs",
        lambda route: route.fulfill(
            status=200,
            content_type="application/javascript",
            body=(
                "export async function CreateMLCEngine(modelId, config) {\n"
                "  return globalThis.__fakeCreateMLCEngine(modelId, config);\n"
                "}\n"
            ),
        ),
    )
    install_routes(page, base, catalog)

    page.goto(base + "/app", wait_until="networkidle")
    caps = page.evaluate("window.ResumeAILocal.detectDeviceCapabilities()")
    assert caps["webgpu"] is True and caps["localModelSupport"]["level"] == "ready", caps
    assert caps["architecture"] == "x86_64", caps
    note = page.locator("#step-1 .device-capability-note").inner_text()
    assert "Browser-local models can run on this device." in note, note
    assert page.locator(f"#model-select option[value='{BROWSER_QWEN}']").evaluate("el => el.disabled") is False
    assert "slow on this device" not in page.locator("#model-select").inner_text()

    page.select_option("#model-select", BROWSER_QWEN)
    assert page.locator(".model-location-badge").inner_text().strip().lower() == "on your laptop"
    assert page.locator("#step-1 .model-status").is_hidden()
    assert_clean(overflow_report(page), "ready desktop")

    runtime_result = page.evaluate(
        """async () => {
            const fakeUrl = location.origin + '/fake-webllm.mjs';
            let creates = 0;
            let chats = 0;
            function makeEngine(modelId, mode) {
                const engine = {
                    loadedModelIdToPipeline: new Map([[modelId, {}]]),
                    async unload() { engine.loadedModelIdToPipeline.clear(); },
                    async reload(next) {
                        engine.loadedModelIdToPipeline.clear();
                        engine.loadedModelIdToPipeline.set(next, {});
                    },
                    chat: { completions: { async create(request) {
                        chats += 1;
                        if (mode === 'recover-once' && chats === 1) {
                            engine.loadedModelIdToPipeline.clear();
                            throw new Error(
                                'Model not loaded before trying to complete ChatCompletionRequest. '
                                + 'Please ensure you have called MLCEngine.reload(model) to load the model '
                                + 'before initiating APIs, or initialize your engine using CreateMLCEngine() '
                                + 'with a valid model configuration.'
                            );
                        }
                        return (async function* () {
                            for (const piece of ['```json\\n', '{"recovered": true}', '\\n```']) {
                                yield { choices: [{ delta: { content: piece } }] };
                            }
                        })();
                    } } },
                };
                return engine;
            }
            globalThis.__fakeCreateMLCEngine = async (modelId) => {
                creates += 1;
                if (creates === 1) {
                    // WebLLM 0.2.89 can resolve CreateMLCEngine() with an empty
                    // loadedModelIdToPipeline after an aborted reload.
                    const empty = makeEngine(modelId, 'empty');
                    empty.loadedModelIdToPipeline.clear();
                    return empty;
                }
                return makeEngine(modelId, creates === 2 ? 'recover-once' : 'healthy');
            };
            const llm = new window.ResumeAILocal.LocalLLM(fakeUrl);
            const modelId = 'Qwen2.5-1.5B-Instruct-q4f32_1-MLC';
            let firstError = '';
            try {
                await llm.ensureModel(modelId);
            } catch (err) {
                firstError = err.message;
            }
            const loadedAfterEmpty = llm.isLoaded(modelId);
            await llm.ensureModel(modelId);
            const loadedBeforeChat = llm.isLoaded(modelId);
            const data = await llm.chatJson({ modelId, systemPrompt: 's', userPrompt: 'u' });
            return {
                firstError,
                loadedAfterEmpty,
                creates,
                loadedBeforeChat,
                chats,
                data,
                loadedAfterRecovery: llm.isLoaded(modelId),
            };
        }"""
    )
    assert "did not finish loading" in runtime_result["firstError"], runtime_result
    assert runtime_result["loadedAfterEmpty"] is False, runtime_result
    assert runtime_result["loadedBeforeChat"] is True, runtime_result
    assert runtime_result["creates"] == 3, runtime_result
    assert runtime_result["chats"] == 2, runtime_result
    assert runtime_result["data"] == {"recovered": True}, runtime_result
    assert runtime_result["loadedAfterRecovery"] is True, runtime_result

    assert not dialogs and not page_errors and not console_errors, (dialogs, page_errors, console_errors)
    context.close()
    print("PASS ready x86_64 desktop: WebLLM empty-load rejection + Model-not-loaded recovery in Chromium")


def run_software_renderer_flow(browser, base, catalog):
    context, page, dialogs, page_errors, console_errors = new_tracked_page(
        browser,
        {"viewport": {"width": 1366, "height": 900}},
        [
            hardware_init_script(8, 8),
            gpu_init_script("SwiftShader Device (Subzero)", "google", "swiftshader"),
        ],
    )
    install_routes(page, base, catalog)
    page.goto(base + "/app", wait_until="networkidle")
    caps = page.evaluate("window.ResumeAILocal.detectDeviceCapabilities()")
    assert caps["softwareRenderer"] is True, caps
    assert caps["localModelSupport"]["level"] == "blocked", caps
    assert "software rendering" in caps["localModelSupport"]["reason"], caps
    note = page.locator("#step-1 .device-capability-note").inner_text()
    assert "software renderer" in note.lower(), note
    assert page.locator(f"#model-select option[value='{BROWSER_QWEN}']").evaluate("el => el.disabled") is True
    assert "software GPU only" in page.locator(f"#model-select option[value='{BROWSER_QWEN}']").inner_text()
    assert_clean(overflow_report(page), "software-renderer desktop")
    assert not dialogs and not page_errors and not console_errors, (dialogs, page_errors, console_errors)
    context.close()
    print("PASS software renderer (SwiftShader): browser-local models are blocked with explanation")


def run_missing_runtime_ui_flow(browser, base):
    context, page, dialogs, page_errors, console_errors = new_tracked_page(
        browser,
        {"viewport": {"width": 1366, "height": 900}},
        [
            hardware_init_script(8, 8),
            gpu_init_script("AMD Radeon RX 6600", "amd", "rdna-2"),
        ],
    )
    catalog = make_catalog(base + "/missing-webllm.mjs")
    install_routes(page, base, catalog)
    page.goto(base + "/app", wait_until="networkidle")
    page.select_option("#model-select", BROWSER_QWEN)

    page.click("#tab-paste")
    page.fill("#resume-text-input", "Mobile Candidate\nBackend engineer with Python and FastAPI experience.")
    page.click("#btn-next-1")

    toast = page.locator("#app-toast")
    toast.wait_for(state="visible", timeout=15000)
    toast_text = page.locator("#app-toast-text").inner_text()
    assert toast_text.startswith("Could not load the local model runtime or model files"), toast_text
    assert "Could not process" not in toast_text and "Generation failed" not in toast_text, toast_text
    assert page.locator("#step-1").is_visible(), "must stay on step 1 after the failure"
    assert page.locator("#loading-overlay").is_hidden(), "loading overlay must be dismissed"
    assert not dialogs, f"no browser alert/confirm dialogs allowed: {dialogs}"
    assert not page_errors, page_errors
    # The failing module fetch itself logs a browser network error; no app exception should occur.
    assert all("missing-webllm" in msg or "Failed to load resource" in msg or "dynamically imported" in msg
               for msg in console_errors), console_errors
    context.close()
    print("PASS missing WebLLM runtime: friendly inline toast, no alert(), overlay dismissed")


def start_server():
    if BASE_URL:
        return BASE_URL, None, None
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    base = f"http://127.0.0.1:{port}"
    log = tempfile.TemporaryFile()
    env = os.environ.copy()
    env["RATE_LIMIT_PER_MINUTE"] = "10000"
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND),
        stdout=log,
        stderr=subprocess.STDOUT,
        env=env,
    )
    deadline = time.time() + 45
    while time.time() < deadline:
        if proc.poll() is not None:
            log.seek(0)
            raise RuntimeError("Test server exited early:\n" + log.read().decode("utf-8", "replace"))
        try:
            with urllib.request.urlopen(base + "/app", timeout=1) as response:
                if response.status == 200:
                    return base, proc, log
        except Exception:
            time.sleep(0.25)
    proc.terminate()
    log.seek(0)
    raise RuntimeError("Timed out waiting for test server:\n" + log.read().decode("utf-8", "replace"))


def main():
    base, proc, log = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                catalog = make_catalog(base + "/missing-webllm.mjs")
                run_mobile_flow(browser, base, catalog)
                run_low_power_and_arm_flow(browser, base, catalog)
                run_ready_desktop_and_runtime_flow(browser, base)
                run_software_renderer_flow(browser, base, catalog)
                run_missing_runtime_ui_flow(browser, base)
            finally:
                browser.close()
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        if log is not None:
            log.close()
    print("ALL DEVICE / LOCAL-AI PROOF TESTS PASSED")


if __name__ == "__main__":
    main()
