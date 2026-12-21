// Minimal stand-in for @mlc-ai/web-llm's module surface used by local_ai.js.
// The actual behavior is supplied per-test through globalThis.__fakeCreateMLCEngine.
export async function CreateMLCEngine(modelId, config) {
    if (typeof globalThis.__fakeCreateMLCEngine !== 'function') {
        throw new Error('fake WebLLM hook is not configured');
    }
    return globalThis.__fakeCreateMLCEngine(modelId, config);
}
