// Regression tests for backend/static/local_ai.js against a fake WebLLM module.
// Run with: node tests/test_local_ai_runtime.test.mjs
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');

globalThis.window = globalThis;
await import(pathToFileURL(path.join(ROOT, 'backend', 'static', 'local_ai.js')).href);

const {
    LocalLLM,
    engineHasModel,
    parseJsonLoose,
    stripThinking,
} = globalThis.ResumeAILocal;
const FAKE_WEBLLM_URL = pathToFileURL(path.join(HERE, 'fake_webllm_fixture.mjs')).href;

async function* chunkStream(pieces) {
    for (const piece of pieces) {
        yield { choices: [{ delta: { content: piece } }] };
    }
}

function makeEngine(modelId, hooks = {}) {
    const state = {
        unloaded: 0,
        reloadCalls: [],
        chatRequests: [],
        progressEvents: [],
    };
    const engine = {
        loadedModelIdToPipeline: new Map(modelId ? [[modelId, {}]] : []),
        _progress: null,
        setInitProgressCallback(cb) {
            engine._progress = cb;
        },
        async unload() {
            state.unloaded += 1;
            engine.loadedModelIdToPipeline.clear();
        },
        async reload(nextModelId, ...rest) {
            state.reloadCalls.push({ modelId: nextModelId, extraArgs: rest });
            if (hooks.reloadImpl) {
                return hooks.reloadImpl(engine, nextModelId, state);
            }
            engine.loadedModelIdToPipeline.clear();
            engine.loadedModelIdToPipeline.set(nextModelId, {});
            if (typeof engine._progress === 'function') {
                engine._progress({ progress: 0.75, text: `Loaded ${nextModelId}` });
            }
        },
        chat: {
            completions: {
                async create(request) {
                    // Snapshot the request because the runtime may delete
                    // response_format on a retry.
                    state.chatRequests.push({
                        ...request,
                        messages: request.messages.map((m) => ({ ...m })),
                    });
                    if (hooks.chatImpl) {
                        return hooks.chatImpl(engine, request, state);
                    }
                    return chunkStream(['{"ok":true}']);
                },
            },
        },
    };
    return { engine, state };
}

function setCreateHook(fn) {
    globalThis.__fakeCreateMLCEngine = fn;
}

const tests = [];
function test(name, fn) {
    tests.push({ name, fn });
}

test('rejects and never marks loaded when CreateMLCEngine resolves with an empty pipeline map', async () => {
    const { engine, state } = makeEngine('');
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        return engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await assert.rejects(
        llm.ensureModel('Qwen2.5-1.5B-Instruct-q4f32_1-MLC'),
        /did not finish loading/i
    );
    assert.equal(creates, 1);
    assert.equal(state.unloaded, 1, 'the broken engine must be unloaded');
    assert.equal(llm.isLoaded('Qwen2.5-1.5B-Instruct-q4f32_1-MLC'), false);
    assert.equal(llm.ready, false);
    assert.match(llm.lastError.message, /did not finish loading/i);
});

