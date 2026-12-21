// Browser-local open-source LLM runtime (WebLLM + WebGPU).
// Models download once into the browser cache and run on the user's laptop.
(function () {
    'use strict';

    const DEFAULT_WEBLLM_URL = 'https://esm.run/@mlc-ai/web-llm@0.2.89';
    const DEFAULT_CONTEXT_WINDOW = 4096;
    const MIN_COMPLETION_TOKENS = 64;

    let webllmModulePromise = null;
    let webllmModuleUrl = '';

    function friendly(message) {
        const err = new Error(message);
        err.isLocalAiFriendly = true;
        return err;
    }

    function loadWebLLM(url) {
        const target = url || DEFAULT_WEBLLM_URL;
        if (!webllmModulePromise || webllmModuleUrl !== target) {
            webllmModuleUrl = target;
            const promise = import(/* webpackIgnore: true */ target).catch((err) => {
                if (webllmModulePromise === promise) {
                    webllmModulePromise = null;
                    webllmModuleUrl = '';
                }
                throw err;
            });
            webllmModulePromise = promise;
        }
        return webllmModulePromise;
    }

    function isMobileUserAgent() {
        if (typeof navigator === 'undefined') return false;
        if (navigator.userAgentData && typeof navigator.userAgentData.mobile === 'boolean') {
            return navigator.userAgentData.mobile;
        }
        const ua = navigator.userAgent || '';
        // iPadOS 13+ can request desktop sites, so treat touch Macs as tablets.
        const touchMac = /Macintosh/i.test(ua) && Number(navigator.maxTouchPoints) > 1;
        return touchMac || /Android|iPhone|iPad|iPod|Mobile|Windows Phone|Opera Mini|IEMobile|Silk|Kindle/i.test(ua);
    }

    function guessArchitecture(highEntropy) {
        const arch = String((highEntropy && highEntropy.architecture) || '').toLowerCase();
        const bitness = String((highEntropy && highEntropy.bitness) || '');
        if (arch === 'arm') return bitness === '64' || bitness === '32' ? `arm${bitness}` : 'arm';
        if (arch === 'x86') return bitness === '64' ? 'x86_64' : bitness === '32' ? 'x86' : 'x86';
        if (arch) return arch;
        const ua = (typeof navigator !== 'undefined' && navigator.userAgent) || '';
        const platform = (typeof navigator !== 'undefined' && navigator.platform) || '';
        if (/arm64|aarch64|armv8/i.test(ua) || /arm/i.test(platform)) return 'arm64';
        if (/WOW64|Win64|x64|x86_64|AMD64/i.test(`${ua} ${platform}`)) return 'x86_64';
        if (/i686|i386|x86/i.test(platform)) return 'x86';
        return 'unknown';
    }

    async function inspectWebGPU() {
        if (typeof navigator === 'undefined' || !navigator.gpu || typeof navigator.gpu.requestAdapter !== 'function') {
            return {
                supported: false,
                reason: 'navigator.gpu is not available',
                adapterInfo: null,
            };
        }
        try {
            const adapter = await navigator.gpu.requestAdapter();
            if (!adapter) {
                return {
                    supported: false,
                    reason: 'no suitable GPU adapter was returned',
                    adapterInfo: null,
                };
            }
            let adapterInfo = null;
            try {
                if (adapter.info) {
                    adapterInfo = {
                        vendor: adapter.info.vendor || '',
                        architecture: adapter.info.architecture || '',
                        device: adapter.info.device || '',
                        description: adapter.info.description || '',
                    };
                } else if (typeof adapter.requestAdapterInfo === 'function') {
                    const info = await adapter.requestAdapterInfo();
                    adapterInfo = {
                        vendor: (info && info.vendor) || '',
                        architecture: (info && info.architecture) || '',
                        device: (info && info.device) || '',
                        description: (info && info.description) || '',
                    };
                }
            } catch {
                adapterInfo = null;
            }
            return { supported: true, reason: '', adapterInfo };
        } catch (err) {
            return {
                supported: false,
                reason: String((err && err.message) || err || 'GPU adapter request failed'),
                adapterInfo: null,
            };
        }
    }

    async function checkWebGPUSupport() {
        return (await inspectWebGPU()).supported;
    }

    function adapterLabel(info) {
        if (!info) return '';
        const text = [info.description, info.device, info.vendor].filter(Boolean).join(' ').trim();
        if (text) return text.slice(0, 80);
        return [info.vendor, info.architecture].filter(Boolean).join(' ').trim().slice(0, 80);
    }

    function isSoftwareAdapter(info) {
        if (!info) return false;
        const text = [info.description, info.device, info.vendor, info.architecture].filter(Boolean).join(' ').toLowerCase();
        return /swiftshader|llvmpipe|softpipe|software|basic render|microsoft basic/.test(text);
    }

    async function detectDeviceCapabilities() {
        const mobile = isMobileUserAgent();
        let highEntropy = null;
        try {
            if (typeof navigator !== 'undefined'
                && navigator.userAgentData
                && typeof navigator.userAgentData.getHighEntropyValues === 'function') {
                highEntropy = await navigator.userAgentData.getHighEntropyValues(['architecture', 'bitness', 'platformVersion', 'model']);
            }
        } catch {
            highEntropy = null;
        }
        const gpu = await inspectWebGPU();
        const cpuThreads = Number((typeof navigator !== 'undefined' && navigator.hardwareConcurrency) || 0);
        const memoryGb = Number((typeof navigator !== 'undefined' && navigator.deviceMemory) || 0);
        const architecture = guessArchitecture(highEntropy);
        const gpuName = adapterLabel(gpu.adapterInfo);
        const software = Boolean(gpu.supported && isSoftwareAdapter(gpu.adapterInfo));
        const lowPower = Boolean((cpuThreads > 0 && cpuThreads <= 2) || (memoryGb > 0 && memoryGb <= 4));

        let localModelSupport;
        if (mobile) {
            localModelSupport = {
                level: 'blocked',
                allowed: false,
                limited: false,
                reason: 'Phones and tablets usually have too little GPU memory and mobile browsers often lack stable WebGPU. Hosted models work normally on this device — browser-local models need a desktop browser.',
            };
        } else if (!gpu.supported) {
            localModelSupport = {
                level: 'blocked',
                allowed: false,
                limited: false,
                reason: 'WebGPU is not available in this browser. Use a recent desktop Chrome, Edge, or Safari 18+ with hardware acceleration enabled, or choose a server model.',
            };
        } else if (software) {
            localModelSupport = {
                level: 'blocked',
                allowed: false,
                limited: false,
                reason: 'This browser is using software rendering instead of a real GPU, so local models would be unusably slow or fail. Choose a hosted model, or enable hardware acceleration / a GPU driver.',
            };
        } else if (lowPower) {
            const bits = [];
            if (cpuThreads) bits.push(`${cpuThreads} CPU thread${cpuThreads === 1 ? '' : 's'}`);
            if (memoryGb) bits.push(`${memoryGb} GB RAM`);
            localModelSupport = {
                level: 'limited',
                allowed: true,
                limited: true,
                reason: `Low-power device detected (${bits.join(', ')}). Local models will be slow and may run out of memory: use Qwen2.5 1.5B (smallest) or a hosted model.`,
            };
        } else {
            localModelSupport = {
                level: 'ready',
                allowed: true,
                limited: false,
                reason: '',
            };
        }

        const summaryBits = [];
        summaryBits.push(mobile ? 'Phone/tablet' : 'Computer');
        if (architecture && architecture !== 'unknown') summaryBits.push(architecture);
        if (cpuThreads) summaryBits.push(`${cpuThreads} CPU threads`);
        if (memoryGb) summaryBits.push(`${memoryGb} GB RAM`);
        if (gpu.supported) {
            summaryBits.push(gpuName ? `WebGPU (${gpuName})` : 'WebGPU available');
            if (software) summaryBits.push('software renderer');
        } else {
            summaryBits.push('WebGPU unavailable');
        }

        return {
            mobile,
            webgpu: gpu.supported,
            webgpuReason: gpu.reason,
            gpuName,
            softwareRenderer: software,
            architecture,
            cpuThreads,
            memoryGb,
            lowPower,
            localModelSupport,
            summary: summaryBits.join(' · '),
        };
    }

    function stripThinking(text) {
        let out = String(text || '');
        // DeepSeek-R1 style reasoning blocks.
        out = out.replace(/<think(?:ing)?>[\s\S]*?<\/think(?:ing)?>/gi, '');
        // If the model never closed its reasoning block, drop the partial block.
        const openIdx = out.search(/<think/i);
        if (openIdx !== -1) out = out.slice(0, openIdx);
        return out.trim();
    }

    function parseJsonLoose(text) {
        let clean = stripThinking(text);
        if (clean.startsWith('```')) {
            const lines = clean.split(/\r?\n/);
            if (lines.length && lines[0].trim().startsWith('```')) lines.shift();
            if (lines.length && lines[lines.length - 1].trim().startsWith('```')) lines.pop();
            clean = lines.join('\n').trim();
        }
        try {
            return JSON.parse(clean);
        } catch (firstError) {
            const start = clean.indexOf('{');
            const end = clean.lastIndexOf('}');
            if (start !== -1 && end > start) {
                return JSON.parse(clean.slice(start, end + 1));
            }
            throw firstError;
        }
    }

    function isModelNotLoadedError(errOrMessage) {
        const msg = typeof errOrMessage === 'string'
            ? errOrMessage
            : String((errOrMessage && errOrMessage.message) || errOrMessage || '');
        const lower = msg.toLowerCase();
        return /model not loaded|not loaded before trying|not loaded with a model|call(?:ed)?\s+`?mlcengine\.reload|call(?:ed)?\s+`?engine\.reload|createMLCEngine\(\) with a valid model/i.test(lower);
    }

    function toFriendlyError(err) {
        if (err && err.isLocalAiFriendly) return err;
        const msg = String((err && err.message) || err || '');
        const lower = msg.toLowerCase();
        if (isModelNotLoadedError(msg)) {
            return friendly('The local model stopped unexpectedly (often because the GPU ran out of memory or the tab went to sleep). Reload the page or try again; if it keeps happening, pick Qwen2.5 1.5B or a hosted model.');
        }
        if (/abort|the model did not finish loading/.test(lower)) {
            return friendly('The local model did not finish loading. The GPU device may have been lost or run out of memory. Close other GPU-heavy tabs, pick Qwen2.5 1.5B (smallest), or choose a hosted model.');
        }
        if (/software rendering|swiftshader|llvmpipe/.test(lower)) {
            return friendly('This browser is using software rendering instead of a real GPU. Choose a hosted model, or enable hardware acceleration and a GPU driver.');
        }
        if (/webgpu|gpu adapter|navigator\.gpu|requestadapter|gpu device|webgpu.*not.*available/.test(lower)) {
            return friendly('WebGPU is not available in this browser. Use a recent desktop Chrome, Edge, or Safari 18+ with hardware acceleration enabled, or choose a server model.');
        }
        if (/shader-f16|feature.*not supported|required feature/.test(lower)) {
            return friendly('This GPU does not support a feature the local model needs. Pick Qwen2.5 1.5B or a hosted model.');
        }
        if (/out of memory|oom|device (?:is )?lost|lost device|vram|buffer size|allocation failed/.test(lower)) {
            return friendly('The local GPU device was lost (often because it ran out of memory, the driver reset, or the tab went to sleep). Close other GPU-heavy tabs, pick Qwen2.5 1.5B, or choose a hosted model.');
        }
        if (/context|prompt length|exceed.*token|max.*token|too long|context window/.test(lower)) {
            return friendly('The prompt is too long for this local model (4,096-token context). Shorten the resume or job description, pick a larger-context server model, or try again.');
        }
        if (/failed to fetch|networkerror|import|module script|dynamically imported|load the local model runtime|modelnotfound|404/.test(lower)) {
            return friendly('Could not load the local model runtime or model files from the internet. Check your connection, then try again or choose a hosted model.');
        }
        return err instanceof Error ? err : new Error(msg || 'The local model failed.');
    }

    function isRecoverableModelError(errOrMessage) {
        if (isModelNotLoadedError(errOrMessage)) return true;
        const msg = typeof errOrMessage === 'string'
            ? errOrMessage
            : String((errOrMessage && errOrMessage.message) || errOrMessage || '');
        return /device (?:is )?lost|lost device/i.test(msg);
    }

    function engineHasModel(engine, modelId) {
        if (!engine || !modelId) return false;
        const map = engine.loadedModelIdToPipeline;
        if (map && typeof map.has === 'function') return map.has(modelId);
        if (typeof engine.modelId === 'string') return engine.modelId === modelId;
        return false;
    }

    function engineHasAnyModel(engine) {
        if (!engine) return false;
        const map = engine.loadedModelIdToPipeline;
        if (map && typeof map.size === 'number') return map.size > 0;
        return typeof engine.modelId === 'string' && engine.modelId.length > 0;
    }

    function estimatePromptTokens(systemPrompt, userPrompt) {
        // Deliberately conservative (about 3 characters per token) so we never
        // ask the 4,096-token local models for more output than fits.
        const chars = String(systemPrompt || '').length + String(userPrompt || '').length;
        return Math.ceil(chars / 3) + 40;
    }

    class LocalLLM {
        constructor(webllmUrl) {
            this.webllmUrl = webllmUrl;
            this.engine = null;
            this.loadedModelId = '';
            this.loadingModelId = '';
            this.lastError = null;
            this._loadChain = Promise.resolve();
        }

        get ready() {
            return Boolean(this.loadedModelId) && this.isLoaded(this.loadedModelId);
        }

        isLoaded(modelId) {
            return Boolean(this.engine && this.loadedModelId && this.loadedModelId === modelId && engineHasModel(this.engine, modelId));
        }

        async _disposeEngine() {
            const engine = this.engine;
            this.engine = null;
            this.loadedModelId = '';
            if (!engine) return;
            try {
                if (typeof engine.unload === 'function') await engine.unload();
            } catch {
                // The device may already be gone; nothing else to clean up.
            }
        }

        ensureModel(modelId, onProgress) {
            if (!modelId) return Promise.reject(new Error('No local model selected.'));
            if (this.isLoaded(modelId)) return Promise.resolve();

            const run = async () => {
                if (this.isLoaded(modelId)) return;
                await this._loadModel(modelId, onProgress);
            };
            // Serialize loads so two overlapping requests can never abort each
            // other's reload (WebLLM's reload() aborts and silently resolves).
            const task = this._loadChain.then(run, run);
            this._loadChain = task.then(() => undefined, () => undefined);
            return task.catch((err) => {
                const friendlyErr = toFriendlyError(err);
                this.lastError = friendlyErr;
                throw friendlyErr;
            });
        }

        async _loadModel(modelId, onProgress) {
            this.loadingModelId = modelId;
            this.loadedModelId = '';
            this.lastError = null;
            try {
                let webllm;
                try {
                    webllm = await loadWebLLM(this.webllmUrl);
                } catch (err) {
                    throw toFriendlyError(err);
                }

                const initProgressCallback = (info) => {
                    if (typeof onProgress !== 'function') return;
                    try {
                        onProgress({
                            progress: typeof info?.progress === 'number' ? info.progress : 0,
                            text: info?.text || '',
                        });
                    } catch {
                        // UI progress callbacks must never break model loading.
                    }
                };

                // Reuse the existing engine when switching from one loaded model
                // to another. If it is empty or the reload fails, create a fresh
                // engine below (a lost GPU device cannot be trusted).
                if (this.engine && engineHasAnyModel(this.engine) && typeof this.engine.reload === 'function') {
                    try {
                        if (typeof this.engine.setInitProgressCallback === 'function') {
                            this.engine.setInitProgressCallback(initProgressCallback);
                        }
                        await this.engine.reload(modelId);
                        if (engineHasModel(this.engine, modelId)) {
                            this.loadedModelId = modelId;
                            return;
                        }
                    } catch {
                        // Fall through to a fresh engine.
                    }
                    await this._disposeEngine();
                } else if (this.engine) {
                    await this._disposeEngine();
                }

                let engine;
                try {
                    engine = await webllm.CreateMLCEngine(modelId, { initProgressCallback });
                } catch (err) {
                    throw toFriendlyError(err);
                }

                // WebLLM 0.2.89 can resolve CreateMLCEngine() even when its
                // internal reload was aborted by a GPU device loss, leaving an
                // engine with zero models. Never mark the model ready unless the
                // pipeline is actually present, otherwise the next chat request
                // fails with "Model not loaded before ChatCompletionRequest".
                if (!engineHasModel(engine, modelId)) {
                    try {
                        if (engine && typeof engine.unload === 'function') await engine.unload();
                    } catch {
                        // ignore cleanup errors
                    }
                    throw friendly('The local model did not finish loading. The GPU device may have been lost or run out of memory. Close other GPU-heavy tabs, pick Qwen2.5 1.5B (smallest), or choose a hosted model.');
                }

                this.engine = engine;
                this.loadedModelId = modelId;
            } catch (err) {
                this.loadedModelId = '';
                throw toFriendlyError(err);
            } finally {
                if (this.loadingModelId === modelId) this.loadingModelId = '';
            }
        }

        async _complete(options, streamCallback, attempt = 1) {
            const wantedModelId = options.modelId || this.loadedModelId || '';
            if (!this.engine || !wantedModelId || !engineHasModel(this.engine, wantedModelId)) {
                this.loadedModelId = '';
                if (!wantedModelId) {
                    throw friendly('The local model is not loaded yet. Wait a moment and try again, or pick a hosted model.');
                }
                // First use (or a model switch) is not a failure: load the
                // requested model without consuming the one recovery retry.
                await this.ensureModel(wantedModelId, options.onModelProgress);
                if (!this.engine || !engineHasModel(this.engine, wantedModelId)) {
                    throw friendly('The local model is not loaded yet. Wait a moment and try again, or pick a hosted model.');
                }
            }
            const engine = this.engine;
            const contextWindow = Math.max(1024, Number(options.contextWindow) || DEFAULT_CONTEXT_WINDOW);
            const promptTokens = estimatePromptTokens(options.systemPrompt, options.userPrompt);
            const room = contextWindow - promptTokens;
            if (room < MIN_COMPLETION_TOKENS) {
                throw friendly('The prompt is too long for this local model (4,096-token context). Shorten the resume or job description, or choose a hosted model with a larger context.');
            }
            const requestedMax = Number(options.maxTokens) || 1500;
            const maxTokens = Math.max(MIN_COMPLETION_TOKENS, Math.min(requestedMax, room - 16));

            const baseRequest = {
                model: wantedModelId,
                messages: [
                    { role: 'system', content: options.systemPrompt },
                    { role: 'user', content: options.userPrompt },
                ],
                temperature: typeof options.temperature === 'number' ? options.temperature : 0.1,
                max_tokens: maxTokens,
                stream: true,
            };
            if (options.json !== false) {
                baseRequest.response_format = { type: 'json_object' };
            }

            const run = async (request) => {
                let content = '';
                let chunks = 0;
                const stream = await engine.chat.completions.create(request);
                for await (const chunk of stream) {
                    const delta = chunk?.choices?.[0]?.delta || {};
                    const piece = delta.content;
                    if (typeof piece === 'string' && piece) {
                        content += piece;
                        chunks += 1;
                        if (typeof streamCallback === 'function') streamCallback(content, chunks);
                    }
                }
                return content;
            };

            try {
                return await run(baseRequest);
            } catch (err) {
                const msg = String((err && err.message) || err || '');
                const lower = msg.toLowerCase();
                if (attempt <= 1 && isRecoverableModelError(err)) {
                    // Recover once from a lazy device loss / unload.
                    this.loadedModelId = '';
                    await this.ensureModel(wantedModelId, options.onModelProgress);
                    return this._complete(options, streamCallback, attempt + 1);
                }
                // Some model templates reject response_format; retry without it.
                if (baseRequest.response_format && /response_format|structured|json_object|schema/.test(lower)) {
                    delete baseRequest.response_format;
                    return await run(baseRequest);
                }
                throw toFriendlyError(err);
            }
        }

        async chatJson(options) {
            const streamCallback = typeof options.onToken === 'function' ? options.onToken : null;
            let raw = await this._complete({ ...options, json: true }, streamCallback);
            try {
                return parseJsonLoose(raw);
            } catch (firstError) {
                // One cheap retry with a stricter instruction, mirroring the server.
                const retryOptions = {
                    ...options,
                    temperature: 0,
                    json: true,
                    systemPrompt:
                        (options.systemPrompt || '') +
                        '\n\nCRITICAL: Your previous response was not valid JSON. Return ONLY one complete JSON object with no markdown fences, no thinking text, and no commentary.',
                };
                raw = await this._complete(retryOptions, streamCallback);
                try {
                    return parseJsonLoose(raw);
                } catch (secondError) {
                    throw friendly('The local model did not return valid JSON. Try again, or choose a hosted model.');
                }
            }
        }
    }

    window.ResumeAILocal = {
        LocalLLM,
        checkWebGPUSupport,
        inspectWebGPU,
        detectDeviceCapabilities,
        isMobileUserAgent,
        loadWebLLM,
        stripThinking,
        parseJsonLoose,
        engineHasModel,
        isModelNotLoadedError,
        isRecoverableModelError,
        DEFAULT_WEBLLM_URL,
    };
})();
