# Browser-local AI: device compatibility, behavior, and proof

This document explains what actually happens when ResumeAI is opened on a
phone, on a low-CPU/low-RAM laptop, on an x86_64 or ARM64 machine, and on a
machine without WebGPU. It also records what is **proven by automated tests**
and what still requires testing on a physical device.

## Short version

| Device / browser | Browser-local models (WebLLM) | Hosted models (OpenRouter, Mistral, Azure, self-hosted server) | What the UI shows |
| --- | --- | --- | --- |
| Phone or tablet (iPhone, Android, touch iPad) | Blocked and disabled | Work normally and are the default | Device note starts `This device: Phone/tablet ...`; local options say `desktop only` in the disabled group `Browser-local — requires a desktop with WebGPU` |
| Desktop without WebGPU (`navigator.gpu` missing, or `requestAdapter()` returns no adapter) | Blocked and disabled | Work normally and are the default | Device note says `WebGPU unavailable`; local options say `WebGPU required` |
| Desktop using software rendering (SwiftShader, llvmpipe, etc.) | Blocked and disabled | Work normally and are the default | Device note says `software renderer`; local options say `software GPU only` |
| Low-power desktop with WebGPU (2 or fewer logical CPU threads, or 4 GB or less reported RAM) | Allowed with a warning; Qwen2.5 1.5B recommended | Work normally and are the default | Amber warning: `Low-power device detected ...`; local options say `slow on this device` |
| Desktop with WebGPU and normal CPU/RAM | Allowed | Work normally | Device note says `Browser-local models can run on this device.` |
| Any device, no WebGPU, but a backend can run Ollama/LM Studio/vLLM | Not applicable (runs on the server, not in the browser) | A `Local server (Ollama)` model appears when `LOCAL_LLM_ENDPOINT`/`OLLAMA_ENDPOINT` is configured | Select it like any hosted model; even a low-end phone browser can use it |

An error in the browser UI is now shown as a dismissible inline toast. Raw
`alert()` dialogs were removed from the app.

## What was wrong with `Model not loaded before trying to complete ChatCompletionRequest`

The error in the screenshot happened when WebLLM 0.2.89 reported a model as
loaded when no model pipeline was actually present. In that version,
`MLCEngine.reload()` can silently resolve after an `AbortError`, leaving
`engine.loadedModelIdToPipeline` empty; a GPU device loss or tab suspension can
also unload the model. The previous code:

* marked a local model loaded as soon as the engine object existed,
* sent chat options as a second argument to `engine.reload(...)`,
* did not check whether the model pipeline was really loaded,
* allowed overlapping load requests, and
* did not recover when a chat request hit `Model not loaded`.

`backend/static/local_ai.js` now does all of the following:

1. Loads are serialized so two requests cannot abort each other's reload.
2. Model switches call `engine.setInitProgressCallback(...)` and then
   `engine.reload(modelId)` with only the model id.
3. After `CreateMLCEngine` or `reload`, it checks
   `engine.loadedModelIdToPipeline.has(modelId)`. If the engine is empty, it is
   unloaded and a fresh engine is created; if that still has no model, the load
   is rejected with a friendly message. The UI never marks the model ready.
4. A `Model not loaded` or `Device is lost` error during chat triggers one
   automatic reload/retry. If it repeats, the user gets a friendly message
   instead of an infinite loop.
5. Context is capped at the 4,096-token local window. Prompts that are too long
   are rejected before calling the model, and completion tokens are reduced to
   fit.
6. DeepSeek thinking blocks are stripped; JSON in markdown fences is parsed.
7. Raw WebLLM/WebGPU/network errors are translated into readable messages
   (GPU out of memory, WebGPU unavailable, runtime download failed, prompt too
   long, etc.).

The frontend also verifies `local.isLoaded(model.model)` after loading and
blocks local execution when the device capability check says local models are
not supported.

## Mobile behavior in detail

When the page opens on a phone or tablet:

