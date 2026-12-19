// Browser-local open-source LLM runtime (WebLLM + WebGPU).
// Models download once into the browser cache and run on the user's laptop.
(function () {
    'use strict';

    let webllmModulePromise = null;
    let webllmModuleUrl = '';

    function loadWebLLM(url) {
        const target = url || 'https://esm.run/@mlc-ai/web-llm@0.2.89';
        if (!webllmModulePromise || webllmModuleUrl !== target) {
            webllmModuleUrl = target;
            webllmModulePromise = import(/* webpackIgnore: true */ target);
        }
        return webllmModulePromise;
    }

    async function checkWebGPUSupport() {
        if (typeof navigator === 'undefined' || !navigator.gpu) return false;
        try {
            const adapter = await navigator.gpu.requestAdapter();
            return Boolean(adapter);
        } catch {
            return false;
        }
    }

    function stripThinking(text) {
        let out = String(text || '');
        // DeepSeek-R1 style reasoning blocks.
        out = out.replace(/[\s\S]*?<\/think>/gi, '');
        // If the model never closed its reasoning block, drop the partial block.
        const openIdx = out.indexOf('<think');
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

    function toFriendlyError(err) {
        const msg = String((err && err.message) || err || '');
        const lower = msg.toLowerCase();
        if (/webgpu|gpu adapter|navigator\.gpu|requestadapter/.test(lower)) {
            return new Error(
                'WebGPU is not available in this browser. Use a recent desktop Chrome, Edge, or Safari 18+ with hardware acceleration enabled, or choose a server model.'
            );
        }
        if (/out of memory|oom|device lost|lost device|vram|buffer size/.test(lower)) {
            return new Error(
                'The local model ran out of GPU memory. Close other tabs, pick a smaller local model, or choose a server model.'
            );
        }
        if (/context|prompt length|exceed.*token|max.*token|too long/.test(lower)) {
            return new Error(
                'The prompt is too long for this local model (4,096-token context). Shorten the resume or job description, pick a larger-context server model, or try again.'
            );
        }
        if (/failed to fetch|networkerror|import|module script/.test(lower)) {
            return new Error(
                'Could not load the local model runtime from the CDN. Check your connection or choose a server model.'
            );
        }
        return err;
    }

    class LocalLLM {
        constructor(webllmUrl) {
            this.webllmUrl = webllmUrl;
            this.engine = null;
            this.loadedModelId = '';
            this.loadingModelId = '';
        }

        get ready() {
            return Boolean(this.engine && this.loadedModelId);
        }

        isLoaded(modelId) {
            return Boolean(this.engine && this.loadedModelId === modelId);
        }

        async ensureModel(modelId, onProgress) {
            if (!modelId) throw new Error('No local model selected.');
            if (this.isLoaded(modelId)) return;

            let webllm;
            try {
                webllm = await loadWebLLM(this.webllmUrl);
            } catch (err) {
                throw toFriendlyError(err);
            }

            const initProgressCallback = (info) => {
                if (typeof onProgress !== 'function') return;
                onProgress({
                    progress: typeof info?.progress === 'number' ? info.progress : 0,
                    text: info?.text || '',
                });
            };

            try {
                if (!this.engine) {
                    this.engine = await webllm.CreateMLCEngine(modelId, {
                        initProgressCallback,
                    });
                } else {
                    await this.engine.reload(modelId, {
                        initProgressCallback,
                    });
                }
                this.loadedModelId = modelId;
            } catch (err) {
                this.loadedModelId = '';
                throw toFriendlyError(err);
            }
        }

        async _complete(options, streamCallback) {
            const engine = this.engine;
            if (!engine) throw new Error('Local model is not loaded yet.');
            const baseRequest = {
                messages: [
                    { role: 'system', content: options.systemPrompt },
                    { role: 'user', content: options.userPrompt },
                ],
                temperature: typeof options.temperature === 'number' ? options.temperature : 0.1,
                max_tokens: options.maxTokens || 1500,
                stream: true,
            };
            if (options.json !== false) {
                baseRequest.response_format = { type: 'json_object' };
            }

            async function run(request) {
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
            }

            try {
                return await run(baseRequest);
            } catch (err) {
                const msg = String((err && err.message) || err || '').toLowerCase();
                // Some model templates reject response_format; retry without it.
                if (baseRequest.response_format && /response_format|structured|json_object|schema/.test(msg)) {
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
                    throw new Error('The local model did not return valid JSON. Try again, or choose a server model.');
                }
            }
        }
    }

    window.ResumeAILocal = {
        LocalLLM,
        checkWebGPUSupport,
        loadWebLLM,
        stripThinking,
        parseJsonLoose,
    };
})();