test('loads a model, reports progress, streams tokens, and parses fenced JSON with thinking stripped', async () => {
    const modelId = 'Qwen2.5-1.5B-Instruct-q4f32_1-MLC';
    const { engine, state } = makeEngine(modelId, {
        chatImpl: () => chunkStream([
            '<think>private reasoning</think>',
            '```json\n',
            '{"ok": true, "n": 1}',
            '\n```',
        ]),
    });
    let creates = 0;
    setCreateHook(async (id, config) => {
        creates += 1;
        assert.equal(id, modelId);
        config.initProgressCallback?.({ progress: 0.4, text: 'Fetching weights' });
        config.initProgressCallback?.({ progress: 1, text: 'Ready' });
        return engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    const progress = [];
    const tokens = [];
    await llm.ensureModel(modelId, (info) => progress.push(info));
    assert.equal(llm.isLoaded(modelId), true);
    assert.equal(llm.ready, true);
    assert.deepEqual(progress.map((p) => p.progress), [0.4, 1]);

    const result = await llm.chatJson({
        modelId,
        systemPrompt: 'Return JSON.',
        userPrompt: 'Say ok.',
        maxTokens: 1500,
        onToken: (text, chunks) => tokens.push({ text, chunks }),
    });
    assert.deepEqual(result, { ok: true, n: 1 });
    assert.equal(creates, 1);
    const req = state.chatRequests[0];
    assert.equal(req.model, modelId);
    assert.equal(req.stream, true);
    assert.deepEqual(req.response_format, { type: 'json_object' });
    assert.equal(req.max_tokens, 1500);
    assert.equal(req.messages[0].role, 'system');
    assert.equal(req.messages[1].content, 'Say ok.');
    assert.ok(tokens.length >= 1);
    assert.ok(tokens[tokens.length - 1].text.includes('{'));
});

test('rejects overly long prompts before calling the engine and caps completion tokens to the 4096 context', async () => {
    const modelId = 'small-model';
    const { engine, state } = makeEngine(modelId);
    setCreateHook(async () => engine);
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await llm.ensureModel(modelId);

    await assert.rejects(
        llm.chatJson({
            modelId,
            systemPrompt: 's'.repeat(14000),
            userPrompt: 'u'.repeat(14000),
        }),
        /too long/i
    );
    assert.equal(state.chatRequests.length, 0);

    await llm.chatJson({
        modelId,
        systemPrompt: 'Short system prompt',
        userPrompt: 'Short user prompt',
        contextWindow: 4096,
        maxTokens: 5000,
    });
    const req = state.chatRequests[0];
    assert.ok(req.max_tokens > 64 && req.max_tokens < 4096, req.max_tokens);
    assert.ok(req.max_tokens <= 4096 - 16);
});

test('retries once without response_format when a model template rejects structured output', async () => {
    const modelId = 'template-model';
    let call = 0;
    const { engine, state } = makeEngine(modelId, {
        chatImpl: (eng, request) => {
            call += 1;
            if (request.response_format) {
                throw new Error('response_format json_object is not supported by this model');
            }
            return chunkStream(['{"fallback":true}']);
        },
    });
    setCreateHook(async () => engine);
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    const result = await llm.chatJson({
        modelId,
        systemPrompt: 's',
        userPrompt: 'u',
    });
    assert.deepEqual(result, { fallback: true });
    assert.equal(call, 2);
    assert.ok(state.chatRequests[0].response_format);
    assert.equal(state.chatRequests[1].response_format, undefined);
});

test('serializes overlapping load requests so they cannot abort each other', async () => {
    const modelId = 'overlap-model';
    let releaseCreate;
    const createGate = new Promise((resolve) => { releaseCreate = resolve; });
    const { engine, state } = makeEngine(modelId);
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        await createGate;
        return engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    const first = llm.ensureModel(modelId);
    const second = llm.ensureModel(modelId);
    await Promise.resolve();
    await Promise.resolve();
    assert.equal(creates, 1, 'second call must wait for the first load');
    releaseCreate();
    await Promise.all([first, second]);
    assert.equal(creates, 1);
    assert.equal(llm.isLoaded(modelId), true);
    assert.equal(state.chatRequests.length, 0);
});

test('switching models uses reload with one argument and the new progress callback', async () => {
    const firstModel = 'model-a';
    const secondModel = 'model-b';
    const { engine, state } = makeEngine(firstModel);
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        return engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await llm.ensureModel(firstModel);
    const progress = [];
    await llm.ensureModel(secondModel, (info) => progress.push(info));
    assert.equal(creates, 1, 'existing engine should be reused for a switch');
    assert.equal(state.reloadCalls.length, 1);
    assert.equal(state.reloadCalls[0].modelId, secondModel);
    assert.deepEqual(state.reloadCalls[0].extraArgs, [], 'reload() must not get chat options as a second argument');
    assert.equal(llm.isLoaded(secondModel), true);
    assert.equal(llm.isLoaded(firstModel), false);
    assert.equal(engine.loadedModelIdToPipeline.has(secondModel), true);
    assert.deepEqual(progress, [{ progress: 0.75, text: 'Loaded model-b' }]);
});

test('falls back to a fresh engine when reload() silently resolves after an abort', async () => {
    const firstModel = 'model-a';
    const secondModel = 'model-b';
    const first = makeEngine(firstModel, {
        reloadImpl: (eng) => {
            // Mirrors WebLLM 0.2.89: AbortError is swallowed and the model map is empty.
            eng.loadedModelIdToPipeline.clear();
        },
    });
    const fresh = makeEngine(secondModel);
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        return creates === 1 ? first.engine : fresh.engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await llm.ensureModel(firstModel);
    await llm.ensureModel(secondModel);
    assert.equal(creates, 2);
    assert.equal(first.state.unloaded, 1);
    assert.equal(llm.isLoaded(secondModel), true);
    assert.equal(llm.engine, fresh.engine);
});

test('falls back to a fresh engine when reload() rejects', async () => {
    const first = makeEngine('model-a', {
        reloadImpl: async () => { throw new Error('AbortError: reload aborted'); },
    });
    const fresh = makeEngine('model-b');
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        return creates === 1 ? first.engine : fresh.engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await llm.ensureModel('model-a');
    await llm.ensureModel('model-b');
    assert.equal(creates, 2);
    assert.equal(llm.isLoaded('model-b'), true);
    assert.equal(llm.engine, fresh.engine);
});

test('recovers once from WebLLM Model not loaded during a chat request', async () => {
    const modelId = 'Qwen2.5-1.5B-Instruct-q4f32_1-MLC';
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        if (creates === 1) {
            const broken = makeEngine(modelId, {
                chatImpl: () => {
                    broken.engine.loadedModelIdToPipeline.clear();
                    throw new Error(
                        'Model not loaded before trying to complete ChatCompletionRequest. '
                        + 'Please ensure you have called MLCEngine.reload(model) to load the model '
                        + 'before initiating APIs, or initialize your engine using CreateMLCEngine() '
                        + 'with a valid model configuration.'
                    );
                },
            });
            return broken.engine;
        }
        const healthy = makeEngine(modelId, {
            chatImpl: () => chunkStream(['{"recovered":true}']),
        });
        return healthy.engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    const result = await llm.chatJson({
        modelId,
        systemPrompt: 'Return JSON.',
        userPrompt: 'Say recovered.',
    });
    assert.deepEqual(result, { recovered: true });
    assert.equal(creates, 2);
    assert.equal(llm.isLoaded(modelId), true);
});

test('does not loop forever if Model not loaded repeats on the retry', async () => {
    const modelId = 'loop-model';
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        const broken = makeEngine(modelId, {
            chatImpl: () => {
                broken.engine.loadedModelIdToPipeline.clear();
                throw new Error('Model not loaded before trying to complete ChatCompletionRequest.');
            },
        });
        return broken.engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await assert.rejects(
        llm.chatJson({ modelId, systemPrompt: 's', userPrompt: 'u' }),
        /stopped unexpectedly/i
    );
    assert.equal(creates, 2, 'only one recovery attempt is allowed');
});

test('reloads when chat requests a different model than the one currently loaded', async () => {
    const firstModel = 'model-a';
    const secondModel = 'model-b';
    const { engine, state } = makeEngine(firstModel);
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        return engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    await llm.ensureModel(firstModel);
    await llm.chatJson({ modelId: secondModel, systemPrompt: 's', userPrompt: 'u' });
    assert.equal(creates, 1);
    assert.equal(state.reloadCalls.length, 1);
    assert.equal(state.reloadCalls[0].modelId, secondModel);
    assert.equal(state.chatRequests[0].model, secondModel);
    assert.equal(llm.isLoaded(secondModel), true);
});

test('recovers from a device-lost error during chat', async () => {
    const modelId = 'device-lost-model';
    let creates = 0;
    setCreateHook(async () => {
        creates += 1;
        if (creates === 1) {
            const lost = makeEngine(modelId, {
                chatImpl: () => { throw new Error('Device is lost'); },
                reloadImpl: async () => { throw new Error('Device is lost'); },
            });
            return lost.engine;
        }
        const healthy = makeEngine(modelId, {
            chatImpl: () => chunkStream(['{"ok":"after-reset"}']),
        });
        return healthy.engine;
    });
    const llm = new LocalLLM(FAKE_WEBLLM_URL);
    const result = await llm.chatJson({ modelId, systemPrompt: 's', userPrompt: 'u' });
    assert.deepEqual(result, { ok: 'after-reset' });
    assert.equal(creates, 2);
    assert.equal(llm.isLoaded(modelId), true);
});

test('helper parsing and engine detection behave as expected', () => {
    assert.equal(stripThinking('<think>secret</think>visible'), 'visible');
    assert.equal(stripThinking('<think>unclosed reasoning'), '');
    assert.deepEqual(parseJsonLoose('prefix {"a": 1} suffix'), { a: 1 });
    assert.deepEqual(parseJsonLoose('```json\n{"a": 2}\n```'), { a: 2 });
    assert.equal(engineHasModel({ loadedModelIdToPipeline: new Map([['m', {}]]) }, 'm'), true);
    assert.equal(engineHasModel({ loadedModelIdToPipeline: new Map() }, 'm'), false);
    assert.equal(engineHasModel({ modelId: 'm' }, 'm'), true);
});

let failed = 0;
for (const { name, fn } of tests) {
    try {
        await fn();
        console.log(`PASS ${name}`);
    } catch (err) {
        failed += 1;
        console.error(`FAIL ${name}`);
        console.error(err);
    }
}

if (failed) {
    console.error(`${failed} of ${tests.length} local runtime tests failed`);
    process.exit(1);
}
console.log(`All ${tests.length} local runtime tests passed`);