1. `detectDeviceCapabilities()` marks the device as mobile using
   `navigator.userAgentData.mobile` when available, otherwise a user-agent
   check that also treats touch-enabled Macs (iPadOS desktop-mode) as tablets.
2. `localModelSupport.level` becomes `blocked` before any model files are
   fetched or WebLLM is imported.
3. The model selector keeps a hosted model selected (the server default or
   first available hosted model). Browser-local options are rendered with the
   `disabled` attribute and labelled `desktop only`.
4. A small device note explains the machine and why local models are off, for
   example: `This device: Phone/tablet · arm64 · 12 CPU threads · 8 GB RAM ·
   WebGPU unavailable. Hosted models work normally here; browser-local models
   are disabled on phones/tablets.`
5. If someone calls `selectModelById('browser:...')` directly (or had an old
   browser-local selection saved), the selection is rejected and a friendly
   warning toast is shown; `runLocalPrompt()` checks the same capability gate
   before calling `/api/ai/prompts` or WebLLM.
6. The rest of the app remains usable on a phone: the layout is a single
   column, the sidebar becomes a drawer, and the full hosted-model wizard
   (upload → job details → questions → template → review) is unchanged.

## Low-CPU / low-RAM behavior in detail

* `navigator.hardwareConcurrency <= 2` or `navigator.deviceMemory <= 4`
   marks the device as low power (`localModelSupport.level = 'limited'`).
   It does **not** hard-block WebLLM if WebGPU is present, because the actual
   model runs on the GPU. Instead the UI warns that it will be slow and may run
   out of memory, recommends `Qwen2.5 1.5B`, and keeps hosted models available.
* `navigator.hardwareConcurrency` is logical threads (SMT/hyper-threading
   included) and can be reduced by browser privacy settings.
  `navigator.deviceMemory` is a coarse Chromium-only hint (for example rounded
   to 0.5/1/2/4/8 GB, capped at 8) and is `undefined` in Firefox and Safari.
  When it is unavailable, the RAM part of the check is simply skipped.
* A real 2-core / 4 GB laptop can still fail to load a model because the GPU
  shares system RAM or the browser runs out of memory. That failure is caught
  and shown as `The local GPU device was lost ...` or `The local model did not
  finish loading ...`, suggesting Qwen2.5 1.5B or a hosted model. It does not
  crash the page or leave the loading overlay stuck.
* Browser-local inference never runs on the CPU in this app. There is no
  CPU-only WebLLM fallback in the browser; a machine without usable WebGPU
  should use hosted APIs or a server-local Ollama endpoint.

## x86, x86_64, ARM, and ARM64 explained

* `x86` / `x86_64` (also written AMD64 or x64) is the Intel/AMD CPU family;
  `x86_64` is the 64-bit version.
* `ARM` / `arm64` (AArch64) is the CPU family used by Apple Silicon, many
  Windows-on-ARM laptops, Snapdragon devices, and Raspberry Pi.
* **CPU architecture does not decide whether browser-local AI works.** WebLLM
  runs model math as WebGPU shaders on the GPU. The same quantized MLC model
  files and the same website work on x86_64 desktops and on arm64 desktops
  (for example an Apple Silicon Mac) as long as the browser supports WebGPU and
  the GPU has enough memory. The app does not gate on x86 vs ARM.
* What actually gates browser-local models is: mobile device, `navigator.gpu`
  and a hardware adapter, not a software renderer, and enough GPU memory for
  the chosen model.
* The architecture label in the device note is best-effort diagnostics:
  Chromium exposes `architecture` and `bitness` through
  `navigator.userAgentData.getHighEntropyValues(...)` (`x86` + `64` shows as
  `x86_64`, `arm` + `64` shows as `arm64`). Firefox and Safari do not expose
  that API, so the fallback user-agent/platform check may show `unknown`.
  The label is informational only and never blocks a desktop model.

## GPU memory requirements (estimates)

| Model | One-time download | Estimated GPU memory |
| --- | --- | --- |
| Qwen2.5 1.5B | ~1.2 GB | ~1.9 GB |
| Llama 3.2 3B | ~2.0 GB | ~2.9 GB |
| Phi 3.5 Mini | ~2.3 GB | ~5.5 GB |
| DeepSeek R1 Distill 7B | ~4.5 GB | ~5.9 GB |

These are catalog estimates, not measured peaks. Integrated GPUs share system
RAM, browsers add their own overhead, and the 4,096-token context limits very
long resumes or job descriptions. Software adapters such as SwiftShader or
llvmpipe are explicitly blocked because they are far too slow and often lack
required GPU features.

## No-WebGPU / CPU-only fallback

If the backend machine can run Ollama, LM Studio, or vLLM, set:

```env
LOCAL_LLM_ENDPOINT=http://localhost:11434/v1/chat/completions
LOCAL_LLM_MODEL=qwen2.5:3b
# or use OLLAMA_ENDPOINT instead of LOCAL_LLM_ENDPOINT
```

It appears in the model selector as `Local server (Ollama) - Free`. Inference
happens on the backend machine (CPU or GPU), so a phone or a machine without
WebGPU can use it. It is server-local, not browser-local: it is not private to
the visitor's laptop unless the whole app is running on their own machine.

## Automated proof in this repository

Two runnable test suites live in `tests/`:

```powershell
# From the repository root, with Node.js and the project virtualenv available:
node tests\test_local_ai_runtime.mjs
.venv\Scripts\python.exe tests\proof_ui_devices.py
```

`tests/test_local_ai_runtime.mjs` imports the real `backend/static/local_ai.js`
in Node and injects a fake WebLLM module (`tests/fake_webllm_fixture.mjs`). It
proves 13 cases, including:

* an engine that resolves with an empty `loadedModelIdToPipeline` is rejected
  and unloaded, and `isLoaded()` stays false;
* loading, progress callbacks, streaming tokens, thinking-block stripping, and
  fenced JSON parsing work;
* prompts that do not fit the 4,096-token window are rejected before calling
  the model, and `max_tokens` is capped to the remaining room;
* a model template that rejects `response_format` is retried once without it;
* two overlapping load calls are serialized and create the engine only once;
* switching models calls `reload(modelId)` with one argument and the new
  progress callback;
* a `reload()` that resolves with no model, or throws, falls back to a fresh
  engine;
* the exact WebLLM error `Model not loaded before trying to complete
  ChatCompletionRequest ...` recovers once with a fresh engine, and stops after
  one retry if it repeats;
* a `Device is lost` error during chat recovers once;
* a chat request for a different model reloads that model.

`tests/proof_ui_devices.py` starts the real FastAPI app and drives real
headless Chromium through Playwright. It proves 5 UI scenarios:

1. **Phone-sized viewport** (390x844, iPhone user agent, touch): capability
   check reports mobile + blocked, browser-local options are disabled and
   labelled `desktop only`, hosted model is selected, the drawer opens/closes,
   the full hosted wizard reaches step 5 and renders the score, no element
   overflows horizontally, no JavaScript errors and no `alert()` dialogs.
2. **Low-power ARM64 desktop emulation** (`hardwareConcurrency=2`,
   `deviceMemory=4`, high-entropy architecture `arm`/`64`, fake
   `navigator.gpu` adapter): reported as `arm64`, `lowPower=true`, level
   `limited`; Qwen2.5 1.5B stays selectable with `slow on this device`; the
   amber low-power warning appears; layout has no overflow.
3. **Ready x86_64 desktop emulation** (8 threads, 8 GB, fake WebGPU adapter):
   reported as `x86_64` and `ready`. Inside that real page, the real
   `LocalLLM` runs against a fake WebLLM module: an empty first engine is
   rejected, the second engine triggers the real `Model not loaded ...` error
   once, and the third request recovers and returns parsed JSON.
4. **Software renderer** (SwiftShader adapter description): reported as
   `softwareRenderer=true`, blocked; options disabled with `software GPU only`
   and the device note explains why.
5. **Missing WebLLM runtime**: selecting a local model and continuing shows a
   friendly inline toast (`Could not load the local model runtime or model
   files from the internet...`), stays on step 1, hides the loading overlay,
   and produces no browser dialog.

### Results observed on the development machine (2026-12-21)

Environment: Windows 11, AMD Ryzen 5 7530U (6 cores / 12 threads, x86_64),
16 GB RAM, Node v22.16.0. Headless Chromium itself reported
`navigator.gpu=false`, `deviceMemory=None`, `hardwareConcurrency=12`; all
device signals in the UI tests were supplied as controlled emulation.

```text
$ node tests/test_local_ai_runtime.mjs
All 13 local runtime tests passed

$ .venv\Scripts\python.exe tests\proof_ui_devices.py
PASS mobile phone viewport: local models disabled, hosted flow works, menu/layout clean
PASS low-CPU/low-RAM ARM64 desktop: limited warning, Qwen allowed, hosted fallback
PASS ready x86_64 desktop: WebLLM empty-load rejection + Model-not-loaded recovery in Chromium
PASS software renderer (SwiftShader): browser-local models are blocked with explanation
PASS missing WebLLM runtime: friendly inline toast, no alert(), overlay dismissed
ALL DEVICE / LOCAL-AI PROOF TESTS PASSED
```

Existing backend regression checks (browser-local precomputed pipeline, skill
truthfulness guard, one-page fitter, all templates one page, 429 handling, BYOK
credential handling) were also run successfully on this machine during the
same validation session.

## What is proven and what is not

**Proven by the tests in this repository:**

* The shipped JavaScript correctly detects the tested capability combinations
  and blocks, warns, or allows browser-local models as described above.
* The real `LocalLLM` wrapper rejects empty engines, serializes loads, recovers
  once from the exact WebLLM `Model not loaded` error and from a device-loss
  error, and stops after one recovery attempt.
* In real Chromium, mobile/low-power/software-renderer layouts are responsive,
  show the device note and warnings, disable local options where required, and
  keep the hosted wizard usable end to end (with API responses stubbed for
  speed).
* Missing runtime/model files produce a friendly inline toast instead of
  `alert()` and leave the page in a usable state.

**Not proven here and requiring physical-device validation:**

* Actual WebLLM inference speed, memory use, and thermal behavior on a real
  phone or a real 2-core/4 GB laptop. The UI tests use emulated device signals,
  and the runtime tests use a fake WebLLM module; no real WebGPU model weights
  were downloaded or executed in headless Chromium on this machine.
* Actual downloads/caching from `https://esm.run/@mlc-ai/web-llm@0.2.89` and
  Hugging Face on a specific network.
* Real mobile Safari/iOS WebGPU behavior (the app intentionally disables
  browser-local models on phones/tablets regardless).
* Every GPU/driver combination. WebGPU feature support (for example
  `shader-f16`) and real available VRAM vary by GPU and driver.

## How to verify on a real device

1. Open `http://<your-server>:8000/app` on a phone or tablet. Expected:
   a hosted model is selected, browser-local options are greyed out with
   `desktop only`, the device note starts `This device: Phone/tablet ...`, and
   generating a resume with the hosted model works. No browser alert appears.
2. On a desktop browser, open DevTools console and run:
   ```js
   await ResumeAILocal.detectDeviceCapabilities()
   ```
   Expected fields: `mobile`, `webgpu`, `webgpuReason`, `gpuName`,
   `softwareRenderer`, `architecture`, `cpuThreads`, `memoryGb`, `lowPower`,
   and `localModelSupport` (`blocked`, `limited`, or `ready`).
3. On a desktop with WebGPU, select `Qwen2.5 1.5B (local)`. Expected: the first
   run downloads the runtime and model once with progress shown; later runs use
   the browser cache. If the GPU runs out of memory or the device is lost, a
   readable error toast appears instead of a raw WebLLM error, and the next
   attempt is cleaned up.
4. On a machine without WebGPU, confirm the local options are disabled and use
   a hosted model or configure `LOCAL_LLM_ENDPOINT` on the backend.
