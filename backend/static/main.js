// --- State Management ---
let currentStep = 1;
let selectedTemplateId = 'classic';
let globalResumeData = null;
let generatedPdfBase64 = null;
let generatedDocxBase64 = null;
let generatedCandidateName = '';
let generatedCoverLetterText = '';
let generatedCoverLetterPdfBase64 = null;
let pdfPreviewUrl = null;
let resumeInputMode = 'file'; // 'file' | 'paste' | 'saved'

const SAVED_RESUME_KEY = 'resumeai_master_resume';
const HISTORY_KEY = 'resumeHistory';
const MODEL_STORAGE_KEY = 'resumeai_selected_model';
const BYOK_STORAGE_KEY = 'resumeai_byok_v1';
const BYOK_TTL_MS = 24 * 60 * 60 * 1000;
const BYOK_PROVIDERS = ['openrouter', 'mistral', 'azure'];
const MAX_HISTORY_ITEMS = 10;

let modelCatalog = null;
let selectedModelId = '';
let deviceCapabilities = null;
let deviceCapabilityPromise = null;
let localLLM = null;
let cachedLocalJd = null; // { key, value }
let byokExpiryTimer = null;
let toastTimer = null;

const TEMPLATES = [
    { id: 'classic',      name: 'The Clean Classic', type: 'Professional',  color: 'bg-slate-100',  accent: '#111827' },
    { id: 'classic_blue', name: 'Classic Blue',       type: 'Professional',  color: 'bg-blue-50',    accent: '#1a56db' },
    { id: 'modern',       name: 'The Balanced',       type: 'Creative',      color: 'bg-teal-50',    accent: '#0f766e' },
    { id: 'developer',    name: 'The Developer',      type: 'Technical',     color: 'bg-stone-100',  accent: '#6366f1' },
    { id: 'compact',      name: 'The Compact',        type: 'High Density',  color: 'bg-indigo-50',  accent: '#334155' }
];

// --- DOM Elements ---
const pageViews = document.querySelectorAll('.page-view');
const navBtns = document.querySelectorAll('.nav-btn');
const stepViews = document.querySelectorAll('.step-view');
const progressBar = document.getElementById('progress-bar');
const stepLabels = document.querySelectorAll('.step-label');
const progressContainer = document.getElementById('progress-container');
const loadingOverlay = document.getElementById('loading-overlay');
const loadingTitle = document.getElementById('loading-title');
const loadingDesc = document.getElementById('loading-desc');
const loadingProgress = document.getElementById('loading-progress');

const fileInput = document.getElementById('file-input');
const btnNext1 = document.getElementById('btn-next-1');
const jdInput = document.getElementById('jd-input');
const btnNext2 = document.getElementById('btn-next-2');
const templateGrid = document.getElementById('template-grid');
const btnNext3 = document.getElementById('btn-next-3');
const btnNext4 = document.getElementById('btn-next-4');
const clarifyingQuestionsStep = document.getElementById('clarifying-questions-step');
const skillGapsWrapper = document.getElementById('skill-gaps-wrapper');
const skillGapsStep = document.getElementById('skill-gaps-step');
const projectLinksStep = document.getElementById('project-links-step');
const userContextInput = document.getElementById('user-context-input');
const btnDownload = document.getElementById('btn-download');
const btnDownloadDocx = document.getElementById('btn-download-docx');
const includeCoverLetterInput = document.getElementById('include-cover-letter');
const dropzone = document.getElementById('dropzone');
const uploadPrompt = document.getElementById('upload-prompt');
const fileDisplay = document.getElementById('file-display');
const resumeTextInput = document.getElementById('resume-text-input');
const resumeCharCount = document.getElementById('resume-char-count');
const savedResumeNote = document.getElementById('saved-resume-note');
let projectLinkInputs = [];

// --- Helpers ---
function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[ch]));
}

function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
        window.lucide.createIcons();
    }
}

function showLoading(title, desc, progress = 10) {
    loadingTitle.textContent = title;
    loadingDesc.textContent = desc;
    setLoadingProgress(progress);
    loadingOverlay.classList.remove('hidden');
    loadingOverlay.classList.add('flex');
}

function hideLoading() {
    loadingOverlay.classList.add('hidden');
    loadingOverlay.classList.remove('flex');
}

function setLoadingProgress(percent) {
    if (!loadingProgress) return;
    const clamped = Math.max(5, Math.min(100, Number(percent) || 5));
    loadingProgress.style.width = `${clamped}%`;
}

const TOAST_STYLES = {
    error: 'border-red-200 bg-red-50 text-red-900',
    warning: 'border-amber-200 bg-amber-50 text-amber-900',
    info: 'border-slate-200 bg-white text-slate-800',
    success: 'border-emerald-200 bg-emerald-50 text-emerald-900',
};

function hideToast() {
    const el = document.getElementById('app-toast');
    if (!el) return;
    el.classList.add('hidden');
    el.classList.remove('flex');
    if (toastTimer) {
        clearTimeout(toastTimer);
        toastTimer = null;
    }
}

function showToast(message, type = 'error', timeout = 9000) {
    const el = document.getElementById('app-toast');
    const textEl = document.getElementById('app-toast-text');
    if (!el || !textEl) {
        console.warn(message);
        return;
    }
    textEl.textContent = String(message || '');
    el.className = `fixed left-1/2 top-4 z-[200] flex w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg ${TOAST_STYLES[type] || TOAST_STYLES.info}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = null;
    if (timeout > 0) toastTimer = setTimeout(hideToast, timeout);
}

function errorMessage(error, fallback) {
    if (error && typeof error.message === 'string' && error.message.trim()) {
        return error.message.trim();
    }
    return fallback;
}

function initToast() {
    const closeBtn = document.getElementById('app-toast-close');
    if (closeBtn) closeBtn.addEventListener('click', hideToast);
}

function safeStorageGet(key) {
    try {
        return localStorage.getItem(key);
    } catch {
        return null;
    }
}

function safeStorageSet(key, value) {
    try {
        localStorage.setItem(key, value);
        return true;
    } catch {
        return false;
    }
}

// --- Bring-your-own-key credentials (browser only, expire after 24 hours) ---
function readByokStore() {
    const empty = { version: 1, providers: {} };
    const raw = safeStorageGet(BYOK_STORAGE_KEY);
    if (!raw) return empty;
    let parsed;
    try {
        parsed = JSON.parse(raw);
    } catch {
        safeStorageSet(BYOK_STORAGE_KEY, JSON.stringify(empty));
        return empty;
    }
    const source = parsed && typeof parsed === 'object' && parsed.providers && typeof parsed.providers === 'object'
        ? parsed.providers
        : {};
    const providers = {};
    let changed = !parsed || parsed.version !== 1;
    const now = Date.now();
    BYOK_PROVIDERS.forEach((provider) => {
        const entry = source[provider];
        if (entry === undefined) return;
        if (!entry || typeof entry !== 'object' || typeof entry.api_key !== 'string' || !entry.api_key.trim()) {
            changed = true;
            return;
        }
        const savedAt = Number(entry.saved_at) || 0;
        if (!savedAt || now - savedAt >= BYOK_TTL_MS) {
            changed = true;
            return;
        }
        const cleaned = { api_key: entry.api_key.trim(), saved_at: savedAt };
        if (typeof entry.model === 'string' && entry.model.trim()) cleaned.model = entry.model.trim();
        if (provider === 'azure') {
            cleaned.endpoint = typeof entry.endpoint === 'string' ? entry.endpoint.trim() : '';
            cleaned.deployment = typeof entry.deployment === 'string' ? entry.deployment.trim() : '';
            if (typeof entry.api_version === 'string' && entry.api_version.trim()) {
                cleaned.api_version = entry.api_version.trim();
            }
        }
        providers[provider] = cleaned;
    });
    if (changed) {
        safeStorageSet(BYOK_STORAGE_KEY, JSON.stringify({ version: 1, providers }));
    }
    return { version: 1, providers };
}

function writeByokStore(store) {
    return safeStorageSet(BYOK_STORAGE_KEY, JSON.stringify({
        version: 1,
        providers: (store && store.providers) || {},
    }));
}

function getByokCredentials() {
    const store = readByokStore();
    const credentials = {};
    BYOK_PROVIDERS.forEach((provider) => {
        const entry = store.providers[provider];
        if (!entry) return;
        if (provider === 'azure') {
            if (!entry.endpoint || !entry.deployment) return;
            credentials.azure = {
                api_key: entry.api_key,
                endpoint: entry.endpoint,
                deployment: entry.deployment,
            };
            if (entry.api_version) credentials.azure.api_version = entry.api_version;
        } else {
            credentials[provider] = { api_key: entry.api_key };
            if (entry.model) credentials[provider].model = entry.model;
        }
    });
    return Object.keys(credentials).length ? credentials : null;
}

function base64EncodeUtf8(text) {
    const bytes = new TextEncoder().encode(text);
    let binary = '';
    for (let i = 0; i < bytes.length; i += 1) {
        binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
}

function getAICredentialsHeader() {
    const credentials = getByokCredentials();
    if (!credentials) return '';
    try {
        return base64EncodeUtf8(JSON.stringify(credentials));
    } catch {
        return '';
    }
}

function withAICredentials(init = {}) {
    const header = getAICredentialsHeader();
    if (!header) return init;
    const headers = new Headers(init.headers || {});
    headers.set('X-AI-Credentials', header);
    return { ...init, headers };
}

function azureEndpointLooksValid(endpoint) {
    try {
        const parsed = new URL(endpoint);
        if (parsed.protocol !== 'https:') return false;
        const host = parsed.hostname.toLowerCase();
        return [
            '.openai.azure.com',
            '.cognitiveservices.azure.com',
            '.services.ai.azure.com',
            '.openai.azure.cn',
            '.cognitiveservices.azure.cn',
            '.openai.azure.us',
            '.cognitiveservices.azure.us',
        ].some((suffix) => host.endsWith(suffix));
    } catch {
        return false;
    }
}

function formatByokRemaining(ms) {
    const totalMinutes = Math.max(0, Math.ceil(ms / 60000));
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    if (hours > 0) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
}

function updateByokUI() {
    const store = readByokStore();
    const now = Date.now();
    BYOK_PROVIDERS.forEach((provider) => {
        const status = document.getElementById(`byok-${provider}-status`);
        if (!status) return;
        const entry = store.providers[provider];
        if (entry) {
            const remaining = entry.saved_at + BYOK_TTL_MS - now;
            status.textContent = `Saved in this browser · expires in ${formatByokRemaining(remaining)}`;
            status.className = 'text-[11px] font-medium text-emerald-600';
        } else {
            status.textContent = 'No key saved · keys expire after 24h';
            status.className = 'text-[11px] text-slate-500';
        }
    });
}

function scheduleByokExpiry() {
    if (byokExpiryTimer) clearTimeout(byokExpiryTimer);
    const store = readByokStore();
    const savedAt = Object.values(store.providers)
        .map((entry) => Number(entry.saved_at) || 0)
        .filter((value) => value > 0);
    if (!savedAt.length) return;
    const nextExpiry = Math.min(...savedAt) + BYOK_TTL_MS;
    const delay = Math.max(1000, nextExpiry - Date.now() + 500);
    byokExpiryTimer = setTimeout(async () => {
        updateByokUI();
        scheduleByokExpiry();
        try {
            await refreshModelCatalog();
        } catch (err) {
            console.warn('Model catalog refresh after key expiry failed:', err);
        }
    }, delay);
}

function showByokError(message) {
    const el = document.getElementById('byok-error');
    if (!el) {
        if (message) showToast(message, 'warning');
        return;
    }
    if (!message) {
        el.textContent = '';
        el.classList.add('hidden');
        return;
    }
    el.textContent = String(message);
    el.classList.remove('hidden');
}

function openByokModal() {
    const store = readByokStore();
    showByokError('');
    const setValue = (id, value) => {
        const el = document.getElementById(id);
        if (el) el.value = value || '';
    };
    const or = store.providers.openrouter || {};
    setValue('byok-openrouter-key', or.api_key);
    setValue('byok-openrouter-model', or.model);
    const mistral = store.providers.mistral || {};
    setValue('byok-mistral-key', mistral.api_key);
    setValue('byok-mistral-model', mistral.model);
    const azure = store.providers.azure || {};
    setValue('byok-azure-key', azure.api_key);
    setValue('byok-azure-endpoint', azure.endpoint);
    setValue('byok-azure-deployment', azure.deployment);
    setValue('byok-azure-api-version', azure.api_version);
    updateByokUI();
    const modal = document.getElementById('byok-modal');
    if (modal) modal.classList.remove('hidden');
    if (typeof closeMobileSidebar === 'function') closeMobileSidebar();
}

function closeByokModal() {
    const modal = document.getElementById('byok-modal');
    if (modal) modal.classList.add('hidden');
}

async function refreshModelCatalog() {
    const res = await fetch('/api/ai/models', withAICredentials());
    if (!res.ok) throw new Error(await readErrorMessage(res));
    const catalog = await res.json();
    modelCatalog = catalog;
    const models = Array.isArray(modelCatalog.models) ? modelCatalog.models : [];
    const saved = safeStorageGet(MODEL_STORAGE_KEY);
    const picked = pickModelSelection(models, { current: selectedModelId, saved });
    selectedModelId = picked ? picked.id : '';
    populateModelSelects();
    updateModelUI();
    return catalog;
}

async function saveByokProvider(provider) {
    const value = (id) => {
        const el = document.getElementById(id);
        return el ? el.value.trim() : '';
    };
    let entry;
    if (provider === 'openrouter') {
        const apiKey = value('byok-openrouter-key');
        if (!apiKey) return showByokError('Enter your OpenRouter API key.');
        entry = { api_key: apiKey };
        const model = value('byok-openrouter-model');
        if (model) entry.model = model;
    } else if (provider === 'mistral') {
        const apiKey = value('byok-mistral-key');
        if (!apiKey) return showByokError('Enter your Mistral API key.');
        entry = { api_key: apiKey };
        const model = value('byok-mistral-model');
        if (model) entry.model = model;
    } else if (provider === 'azure') {
        const apiKey = value('byok-azure-key');
        const endpoint = value('byok-azure-endpoint');
        const deployment = value('byok-azure-deployment');
        if (!apiKey) return showByokError('Enter your Azure OpenAI API key.');
        if (!azureEndpointLooksValid(endpoint)) {
            return showByokError('Enter your Azure OpenAI endpoint as https://your-resource.openai.azure.com.');
        }
        if (!deployment) return showByokError('Enter your Azure OpenAI deployment name.');
        entry = { api_key: apiKey, endpoint, deployment };
        const apiVersion = value('byok-azure-api-version');
        if (apiVersion) entry.api_version = apiVersion;
    } else {
        return;
    }
    entry.saved_at = Date.now();
    const store = readByokStore();
    store.providers[provider] = entry;
    if (!writeByokStore(store)) {
        return showByokError('Could not save the key in this browser. Storage may be blocked or full.');
    }
    showByokError('');
    updateByokUI();
    scheduleByokExpiry();
    try {
        await refreshModelCatalog();
    } catch (err) {
        console.warn('Model catalog refresh after saving key failed:', err);
    }
}

async function clearByokProvider(provider) {
    const store = readByokStore();
    delete store.providers[provider];
    writeByokStore(store);
    updateByokUI();
    scheduleByokExpiry();
    try {
        await refreshModelCatalog();
    } catch (err) {
        console.warn('Model catalog refresh after clearing key failed:', err);
    }
}

async function clearAllByok() {
    writeByokStore({ version: 1, providers: {} });
    ['openrouter', 'mistral', 'azure'].forEach((provider) => {
        const keyInput = document.getElementById(`byok-${provider}-key`);
        if (keyInput) keyInput.value = '';
    });
    updateByokUI();
    scheduleByokExpiry();
    try {
        await refreshModelCatalog();
    } catch (err) {
        console.warn('Model catalog refresh after clearing keys failed:', err);
    }
}

function initByokUI() {
    document.querySelectorAll('.btn-open-byok').forEach((btn) => {
        btn.addEventListener('click', openByokModal);
    });
    const modal = document.getElementById('byok-modal');
    if (modal) {
        modal.querySelectorAll('[data-byok-close]').forEach((el) => {
            el.addEventListener('click', closeByokModal);
        });
    }
    const closeBtn = document.getElementById('byok-close');
    if (closeBtn) closeBtn.addEventListener('click', closeByokModal);
    BYOK_PROVIDERS.forEach((provider) => {
        const saveBtn = document.getElementById(`byok-save-${provider}`);
        if (saveBtn) saveBtn.addEventListener('click', () => saveByokProvider(provider));
        const clearBtn = document.getElementById(`byok-clear-${provider}`);
        if (clearBtn) clearBtn.addEventListener('click', () => clearByokProvider(provider));
    });
    const clearAllBtn = document.getElementById('byok-clear-all');
    if (clearAllBtn) clearAllBtn.addEventListener('click', clearAllByok);
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') closeByokModal();
    });
    updateByokUI();
}

// --- AI model selector (server models + browser-local open-source models) ---
const modelSelects = [
    document.getElementById('model-select'),
    document.getElementById('model-select-step4'),
].filter(Boolean);

function getSelectedModel() {
    if (!modelCatalog || !Array.isArray(modelCatalog.models)) return null;
    return modelCatalog.models.find((m) => m.id === selectedModelId) || null;
}

function isBrowserModel(model = getSelectedModel()) {
    return Boolean(model && model.provider === 'browser');
}

// --- Device capability helpers (mobile / low-CPU / WebGPU) ---
function isMobileDevice() {
    if (deviceCapabilities) return Boolean(deviceCapabilities.mobile);
    if (window.ResumeAILocal && typeof window.ResumeAILocal.isMobileUserAgent === 'function') {
        try {
            return window.ResumeAILocal.isMobileUserAgent();
        } catch {
            // fall through to UA check
        }
    }
    return /Android|iPhone|iPad|iPod|Mobile|Windows Phone/i.test(navigator.userAgent || '');
}

function fallbackCapabilities() {
    const mobile = isMobileDevice();
    return {
        mobile,
        webgpu: false,
        webgpuReason: 'capability check unavailable',
        gpuName: '',
        softwareRenderer: false,
        architecture: 'unknown',
        cpuThreads: Number(navigator.hardwareConcurrency) || 0,
        memoryGb: Number(navigator.deviceMemory) || 0,
        lowPower: false,
        localModelSupport: {
            level: 'blocked',
            allowed: false,
            limited: false,
            reason: mobile
                ? 'Phones and tablets usually have too little GPU memory and mobile browsers often lack stable WebGPU. Hosted models work normally on this device — browser-local models need a desktop browser.'
                : 'WebGPU is not available in this browser. Use a recent desktop Chrome, Edge, or Safari 18+ with hardware acceleration enabled, or choose a server model.',
        },
        summary: mobile ? 'Phone/tablet · WebGPU unavailable' : 'WebGPU unavailable',
    };
}

function localModelBlockReason(caps = deviceCapabilities) {
    if (caps && caps.localModelSupport && caps.localModelSupport.level === 'blocked') {
        return caps.localModelSupport.reason;
    }
    if (!caps && isMobileDevice()) {
        return 'Phones and tablets usually have too little GPU memory and mobile browsers often lack stable WebGPU. Hosted models work normally on this device — browser-local models need a desktop browser.';
    }
    return '';
}

function localModelLimitedReason(caps = deviceCapabilities) {
    if (caps && caps.localModelSupport && caps.localModelSupport.level === 'limited') {
        return caps.localModelSupport.reason;
    }
    return '';
}

function isModelSelectable(model, caps = deviceCapabilities) {
    if (!model) return false;
    if (!isBrowserModel(model)) return true;
    return !localModelBlockReason(caps);
}

function pickModelSelection(models, options = {}) {
    if (!Array.isArray(models) || !models.length) return null;
    const byId = (id) => (id ? models.find((m) => m.id === id) : null);
    const current = byId(options.current);
    if (current && isModelSelectable(current)) return current;
    const saved = byId(options.saved);
    if (saved && isModelSelectable(saved)) return saved;
    const preferred = byId(modelCatalog && modelCatalog.default_model_id);
    if (preferred && isModelSelectable(preferred)) return preferred;
    const server = models.find((m) => !isBrowserModel(m) && isModelSelectable(m));
    if (server) return server;
    const anySelectable = models.find((m) => isModelSelectable(m));
    if (anySelectable) return anySelectable;
    return current || saved || preferred || models[0];
}

function applyCapabilitySelection() {
    if (!modelCatalog) return;
    const models = modelCatalog.models || [];
    const current = models.find((m) => m.id === selectedModelId);
    if (current && isModelSelectable(current)) return;
    const replacement = pickModelSelection(models, { current: selectedModelId, saved: null });
    if (replacement && replacement.id !== selectedModelId) {
        selectedModelId = replacement.id;
        cachedLocalJd = null;
        safeStorageSet(MODEL_STORAGE_KEY, selectedModelId);
        if (!isBrowserModel(replacement)) {
            const blocked = deviceCapabilities && deviceCapabilities.localModelSupport;
            const isMobile = Boolean(deviceCapabilities && deviceCapabilities.mobile);
            const msg = isMobile
                ? 'Hosted model selected: browser-local models are not supported on phones/tablets.'
                : 'Hosted model selected: browser-local models need a desktop browser with WebGPU.';
            if (blocked) showToast(msg, 'info', 7000);
        }
    }
}

function buildDeviceNote(caps) {
    if (!caps) return 'Checking this device’s browser support for local AI models...';
    const level = caps.localModelSupport ? caps.localModelSupport.level : 'blocked';
    let verdict;
    if (level === 'blocked') {
        verdict = caps.mobile
            ? 'Hosted models work normally here; browser-local models are disabled on phones/tablets.'
            : 'Hosted models work normally here; browser-local models are disabled on this device.';
    } else if (level === 'limited') {
        verdict = 'Browser-local models can run but will be slow on this device.';
    } else {
        verdict = 'Browser-local models can run on this device.';
    }
    return `This device: ${caps.summary}. ${verdict}`;
}

function updateDeviceNotes() {
    document.querySelectorAll('.device-capability-note').forEach((el) => {
        el.textContent = buildDeviceNote(deviceCapabilities);
    });
}

function formatModelOption(model) {
    const bits = [];
    if (isBrowserModel(model)) {
        bits.push(model.cost || 'Free');
        if (model.download_mb) bits.push(`~${(model.download_mb / 1000).toFixed(1)} GB download`);
        if (localModelBlockReason()) {
            if (deviceCapabilities && deviceCapabilities.mobile) bits.push('desktop only');
            else if (deviceCapabilities && deviceCapabilities.softwareRenderer) bits.push('software GPU only');
            else bits.push('WebGPU required');
        } else if (localModelLimitedReason()) {
            bits.push('slow on this device');
        }
    } else {
        bits.push(model.cost || 'Server');
        if (model.location === 'server' && model.provider === 'local') bits.push('local server');
        if (model.using_user_key) bits.push('your key');
        if (model.available === false) bits.push('rate-limited');
    }
    return `${model.label} — ${bits.join(' · ')}`;
}

function buildModelDetail(model) {
    if (isBrowserModel(model)) {
        const gb = ((model.vram_mb || 0) / 1024).toFixed(1);
        const download = ((model.download_mb || 0) / 1000).toFixed(1);
        const description = String(model.description || '').trim();
        const prose = description && !/[.!?]$/.test(description) ? `${description}.` : description;
        return `${model.provider_label} · ${model.cost} · private, runs in this browser. ${prose} Needs about ${gb} GB GPU memory (WebGPU) and a one-time ~${download} GB download cached in your browser.`.trim();
    }
    const hosting = model.provider === 'local' ? 'self-hosted on this server' : 'hosted on our server';
    const bits = [
        model.using_user_key
            ? `${model.provider_label} · ${model.cost} · uses your own API key (stored in this browser, expires after 24h)`
            : `${model.provider_label} · ${model.cost} · ${hosting}`,
    ];
    if (model.description) {
        const description = String(model.description).trim();
        bits.push(/[.!?]$/.test(description) ? description : `${description}.`);
    }
    if (model.context_window) bits.push(`${model.context_window.toLocaleString()}-token context.`);
    return bits.join(' ');
}

function populateModelSelects() {
    if (!modelCatalog) return;
    const server = (modelCatalog.models || []).filter((m) => !isBrowserModel(m));
    const browser = (modelCatalog.models || []).filter((m) => isBrowserModel(m));
    const blockedLocal = Boolean(localModelBlockReason());
    let html = '';
    if (server.length) {
        html += `<optgroup label="Hosted (works on phones and low-CPU devices)">${server.map((m) =>
            `<option value="${escapeHtml(m.id)}">${escapeHtml(formatModelOption(m))}</option>`
        ).join('')}</optgroup>`;
    }
    if (browser.length) {
        const groupLabel = blockedLocal
            ? 'Browser-local — requires a desktop with WebGPU'
            : 'On your laptop — open source, private, free';
        html += `<optgroup label="${groupLabel}">${browser.map((m) => {
            const disabled = blockedLocal && server.length ? ' disabled' : '';
            return `<option value="${escapeHtml(m.id)}"${disabled}>${escapeHtml(formatModelOption(m))}</option>`;
        }).join('')}</optgroup>`;
    }
    modelSelects.forEach((select) => {
        select.innerHTML = html || '<option value="">Server default model</option>';
        if (selectedModelId) select.value = selectedModelId;
    });
}

function updateModelUI() {
    const model = getSelectedModel();
    modelSelects.forEach((select) => {
        if (model && select.value !== model.id) select.value = model.id;
    });

    document.querySelectorAll('.model-detail').forEach((el) => {
        el.textContent = model
            ? buildModelDetail(model)
            : 'Could not load the model list. The server default model will be used.';
    });

    const badge = document.querySelector('.model-location-badge');
    if (badge) {
        if (!model) {
            badge.classList.add('hidden');
        } else {
            badge.classList.remove('hidden');
            badge.textContent = isBrowserModel(model) ? 'On your laptop' : 'Server';
            badge.className = `model-location-badge shrink-0 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider ${isBrowserModel(model) ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-600'}`;
        }
    }

    let statusText = '';
    if (model) {
        if (isBrowserModel(model)) {
            statusText = localModelBlockReason() || localModelLimitedReason() || '';
        } else if (model.status && model.status !== 'ready') {
            statusText = model.status_reason || 'This server model is rate-limited and cooling down. Pick another model, wait a few minutes, or use a local model.';
        }
    }
    document.querySelectorAll('.model-status').forEach((el) => {
        if (!statusText) {
            el.textContent = '';
            el.className = 'model-status hidden';
        } else {
            el.textContent = statusText;
            el.className = 'model-status mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-900';
        }
    });

    updateDeviceNotes();
}

function selectModelById(nextId) {
    if (!nextId || nextId === selectedModelId) return;
    const nextModel = ((modelCatalog && modelCatalog.models) || []).find((m) => m.id === nextId);
    const blockReason = nextModel && isBrowserModel(nextModel) ? localModelBlockReason() : '';
    if (blockReason) {
        showToast(blockReason, 'warning', 9000);
        updateModelUI();
        return;
    }
    selectedModelId = nextId;
    cachedLocalJd = null;
    safeStorageSet(MODEL_STORAGE_KEY, selectedModelId);
    updateModelUI();
}

modelSelects.forEach((select) => {
    select.addEventListener('change', () => selectModelById(select.value));
});

function ensureDeviceCapabilities() {
    if (deviceCapabilities) return Promise.resolve(deviceCapabilities);
    if (deviceCapabilityPromise) return deviceCapabilityPromise;
    if (!window.ResumeAILocal || typeof window.ResumeAILocal.detectDeviceCapabilities !== 'function') {
        deviceCapabilities = fallbackCapabilities();
        return Promise.resolve(deviceCapabilities);
    }
    deviceCapabilityPromise = (async () => {
        try {
            deviceCapabilities = await window.ResumeAILocal.detectDeviceCapabilities();
        } catch (err) {
            console.warn('Device capability check failed:', err);
            deviceCapabilities = fallbackCapabilities();
        }
        deviceCapabilityPromise = null;
        if (modelCatalog) {
            applyCapabilitySelection();
            populateModelSelects();
        }
        updateModelUI();
        return deviceCapabilities;
    })();
    return deviceCapabilityPromise;
}

async function initModelSelector() {
    initToast();
    initByokUI();
    updateDeviceNotes();
    try {
        await refreshModelCatalog();
        scheduleByokExpiry();
    } catch (err) {
        modelSelects.forEach((select) => {
            select.innerHTML = '<option value="">Server default model</option>';
            select.disabled = false;
        });
        document.querySelectorAll('.model-detail').forEach((el) => {
            el.textContent = 'Could not load the model list. The server default model will be used.';
        });
        console.warn('Model catalog failed to load:', err);
    }
    try {
        await ensureDeviceCapabilities();
        applyCapabilitySelection();
        if (modelCatalog) populateModelSelects();
        updateModelUI();
    } catch (err) {
        console.warn('Device capability check failed:', err);
    }
}

function ensureLocalRuntime() {
    if (!window.ResumeAILocal) {
        throw new Error('The local AI runtime failed to load. Refresh the page or choose a server model.');
    }
    const targetUrl = (modelCatalog && modelCatalog.webllm_url) || '';
    if (!localLLM) {
        localLLM = new window.ResumeAILocal.LocalLLM(targetUrl);
    } else if (targetUrl) {
        localLLM.webllmUrl = targetUrl;
    }
    return localLLM;
}

async function runLocalPrompt(spec, options = {}) {
    const model = getSelectedModel();
    if (!isBrowserModel(model)) throw new Error('No browser-local model is selected.');
    const start = typeof options.start === 'number' ? options.start : 20;
    const end = typeof options.end === 'number' ? options.end : 70;
    const stage = options.stage || 'Running local AI';

    if (loadingTitle) loadingTitle.textContent = `${stage} (local model)`;
    if (loadingDesc) loadingDesc.textContent = `Preparing ${model.label} on your laptop...`;
    setLoadingProgress(start);

    const caps = await ensureDeviceCapabilities();
    const blockReason = localModelBlockReason(caps);
    if (blockReason) {
        throw new Error(blockReason);
    }
    if (!model.model) {
        throw new Error('This browser-local model is missing its runtime model id. Pick another model.');
    }

    const promptRes = await fetch('/api/ai/prompts', withAICredentials({
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...spec, model_id: model.id, compact: true }),
    }));
    if (!promptRes.ok) throw new Error(await readErrorMessage(promptRes));
    const prompt = await promptRes.json();

    const local = ensureLocalRuntime();
    const progressForModelLoad = (label) => (info) => {
        const pct = Math.max(0, Math.min(1, Number(info && info.progress) || 0));
        setLoadingProgress(start + (end - start) * 0.65 * pct);
        if (loadingDesc) {
            const detail = info && info.text ? ` — ${info.text}` : '';
            loadingDesc.textContent = `${label} ${model.label} (${Math.round(pct * 100)}%)${detail}`;
        }
    };
    if (!local.isLoaded(model.model)) {
        const downloadGb = ((model.download_mb || 0) / 1000).toFixed(1);
        if (loadingDesc) loadingDesc.textContent = `Preparing ${model.label} (~${downloadGb} GB download once; cached in this browser afterwards)...`;
        await local.ensureModel(model.model, progressForModelLoad('Downloading'));
        if (!local.isLoaded(model.model)) {
            throw new Error('The local model did not stay loaded on this device. It may have run out of GPU memory — pick Qwen2.5 1.5B or a hosted model.');
        }
        if (loadingDesc) loadingDesc.textContent = `Running ${model.label} on your laptop...`;
        setLoadingProgress(start + (end - start) * 0.7);
    } else if (loadingDesc) {
        loadingDesc.textContent = `Running ${model.label} on your laptop...`;
    }

    if (loadingTitle) loadingTitle.textContent = `${stage} (local model)`;
    try {
        return await local.chatJson({
            modelId: model.model,
            contextWindow: model.context_window || 4096,
            systemPrompt: prompt.system_prompt,
            userPrompt: prompt.user_prompt,
            temperature: prompt.temperature,
            maxTokens: prompt.max_tokens,
            onModelProgress: progressForModelLoad('Reloading'),
            onToken: (text, chunks) => {
                if (loadingDesc) {
                    loadingDesc.textContent = `Running ${model.label} on your laptop... (${chunks} tokens)`;
                }
                const creep = Math.min(0.95, 0.72 + (Number(chunks) || 0) / 500);
                setLoadingProgress(start + (end - start) * creep);
            },
        });
    } catch (err) {
        throw err instanceof Error ? err : new Error(String(err));
    } finally {
        setLoadingProgress(end);
    }
}

async function getLocalJdAnalysis(jdText, start = 25, end = 60) {
    const model = getSelectedModel();
    if (!isBrowserModel(model)) return null;
    const key = `${model.id}::${jdText}`;
    if (cachedLocalJd && cachedLocalJd.key === key) {
        setLoadingProgress(end);
        return cachedLocalJd.value;
    }
    const raw = await runLocalPrompt(
        { kind: 'jd', job_description: jdText },
        { start, end: Math.max(start + 5, end - 8), stage: 'Analyzing job description locally' }
    );
    if (loadingDesc) loadingDesc.textContent = 'Checking the job analysis...';
    setLoadingProgress(Math.max(start, end - 4));
    const res = await fetch('/api/resume/parse-jd', withAICredentials({
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ llm_output: raw }),
    }));
    if (!res.ok) throw new Error(await readErrorMessage(res));
    const data = await res.json();
    cachedLocalJd = { key, value: data.jd_analysis };
    return data.jd_analysis;
}

async function acquireRawResumeText() {
    const formData = new FormData();
    const pastedText = resumeTextInput ? resumeTextInput.value.trim() : '';
    if (resumeInputMode === 'paste') {
        if (pastedText.length < 50) throw new Error('Please paste at least a few lines of your resume.');
        formData.append('text', pastedText);
    } else {
        const file = fileInput.files[0];
        if (!file) throw new Error('Please choose a resume file first.');
        formData.append('file', file);
    }
    formData.append('text_only', 'true');
    const response = await fetch('/api/resume/upload', withAICredentials({ method: 'POST', body: formData }));
    if (!response.ok) throw new Error(await readErrorMessage(response));
    const data = await response.json();
    const rawText = (data.raw_text || '').trim();
    if (rawText.length < 20) {
        throw new Error('Could not read enough text from this file. Try a text-based PDF, DOCX, or paste the resume text.');
    }
    return rawText;
}

function base64ToBytes(base64Data) {
    const byteCharacters = atob(base64Data);
    const byteNumbers = new Uint8Array(byteCharacters.length);
    for (let i = 0; i < byteCharacters.length; i++) {
        byteNumbers[i] = byteCharacters.charCodeAt(i);
    }
    return byteNumbers;
}

async function readErrorMessage(response) {
    try {
        const text = await response.text();
        try {
            const parsed = JSON.parse(text);
            if (parsed && parsed.detail) return String(parsed.detail);
        } catch { /* not JSON */ }
        return text || `Request failed with status ${response.status}`;
    } catch {
        return `Request failed with status ${response.status}`;
    }
}

// --- Sidebar Routing ---
function switchView(targetViewId) {
    pageViews.forEach(view => view.classList.add('hidden'));
    const target = document.getElementById(targetViewId);
    if (target) target.classList.remove('hidden');

    navBtns.forEach(btn => {
        btn.classList.remove('bg-slate-100', 'text-slate-900');
        btn.classList.add('text-slate-600');
    });

    const activeBtn = document.querySelector(`[id="nav-${targetViewId.split('-')[1]}"]`);
    if (activeBtn) {
        activeBtn.classList.remove('text-slate-600');
        activeBtn.classList.add('bg-slate-100', 'text-slate-900');
    }

    if (targetViewId === 'view-applications-container') renderApplicationsHistory();
    if (targetViewId === 'view-master-container') renderMasterResume();
    closeMobileSidebar();
}

function closeMobileSidebar() {
    const sidebar = document.getElementById('sidebar');
    if (sidebar && window.innerWidth < 768) {
        sidebar.classList.add('-translate-x-full');
    }
}

document.getElementById('nav-wizard').addEventListener('click', (e) => { e.preventDefault(); switchView('view-wizard-container'); });
document.getElementById('nav-applications').addEventListener('click', (e) => { e.preventDefault(); switchView('view-applications-container'); });
document.getElementById('nav-match').addEventListener('click', (e) => { e.preventDefault(); switchView('view-match-container'); });

// The mobile menu button is wired in ui.html so it toggles once (the inline
// handler also closes the sidebar when tapping outside or picking a link).

// --- Wizard Navigation ---
function updateView() {
    stepViews.forEach((view, index) => {
        if (index + 1 === currentStep) view.classList.remove('hidden');
        else view.classList.add('hidden');
    });

    if (currentStep === 5) progressContainer.classList.add('hidden');
    else progressContainer.classList.remove('hidden');

    progressBar.style.width = `${((currentStep - 1) / 4) * 100}%`;
    stepLabels.forEach((label) => {
        if (currentStep >= parseInt(label.getAttribute('data-step'))) {
            label.classList.add('text-slate-900');
            label.classList.remove('text-slate-400');
        } else {
            label.classList.add('text-slate-400');
            label.classList.remove('text-slate-900');
        }
    });
    refreshIcons();
}

document.querySelectorAll('.btn-back').forEach(btn => {
    btn.addEventListener('click', () => { currentStep = Math.max(1, currentStep - 1); updateView(); });
});

document.querySelectorAll('.btn-start-over').forEach(btn => {
    btn.addEventListener('click', () => {
        currentStep = 1;
        globalResumeData = null;
        generatedPdfBase64 = null;
        generatedDocxBase64 = null;
        generatedCandidateName = '';
        generatedCoverLetterText = '';
        generatedCoverLetterPdfBase64 = null;
        if (includeCoverLetterInput) includeCoverLetterInput.checked = false;
        if (btnDownloadDocx) btnDownloadDocx.classList.add('hidden');
        ['ats-preflight', 'cover-letter-panel', 'usage-panel'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) {
                el.classList.add('hidden');
                el.innerHTML = '';
            }
        });
        fileInput.value = '';
        jdInput.value = '';
        if (resumeTextInput) resumeTextInput.value = '';
        if (resumeCharCount) resumeCharCount.textContent = '0 chars';
        if (userContextInput) userContextInput.value = '';
        document.getElementById('char-count').textContent = '0 chars';
        resetFileDisplay();
        clearPdfPreview();
        const verification = document.getElementById('review-verification');
        if (verification) {
            verification.classList.add('hidden');
            verification.innerHTML = '';
        }
        btnNext1.disabled = true;
        btnNext1.classList.add('opacity-50', 'cursor-not-allowed');
        btnNext2.disabled = true;
        btnNext2.classList.add('opacity-50', 'cursor-not-allowed');
        resumeInputMode = 'file';
        setUploadTab('file');
        renderSavedResumeNote();
        updateView();
    });
});

// --- Step 1: Resume input (file, paste text, or saved browser copy) ---
function setStep1Ready(ready) {
    btnNext1.disabled = !ready;
    btnNext1.classList.toggle('opacity-50', !ready);
    btnNext1.classList.toggle('cursor-not-allowed', !ready);
}

function resetFileDisplay() {
    if (uploadPrompt) uploadPrompt.classList.remove('hidden');
    if (fileDisplay) {
        fileDisplay.classList.add('hidden');
        fileDisplay.classList.remove('flex');
    }
}

function showFileDisplay(file) {
    document.getElementById('file-name').textContent = file.name;
    document.getElementById('file-size').textContent = (file.size / 1024 / 1024).toFixed(2) + ' MB';
    if (uploadPrompt) uploadPrompt.classList.add('hidden');
    if (fileDisplay) {
        fileDisplay.classList.remove('hidden');
        fileDisplay.classList.add('flex');
    }
}

function setUploadTab(tab) {
    const uploadPanel = document.getElementById('upload-panel');
    const pastePanel = document.getElementById('paste-panel');
    const tabUpload = document.getElementById('tab-upload');
    const tabPaste = document.getElementById('tab-paste');

    const fileActiveClasses = ['bg-white', 'text-slate-900', 'shadow-sm'];
    const fileIdleClasses = ['text-slate-600', 'hover:text-slate-900'];
    const pasteActiveClasses = ['bg-white', 'text-slate-900', 'shadow-sm'];
    const pasteIdleClasses = ['text-slate-600', 'hover:text-slate-900'];

    if (tab === 'paste') {
        uploadPanel?.classList.add('hidden');
        pastePanel?.classList.remove('hidden');
        tabUpload?.classList.remove(...fileActiveClasses);
        tabUpload?.classList.add(...fileIdleClasses);
        tabPaste?.classList.remove(...pasteIdleClasses);
        tabPaste?.classList.add(...pasteActiveClasses);
        resumeInputMode = 'paste';
        setStep1Ready((resumeTextInput?.value.trim().length || 0) >= 50);
    } else {
        uploadPanel?.classList.remove('hidden');
        pastePanel?.classList.add('hidden');
        tabPaste?.classList.remove(...pasteActiveClasses);
        tabPaste?.classList.add(...pasteIdleClasses);
        tabUpload?.classList.remove(...fileIdleClasses);
        tabUpload?.classList.add(...fileActiveClasses);
        resumeInputMode = 'file';
        setStep1Ready(Boolean(fileInput.files[0]));
    }
}

document.getElementById('tab-upload')?.addEventListener('click', () => setUploadTab('file'));
document.getElementById('tab-paste')?.addEventListener('click', () => setUploadTab('paste'));

function acceptResumeFile(file) {
    if (!file) return;
    const name = (file.name || '').toLowerCase();
    const allowed = ['.pdf', '.docx', '.txt', '.md'];
    if (!allowed.some(ext => name.endsWith(ext))) {
        showToast('Please choose a PDF, DOCX, or TXT file.', 'warning');
        return;
    }
    if (file.size > 5 * 1024 * 1024) {
        showToast('That file is larger than 5MB. Please choose a smaller file.', 'warning');
        return;
    }

    showFileDisplay(file);
    globalResumeData = null; // require a fresh parse for the new file
    resumeInputMode = 'file';
    setStep1Ready(true);
}

fileInput.addEventListener('change', (e) => {
    acceptResumeFile(e.target.files[0]);
});

// Clicking anywhere in the dropzone opens the picker, except on controls.
dropzone?.addEventListener('click', (e) => {
    if (e.target.closest('label, button, input')) return;
    fileInput.click();
});

document.getElementById('btn-remove-file')?.addEventListener('click', (e) => {
    e.stopPropagation();
    fileInput.value = '';
    globalResumeData = null;
    resetFileDisplay();
    setStep1Ready((resumeTextInput?.value.trim().length || 0) >= 50 && resumeInputMode === 'paste');
});

['dragenter', 'dragover'].forEach(eventName => {
    dropzone?.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropzone.classList.add('border-indigo-500', 'bg-indigo-50');
    });
});

['dragleave', 'drop'].forEach(eventName => {
    dropzone?.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropzone.classList.remove('border-indigo-500', 'bg-indigo-50');
    });
});

dropzone?.addEventListener('drop', (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    try {
        const transfer = new DataTransfer();
        transfer.items.add(file);
        fileInput.files = transfer.files;
    } catch { /* older browsers: fall back to direct handling */ }
    acceptResumeFile(file);
});

resumeTextInput?.addEventListener('input', () => {
    const text = resumeTextInput.value;
    if (resumeCharCount) resumeCharCount.textContent = `${text.length.toLocaleString()} chars`;
    if (resumeInputMode === 'paste') {
        if (text.trim()) globalResumeData = null;
        setStep1Ready(text.trim().length >= 50);
    }
});

// --- Saved master resume (browser-only convenience) ---
function readSavedResume() {
    const raw = safeStorageGet(SAVED_RESUME_KEY);
    if (!raw) return null;
    try {
        const parsed = JSON.parse(raw);
        if (!parsed || !parsed.resume || !parsed.resume.name) return null;
        return parsed;
    } catch {
        return null;
    }
}

function saveSavedResume(resume) {
    if (!resume) return;
    safeStorageSet(SAVED_RESUME_KEY, JSON.stringify({
        savedAt: Date.now(),
        name: resume.name || 'Resume',
        resume
    }));
}

function renderSavedResumeNote() {
    if (!savedResumeNote) return;
    const saved = readSavedResume();
    if (!saved) {
        savedResumeNote.classList.add('hidden');
        savedResumeNote.classList.remove('flex');
        return;
    }
    const nameEl = document.getElementById('saved-resume-name');
    if (nameEl) nameEl.textContent = saved.name || 'Saved resume';
    savedResumeNote.classList.remove('hidden');
    savedResumeNote.classList.add('flex');
}

document.getElementById('btn-use-saved')?.addEventListener('click', () => {
    const saved = readSavedResume();
    if (!saved) {
        renderSavedResumeNote();
        return;
    }
    globalResumeData = saved.resume;
    resumeInputMode = 'saved';
    setStep1Ready(true);
    const title = document.getElementById('review-job-title');
    if (title) title.textContent = '';
    hideLoading();
});

document.getElementById('btn-forget-saved')?.addEventListener('click', () => {
    try { localStorage.removeItem(SAVED_RESUME_KEY); } catch { /* ignore */ }
    if (resumeInputMode === 'saved') {
        globalResumeData = null;
        resumeInputMode = 'file';
        setStep1Ready(Boolean(fileInput.files[0]));
    }
    renderSavedResumeNote();
});

btnNext1.addEventListener('click', async () => {
    // Reuse a resume already loaded (saved browser copy) without re-uploading.
    if (resumeInputMode === 'saved' && globalResumeData) {
        currentStep = 2;
        updateView();
        return;
    }

    const pastedText = resumeTextInput ? resumeTextInput.value.trim() : '';
    if (resumeInputMode === 'paste') {
        if (pastedText.length < 50) {
            showToast('Please paste at least a few lines of your resume.', 'warning');
            return;
        }
    } else if (!fileInput.files[0]) {
        showToast('Please choose a resume file first.', 'warning');
        return;
    }

    const selectedModel = getSelectedModel();
    const useLocal = isBrowserModel(selectedModel);

    showLoading(
        'Extracting Resume...',
        useLocal ? `Preparing ${selectedModel.label} on your laptop...` : 'Parsing your master resume data.',
        12
    );

    try {
        let data;
        if (useLocal) {
            const rawText = await acquireRawResumeText();
            const extracted = await runLocalPrompt(
                { kind: 'extract', raw_text: rawText },
                { start: 15, end: 75, stage: 'Extracting resume locally' }
            );
            if (loadingDesc) loadingDesc.textContent = 'Validating extracted resume data...';
            if (loadingTitle) loadingTitle.textContent = 'Extracting Resume...';
            setLoadingProgress(85);
            const parseRes = await fetch('/api/resume/parse-result', withAICredentials({
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ raw_text: rawText, llm_output: extracted }),
            }));
            if (!parseRes.ok) throw new Error(await readErrorMessage(parseRes));
            data = await parseRes.json();
        } else {
            const formData = new FormData();
            if (resumeInputMode === 'paste') {
                formData.append('text', pastedText);
            } else {
                formData.append('file', fileInput.files[0]);
            }
            if (selectedModelId) formData.append('model_id', selectedModelId);
            const response = await fetch('/api/resume/upload', withAICredentials({ method: 'POST', body: formData }));
            if (!response.ok) throw new Error(await readErrorMessage(response));
            data = await response.json();
        }
        globalResumeData = data.resume_data;
        if (!globalResumeData) throw new Error('The resume could not be parsed. Please try again.');
        resumeInputMode = 'saved';
        saveSavedResume(globalResumeData);
        renderSavedResumeNote();
        currentStep = 2;
        updateView();
    } catch (error) {
        showToast(errorMessage(error, 'Could not process your resume. Please try again.'), 'error');
    } finally {
        hideLoading();
    }
});

// --- Step 2: JD ---
jdInput.addEventListener('input', (e) => {
    const len = e.target.value.length;
    document.getElementById('char-count').textContent = `${len} chars`;
    btnNext2.disabled = len < 50;
    btnNext2.classList.toggle('opacity-50', len < 50);
    btnNext2.classList.toggle('cursor-not-allowed', len < 50);
});

btnNext2.addEventListener('click', () => {
    currentStep = 3;
    updateView();
    loadClarifyingQuestions();
});

async function loadClarifyingQuestions() {
    if (!globalResumeData) {
        showToast('Please load your resume first.', 'warning');
        currentStep = 1;
        updateView();
        return;
    }

    if (clarifyingQuestionsStep) {
        clarifyingQuestionsStep.innerHTML = '<p class="text-sm text-slate-500">Finding missing proof before tailoring...</p>';
    }

    showLoading('Gathering Evidence Checks...', 'Finding missing proof before tailoring.', 30);

    try {
        const selectedModel = getSelectedModel();
        const useLocal = isBrowserModel(selectedModel);
        const payload = {
            resume_data: globalResumeData,
            job_description: jdInput.value,
            template_id: selectedTemplateId
        };
        if (useLocal) {
            if (loadingTitle) loadingTitle.textContent = 'Gathering Evidence Checks...';
            payload.jd_analysis = await getLocalJdAnalysis(jdInput.value, 30, 62);
            if (loadingDesc) loadingDesc.textContent = 'Matching your skills against the job description...';
            setLoadingProgress(72);
        } else if (selectedModelId) {
            payload.model_id = selectedModelId;
        }
        const response = await fetch('/api/resume/questions', withAICredentials({
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        }));
        if (!response.ok) throw new Error(await readErrorMessage(response));
        const data = await response.json();
        const questions = data.clarifying_questions || [];
        if (clarifyingQuestionsStep) {
            clarifyingQuestionsStep.innerHTML = questions.length
                ? questions.map(q => `
                    <div class="border border-amber-200 bg-amber-50 rounded-lg p-3 text-sm text-amber-900">${escapeHtml(q)}</div>
                `).join('')
                : '<p class="text-sm text-slate-500">No clarification questions were needed.</p>';
        }
        renderSkillGaps(data.skill_gaps || []);
        renderProjectLinkInputs();
        updateView();
    } catch (error) {
        showToast(errorMessage(error, 'Could not load clarification questions. Please try again.'), 'error');
        if (clarifyingQuestionsStep) {
            clarifyingQuestionsStep.innerHTML = '<p class="text-sm text-red-600">Could not load questions. You can still continue or go back and try again.</p>';
        }
        renderSkillGaps([]);
    } finally {
        hideLoading();
    }
}

function renderSkillGaps(gaps) {
    if (!skillGapsWrapper || !skillGapsStep) return;

    const unique = [...new Set((gaps || []).filter(Boolean))];
    if (!unique.length) {
        skillGapsWrapper.classList.add('hidden');
        skillGapsStep.innerHTML = '';
        return;
    }

    skillGapsWrapper.classList.remove('hidden');
    skillGapsStep.innerHTML = unique.map((skill, idx) => `
        <label class="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 cursor-pointer hover:border-slate-300 transition-colors">
            <input type="checkbox" class="skill-gap-checkbox mt-0.5 h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-900" value="${escapeHtml(skill)}" id="skill-gap-${idx}">
            <span>
                <span class="block text-sm font-medium text-slate-900">${escapeHtml(skill)}</span>
                <span class="block text-xs text-slate-500 mt-0.5">I have real experience with this</span>
            </span>
        </label>
    `).join('');
}

function collectConfirmedSkills() {
    return Array.from(document.querySelectorAll('.skill-gap-checkbox:checked'))
        .map(input => input.value)
        .filter(Boolean);
}

function renderProjectLinkInputs() {
    projectLinkInputs = [];
    if (!projectLinksStep) return;

    const projects = globalResumeData?.key_projects || [];
    if (projects.length === 0) {
        projectLinksStep.innerHTML = '<p class="text-sm text-slate-500">No projects were extracted from the resume.</p>';
        return;
    }

    projectLinksStep.innerHTML = projects.map((proj, idx) => `
        <div class="border border-slate-200 rounded-xl p-4 bg-slate-50">
            <div class="flex items-start justify-between gap-3 mb-3">
                <div>
                    <p class="font-semibold text-slate-900">${escapeHtml(proj.name)}</p>
                    <p class="text-xs text-slate-500">${escapeHtml(proj.tech_stack || '')}</p>
                </div>
            </div>
            <label class="block text-xs font-medium text-slate-600 mb-1" for="project-link-${idx}">Project link or deployed URL</label>
            <input data-project-id="${escapeHtml(proj.project_id || '')}" id="project-link-${idx}" type="url" value="${escapeHtml(proj.link || '')}" placeholder="https://github.com/..." class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 bg-white" />
        </div>
    `).join('');
}

function collectProjectLinkMappings() {
    const mappings = {};
    const projects = globalResumeData?.key_projects || [];
    projects.forEach((proj, idx) => {
        const input = document.getElementById(`project-link-${idx}`);
        const value = input ? input.value.trim() : '';
        const key = proj.project_id || proj.name;
        if (value && key) mappings[key] = value;
    });
    return mappings;
}

// --- Step 3/4: Templates ---
function renderTemplates() {
    templateGrid.innerHTML = TEMPLATES.map(tmpl => `
        <div onclick="selectTemplate('${tmpl.id}')" class="flex flex-col rounded-xl border-2 cursor-pointer overflow-hidden transition-all duration-200 ${selectedTemplateId === tmpl.id ? 'border-slate-900 ring-2 ring-slate-900/10' : 'border-slate-200 hover:border-slate-300'}">
            <div class="relative h-28 ${tmpl.color} flex-shrink-0 overflow-hidden">
                <div class="absolute inset-0 flex flex-col p-3">
                    <div class="w-1/2 h-2 rounded mb-1" style="background:${tmpl.accent};opacity:0.8"></div>
                    <div class="w-1/3 h-1.5 bg-slate-300 rounded mb-2"></div>
                    <div class="w-full h-0.5 rounded mb-2" style="background:${tmpl.accent};opacity:0.4"></div>
                    <div class="w-1/4 h-1.5 rounded mb-1" style="background:${tmpl.accent};opacity:0.6"></div>
                    <div class="w-full h-1 bg-slate-200 rounded mb-1"></div>
                    <div class="w-full h-1 bg-slate-200 rounded mb-1"></div>
                    <div class="w-4/5 h-1 bg-slate-200 rounded"></div>
                </div>
                <button
                    onclick="event.stopPropagation(); openTemplatePreview('${tmpl.id}', '${escapeHtml(tmpl.name)}')"
                    class="absolute top-1.5 right-1.5 z-10 flex items-center gap-1 bg-white/90 hover:bg-white text-slate-700 hover:text-slate-900 text-[9px] font-semibold px-2 py-1 rounded-md shadow-sm border border-slate-200 transition-all duration-150"
                    title="Preview ${escapeHtml(tmpl.name)}"
                >
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                        <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                    Preview
                </button>
            </div>
            <div class="p-3 bg-white border-t border-slate-100 flex-grow min-h-[60px]">
                <h3 class="font-bold text-xs sm:text-sm text-slate-900 leading-tight">${escapeHtml(tmpl.name)}</h3>
                <p class="text-[9px] sm:text-[10px] text-slate-500 uppercase tracking-wider mt-1">${escapeHtml(tmpl.type)}</p>
            </div>
        </div>
    `).join('');
}

// --- Template Preview Modal ---
window.openTemplatePreview = function(id, name) {
    let modal = document.getElementById('template-preview-modal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'template-preview-modal';
        modal.className = 'fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 md:p-8';
        modal.innerHTML = `
            <div class="bg-white rounded-2xl shadow-2xl w-full max-w-4xl max-h-[92vh] flex flex-col overflow-hidden">
                <div class="flex items-center justify-between px-6 py-4 border-b border-slate-200 flex-shrink-0">
                    <div>
                        <h3 id="preview-modal-title" class="font-bold text-slate-900 text-base"></h3>
                        <p class="text-xs text-slate-500 mt-0.5">Sample preview — your actual resume will use your data</p>
                    </div>
                    <div class="flex items-center gap-2">
                        <button id="preview-use-btn" class="text-xs font-semibold bg-slate-900 text-white px-4 py-1.5 rounded-lg hover:bg-slate-700 transition-colors">Use this template</button>
                        <button onclick="document.getElementById('template-preview-modal').remove()" class="text-slate-400 hover:text-slate-700 p-1 rounded-lg hover:bg-slate-100 transition-colors">
                            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/></svg>
                        </button>
                    </div>
                </div>
                <div class="overflow-auto flex-1 bg-slate-100 p-6">
                    <div class="bg-white rounded-xl shadow overflow-hidden" style="margin:0 auto;">
                        <iframe id="preview-iframe" class="w-full block" style="height:800px;border:none;" src=""></iframe>
                    </div>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
        modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
    }
    document.getElementById('preview-modal-title').textContent = name + ' — Preview';
    document.getElementById('preview-iframe').src = '/api/templates/' + encodeURIComponent(id) + '/preview';
    document.getElementById('preview-use-btn').onclick = () => {
        selectTemplate(id);
        modal.remove();
    };
};

window.selectTemplate = function(id) {
    selectedTemplateId = id;
    renderTemplates();
};

btnNext3.addEventListener('click', () => {
    currentStep = 4;
    renderTemplates();
    updateView();
});

// --- Step 5: Generate with live progress ---
async function postGenerate(payload) {
    const response = await fetch('/api/resume/generate', withAICredentials({
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    }));
    if (!response.ok) throw new Error(await readErrorMessage(response));
    return response.json();
}

async function generateWithProgress(payload, options = {}) {
    if (!window.fetch || !window.ReadableStream || !window.TextDecoder) {
        return postGenerate(payload);
    }
    const floor = Math.max(0, Math.min(95, Number(options.progressFloor) || 0));

    let response;
    try {
        response = await fetch('/api/resume/generate/stream', withAICredentials({
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        }));
    } catch (err) {
        return postGenerate(payload);
    }

    if (!response.ok || !response.body) {
        if (!response.ok) throw new Error(await readErrorMessage(response));
        return postGenerate(payload);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let result = null;

    try {
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');

            let boundary = buffer.indexOf('\n\n');
            while (boundary !== -1) {
                const rawEvent = buffer.slice(0, boundary);
                buffer = buffer.slice(boundary + 2);
                boundary = buffer.indexOf('\n\n');

                let eventName = 'message';
                let data = '';
                rawEvent.split('\n').forEach((line) => {
                    if (line.startsWith('event:')) eventName = line.slice(6).trim();
                    else if (line.startsWith('data:')) data += line.slice(5).trim();
                });
                if (!data) continue;

                let parsed;
                try {
                    parsed = JSON.parse(data);
                } catch {
                    continue;
                }

                if (eventName === 'status') {
                    if (parsed.message) loadingDesc.textContent = parsed.message;
                    if (parsed.progress) {
                        const shown = floor > 0
                            ? floor + (Number(parsed.progress) / 100) * (100 - floor)
                            : parsed.progress;
                        setLoadingProgress(shown);
                    }
                } else if (eventName === 'result') {
                    result = parsed;
                } else if (eventName === 'error') {
                    throw new Error(parsed.message || 'Generation failed.');
                }
            }
        }
    } catch (err) {
        try { await reader.cancel(); } catch { /* ignore */ }
        throw err;
    }

    if (!result) throw new Error('Generation ended unexpectedly. Please try again.');
    return result;
}

btnNext4.addEventListener('click', async () => {
    if (!globalResumeData) {
        showToast('Please load your resume first.', 'warning');
        currentStep = 1;
        updateView();
        return;
    }

    const selectedModel = getSelectedModel();
    const useLocal = isBrowserModel(selectedModel);
    const includeCoverLetter = Boolean(includeCoverLetterInput && includeCoverLetterInput.checked);

    showLoading(
        'Analyzing & Generating...',
        useLocal
            ? `Preparing ${selectedModel.label} on your laptop...`
            : 'Tailoring your experience to the job description.',
        useLocal ? 6 : 10
    );

    try {
        const payload = {
            resume_data: globalResumeData,
            job_description: jdInput.value,
            template_id: selectedTemplateId,
            user_context: userContextInput ? userContextInput.value : '',
            confirmed_skills: collectConfirmedSkills(),
            project_link_mappings: collectProjectLinkMappings(),
            include_cover_letter: includeCoverLetter
        };
        if (selectedModelId) payload.model_id = selectedModelId;

        let progressFloor = 0;
        if (useLocal) {
            // 1) JD analysis on the laptop (reused from the questions step when possible)
            const jdAnalysis = await getLocalJdAnalysis(jdInput.value, 8, 30);
            payload.jd_analysis = jdAnalysis;

            // 2) Resume optimization on the laptop
            if (loadingTitle) loadingTitle.textContent = 'Tailoring your resume locally...';
            if (loadingDesc) loadingDesc.textContent = `Optimizing with ${selectedModel.label} on your laptop...`;
            setLoadingProgress(32);
            const optimizedResult = await runLocalPrompt({
                kind: 'optimize',
                resume_data: globalResumeData,
                jd_analysis: jdAnalysis,
                job_description: jdInput.value,
                user_context: payload.user_context,
                confirmed_skills: payload.confirmed_skills,
                model_id: selectedModel.id,
                compact: true,
            }, { start: 32, end: 68, stage: 'Optimizing resume locally' });
            payload.optimized_result = optimizedResult;

            // 3) Optional cover letter on the laptop
            if (includeCoverLetter) {
                try {
                    const letterResume = (optimizedResult && optimizedResult.resume) || globalResumeData;
                    const coverRaw = await runLocalPrompt({
                        kind: 'cover_letter',
                        resume_data: letterResume,
                        jd_analysis: jdAnalysis,
                        job_description: jdInput.value,
                        user_context: payload.user_context,
                        model_id: selectedModel.id,
                        compact: true,
                    }, { start: 68, end: 80, stage: 'Writing cover letter locally' });
                    const letterText = coverRaw && typeof coverRaw.cover_letter === 'string'
                        ? coverRaw.cover_letter.trim()
                        : '';
                    if (letterText) {
                        payload.cover_letter_text = letterText;
                    } else {
                        payload.include_cover_letter = false;
                    }
                } catch (coverError) {
                    console.warn('Local cover letter failed; generating the resume without it.', coverError);
                    payload.include_cover_letter = false;
                }
            }

            progressFloor = 80;
            if (loadingTitle) loadingTitle.textContent = 'Building your one-page resume...';
            if (loadingDesc) loadingDesc.textContent = 'Checking truthfulness, fitting one page, and rendering the PDF...';
            setLoadingProgress(progressFloor);
        }

        const data = await generateWithProgress(payload, { progressFloor });

        generatedPdfBase64 = data.pdf_base64;
        generatedCandidateName = data.optimized_resume?.name || globalResumeData?.name || 'Candidate';
        saveApplicationToHistory(data, generatedPdfBase64);

        currentStep = 5;
        renderReviewData(data);
        updateView();
    } catch (error) {
        showToast(errorMessage(error, 'Generation failed. Please try again.'), 'error');
    } finally {
        hideLoading();
    }
});

// --- Step 5: Review ---
function renderReviewData(data) {
    document.getElementById('review-score').textContent = data.evaluation.real_score;
    document.getElementById('original-score').textContent = data.evaluation.original_score || 0;

    const summary = data.optimized_resume?.profile_summary || '';
    document.getElementById('summary-display').textContent = summary;

    const jobTitleEl = document.getElementById('review-job-title');
    if (jobTitleEl) {
        const firstJdLine = (jdInput.value || '').split('\n').map(l => l.trim()).find(Boolean) || '';
        jobTitleEl.textContent = firstJdLine
            ? `Tailored for: ${firstJdLine.slice(0, 100)}`
            : 'Tailored for the job description you pasted';
    }

    // 1. Populate Fit Level Badge
    const fitBadge = document.getElementById('fit-level-display');
    const fitLevel = data.evaluation.keyword_analysis.fit_level || 'Calculated';
    fitBadge.textContent = fitLevel;
    fitBadge.classList.remove('hidden');

    if (data.evaluation.real_score >= 80) {
        fitBadge.className = 'bg-green-50 text-green-700 px-3 py-1 rounded-full font-bold text-xs border border-green-100';
    } else if (data.evaluation.real_score >= 60) {
        fitBadge.className = 'bg-yellow-50 text-yellow-700 px-3 py-1 rounded-full font-bold text-xs border border-yellow-100';
    } else {
        fitBadge.className = 'bg-red-50 text-red-700 px-3 py-1 rounded-full font-bold text-xs border border-red-100';
    }

    // 2. Render experience (escaped: resume content is untrusted)
    const experience = data.optimized_resume?.experience || [];
    document.getElementById('experience-container').innerHTML = experience.map(exp => `
        <div class="border-l-2 border-slate-200 pl-4 mb-4">
            <h5 class="font-semibold">${escapeHtml(exp.job_title)} <span class="text-sm font-normal text-slate-500">at ${escapeHtml(exp.company)}</span></h5>
            <ul class="list-disc pl-4 text-sm mt-2">${(exp.bullets || []).map(b => `<li>${escapeHtml(b)}</li>`).join('')}</ul>
        </div>
    `).join('');

    // 3. Render matched keywords (backend returns objects: {keyword, type})
    const matched = data.evaluation.keyword_analysis.matched_keywords || [];
    document.getElementById('skills-matched-container').innerHTML = matched.map(k => {
        const label = typeof k === 'string' ? k : (k.keyword || '');
        const type = typeof k === 'object' ? (k.type || '') : '';
        const tone = type === 'exact'
            ? 'bg-green-100 text-green-800 border-green-200'
            : 'bg-emerald-50 text-emerald-700 border-emerald-200';
        return `<span class="${tone} text-xs px-2 py-1 rounded border shadow-sm" title="${escapeHtml(type || 'match')}">${escapeHtml(label)}</span>`;
    }).join('');

    // 4. Render missing keywords
    const missing = data.evaluation.keyword_analysis.missing_keywords || [];
    const missingWrapper = document.getElementById('skills-missing-wrapper');
    if (missing.length > 0) {
        missingWrapper.classList.remove('hidden');
        document.getElementById('skills-missing-container').innerHTML = missing.map(k =>
            `<span class="bg-slate-50 text-slate-500 text-xs px-2 py-1 rounded border border-slate-200 line-through">${escapeHtml(typeof k === 'string' ? k : k.keyword)}</span>`
        ).join('');
    } else {
        missingWrapper.classList.add('hidden');
    }

    // 5. Verification notes: show anything the candidate should double-check
    const verification = document.getElementById('review-verification');
    if (verification) {
        const hal = data.evaluation.hallucination || {};
        const exp = data.evaluation.experience_analysis;
        const notes = [];

        if (hal.added_skills && hal.added_skills.length) {
            notes.push(`<strong>Skills to confirm:</strong> ${hal.added_skills.map(escapeHtml).join(', ')} — these were not found elsewhere in your evidence.`);
        }
        const omitted = data.omitted_skills || [];
        if (omitted.length) {
            notes.push(`<strong>Left out (no evidence):</strong> ${omitted.map(escapeHtml).join(', ')} — these job requirements were not added because your resume and notes do not show them. If you have real experience, add evidence in your notes and regenerate.`);
        }
        const unsupported = data.evaluation.unsupported_skills || [];
        if (unsupported.length) {
            const shown = unsupported.slice(0, 8).map(escapeHtml).join(', ');
            const more = unsupported.length > 8 ? ` and ${unsupported.length - 8} more` : '';
            notes.push(`<strong>Skills only listed:</strong> ${shown}${more} — add a bullet or project showing where you used each one.`);
        }
        const mentions = hal.unsupported_skill_mentions || [];
        if (mentions.length) {
            notes.push(`<strong>Unsupported mentions:</strong> ${mentions.map(escapeHtml).join(', ')} — the AI mentioned these job requirements in your resume text without evidence. Remove them unless you can defend them in an interview.`);
        }
        if (hal.added_metrics && hal.added_metrics.length) {
            notes.push(`<strong>Numbers to verify:</strong> ${hal.added_metrics.map(escapeHtml).join(', ')} — make sure you can defend each one in an interview.`);
        }
        const truthfulnessNotes = data.truthfulness_notes || [];
        truthfulnessNotes.forEach(note => {
            notes.push(`<strong>Truth check:</strong> ${escapeHtml(note)}`);
        });
        const layoutNotes = data.layout_notes || [];
        layoutNotes.forEach(note => {
            notes.push(`<strong>One-page fit:</strong> ${escapeHtml(note)}`);
        });
        if (exp && exp.required_years > 0) {
            notes.push(`<strong>Experience check:</strong> ${exp.candidate_years} years detected vs ${exp.required_years} required by the job description.`);
        }

        if (notes.length) {
            verification.innerHTML = `
                <p class="font-semibold mb-2 flex items-center"><i data-lucide="shield-alert" class="w-4 h-4 mr-1"></i> Review before sending</p>
                <ul class="space-y-1 list-disc pl-4">${notes.map(n => `<li>${n}</li>`).join('')}</ul>
            `;
            verification.classList.remove('hidden');
        } else {
            verification.innerHTML = '';
            verification.classList.add('hidden');
        }
    }

    generatedDocxBase64 = data.docx_base64 || null;
    if (btnDownloadDocx) btnDownloadDocx.classList.toggle('hidden', !generatedDocxBase64);
    renderCoverLetter(data);
    renderAtsPreflight(data.ats_preflight);
    renderUsage(data.usage);

    setPdfPreview(data.pdf_base64);
    refreshIcons();
}

function renderAtsPreflight(preflight) {
    const panel = document.getElementById('ats-preflight');
    if (!panel) return;
    if (!preflight || !Array.isArray(preflight.checks) || preflight.checks.length === 0) {
        panel.classList.add('hidden');
        panel.innerHTML = '';
        return;
    }

    const tone = {
        pass: 'border-green-200 bg-green-50 text-green-800',
        warn: 'border-amber-200 bg-amber-50 text-amber-900',
        fail: 'border-red-200 bg-red-50 text-red-800'
    };
    const icon = { pass: 'check-circle-2', warn: 'alert-triangle', fail: 'x-circle' };
    const panelTone = tone[preflight.status] || tone.warn;
    const rows = preflight.checks.map((check) => `
        <li class="flex items-start gap-2">
            <i data-lucide="${icon[check.status] || icon.warn}" class="w-3.5 h-3.5 mt-0.5 flex-shrink-0"></i>
            <span><strong>${escapeHtml(check.label)}</strong> — ${escapeHtml(check.detail || '')}</span>
        </li>
    `).join('');

    panel.className = `rounded-lg border p-4 text-xs ${panelTone}`;
    panel.innerHTML = `
        <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
            <p class="font-semibold flex items-center"><i data-lucide="scan-line" class="w-4 h-4 mr-1.5"></i> ATS preflight</p>
            <span class="font-bold">${Number(preflight.score) || 0}/100</span>
        </div>
        <p class="mb-2">${escapeHtml(preflight.summary || '')}</p>
        <ul class="space-y-1.5">${rows}</ul>
    `;
    panel.classList.remove('hidden');
}

function renderCoverLetter(data) {
    const panel = document.getElementById('cover-letter-panel');
    const textEl = document.getElementById('cover-letter-text');
    const errorEl = document.getElementById('cover-letter-error');
    const downloadBtn = document.getElementById('btn-download-cover-letter');
    const copyBtn = document.getElementById('btn-copy-cover-letter');
    if (!panel || !textEl || !errorEl) return;

    generatedCoverLetterText = data.cover_letter || '';
    generatedCoverLetterPdfBase64 = data.cover_letter_pdf_base64 || null;

    if (!generatedCoverLetterText && !data.cover_letter_error) {
        panel.classList.add('hidden');
        return;
    }

    panel.classList.remove('hidden');
    textEl.textContent = generatedCoverLetterText;
    textEl.classList.toggle('hidden', !generatedCoverLetterText);
    if (copyBtn) copyBtn.classList.toggle('hidden', !generatedCoverLetterText);
    if (downloadBtn) downloadBtn.classList.toggle('hidden', !generatedCoverLetterPdfBase64);

    if (data.cover_letter_error) {
        errorEl.textContent = data.cover_letter_error;
        errorEl.classList.remove('hidden');
    } else {
        errorEl.textContent = '';
        errorEl.classList.add('hidden');
    }
}

function renderUsage(usage) {
    const panel = document.getElementById('usage-panel');
    if (!panel) return;
    if (!usage) {
        panel.classList.add('hidden');
        panel.innerHTML = '';
        return;
    }

    const calls = Number(usage.calls) || 0;
    const totalTokens = Number(usage.total_tokens) || 0;
    const promptTokens = Number(usage.prompt_tokens) || 0;
    const completionTokens = Number(usage.completion_tokens) || 0;
    const cost = Number(usage.estimated_cost_usd) || 0;
    const costText = cost > 0 ? `$${cost.toFixed(cost < 0.01 ? 5 : 4)}` : '$0.0000';
    const providerBits = Object.entries(usage.providers || {}).map(([name, entry]) => {
        const model = entry.model ? ` (${entry.model})` : '';
        const tokens = Number(entry.prompt_tokens || 0) + Number(entry.completion_tokens || 0);
        return `${name}${model}: ${tokens.toLocaleString()} tokens`;
    });
    const exactCost = Object.keys(usage.providers || {}).includes('openrouter');
    const costNote = exactCost
        ? 'OpenRouter reports the exact cost; other providers use the configured estimate.'
        : 'Estimate only; actual provider billing may differ.';

    panel.innerHTML = `
        <div class="flex flex-wrap items-center justify-between gap-2">
            <p class="font-semibold text-slate-700 flex items-center"><i data-lucide="receipt" class="w-4 h-4 mr-1.5"></i> AI usage for this generation</p>
            <div class="flex flex-wrap items-center gap-3">
                <span><strong>${totalTokens.toLocaleString()}</strong> tokens</span>
                <span><strong>${costText}</strong> estimated</span>
            </div>
        </div>
        ${calls ? `<p class="mt-2">${promptTokens.toLocaleString()} prompt + ${completionTokens.toLocaleString()} output tokens across ${calls} AI call(s).</p>` : '<p class="mt-2">No AI tokens were billed for this result because cached analysis was reused.</p>'}
        ${providerBits.length ? `<p class="mt-1 text-slate-500">${providerBits.map(escapeHtml).join(' · ')}</p>` : ''}
        <p class="mt-1 text-slate-400">${costNote}</p>
    `;
    panel.classList.remove('hidden');
}

// --- PDF preview & download ---
function clearPdfPreview() {
    const panel = document.getElementById('pdf-preview-panel');
    const frame = document.getElementById('pdf-preview-frame');
    if (pdfPreviewUrl) {
        URL.revokeObjectURL(pdfPreviewUrl);
        pdfPreviewUrl = null;
    }
    if (frame) frame.removeAttribute('src');
    if (panel) panel.classList.add('hidden');
}

function setPdfPreview(base64Data) {
    const panel = document.getElementById('pdf-preview-panel');
    const frame = document.getElementById('pdf-preview-frame');
    if (!panel || !frame || !base64Data) {
        clearPdfPreview();
        return;
    }
    try {
        const bytes = base64ToBytes(base64Data);
        const blob = new Blob([bytes], { type: 'application/pdf' });
        if (pdfPreviewUrl) URL.revokeObjectURL(pdfPreviewUrl);
        pdfPreviewUrl = URL.createObjectURL(blob);
        frame.src = pdfPreviewUrl;
        panel.classList.toggle('hidden', window.innerWidth < 1024);
    } catch {
        clearPdfPreview();
    }
}

function triggerDownload(base64Data, candidateName, options = {}) {
    if (!base64Data) return;
    const cleanName = candidateName
        ? candidateName.replace(/[^a-zA-Z0-9]/g, '_').replace(/_+/g, '_')
        : 'Candidate';
    const extension = options.extension || 'pdf';
    const mime = options.mime || 'application/pdf';
    const suffix = options.suffix || '';
    const dynamicFilename = `${cleanName || 'Candidate'}${suffix}.${extension}`;

    const blob = new Blob([base64ToBytes(base64Data)], { type: mime });
    const url = URL.createObjectURL(blob);

    const link = document.createElement('a');
    link.href = url;
    link.download = dynamicFilename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 3000);
}

btnDownload.addEventListener('click', () => {
    if (!generatedPdfBase64) {
        showToast('No PDF is ready yet. Please generate your resume first.', 'warning');
        return;
    }
    triggerDownload(generatedPdfBase64, generatedCandidateName);
});

if (btnDownloadDocx) {
    btnDownloadDocx.addEventListener('click', () => {
        if (!generatedDocxBase64) {
            showToast('No DOCX is ready yet. Please generate your resume first.', 'warning');
            return;
        }
        triggerDownload(generatedDocxBase64, generatedCandidateName, {
            extension: 'docx',
            mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            suffix: ' - Resume'
        });
    });
}

const btnDownloadCoverLetter = document.getElementById('btn-download-cover-letter');
if (btnDownloadCoverLetter) {
    btnDownloadCoverLetter.addEventListener('click', () => {
        if (!generatedCoverLetterPdfBase64) return;
        triggerDownload(generatedCoverLetterPdfBase64, generatedCandidateName, {
            suffix: ' - Cover Letter'
        });
    });
}

const btnCopyCoverLetter = document.getElementById('btn-copy-cover-letter');
if (btnCopyCoverLetter) {
    btnCopyCoverLetter.addEventListener('click', async () => {
        if (!generatedCoverLetterText) return;
        const originalHtml = btnCopyCoverLetter.innerHTML;
        try {
            await navigator.clipboard.writeText(generatedCoverLetterText);
        } catch {
            const helper = document.createElement('textarea');
            helper.value = generatedCoverLetterText;
            helper.style.position = 'fixed';
            helper.style.opacity = '0';
            document.body.appendChild(helper);
            helper.select();
            try { document.execCommand('copy'); } catch { /* ignore */ }
            document.body.removeChild(helper);
        }
        btnCopyCoverLetter.textContent = 'Copied!';
        setTimeout(() => {
            btnCopyCoverLetter.innerHTML = originalHtml;
            refreshIcons();
        }, 1500);
    });
}

// --- Application history (metadata + small PDF copies, capped) ---
function readHistory() {
    const raw = safeStorageGet(HISTORY_KEY);
    if (!raw) return [];
    try {
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

function writeHistory(history) {
    if (safeStorageSet(HISTORY_KEY, JSON.stringify(history))) return;

    // Storage quota exceeded: keep the newest entries, strip old PDFs.
    const slimmed = history.map((item, index) => index < 2 ? item : { ...item, pdf: null });
    if (safeStorageSet(HISTORY_KEY, JSON.stringify(slimmed))) return;

    const minimal = history.slice(0, 3).map(item => ({ ...item, pdf: null }));
    safeStorageSet(HISTORY_KEY, JSON.stringify(minimal));
}

function saveApplicationToHistory(apiData, pdfBase64) {
    const history = readHistory();
    history.unshift({
        id: Date.now(),
        date: new Date().toLocaleDateString(),
        score: apiData.evaluation?.real_score ?? 0,
        name: apiData.optimized_resume?.name || 'Candidate',
        jobTitle: (jdInput.value || '').split('\n').map(l => l.trim()).find(Boolean) || '',
        pdf: pdfBase64 || null
    });
    writeHistory(history.slice(0, MAX_HISTORY_ITEMS));
}

function renderApplicationsHistory() {
    const history = readHistory();
    const tbody = document.getElementById('applications-table-body');
    const emptyState = document.getElementById('empty-state');
    if (!tbody || !emptyState) return;

    if (history.length === 0) {
        tbody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }

    emptyState.classList.add('hidden');
    tbody.innerHTML = history.map(item => `
        <tr class="hover:bg-slate-50 transition-colors">
            <td class="p-4 text-slate-500 whitespace-nowrap">${escapeHtml(item.date || '')}</td>
            <td class="p-4">
                <div class="font-medium text-slate-900">${escapeHtml(item.name || 'Candidate')}</div>
                ${item.jobTitle ? `<div class="text-xs text-slate-400 truncate max-w-[22rem]">${escapeHtml(item.jobTitle)}</div>` : ''}
            </td>
            <td class="p-4"><span class="bg-green-100 text-green-800 text-xs px-2 py-1 rounded">${Number(item.score) || 0}%</span></td>
            <td class="p-4">
                <div class="flex items-center space-x-3">
                    <button data-action="download" data-id="${escapeHtml(item.id)}" class="text-indigo-600 hover:underline text-sm font-semibold" ${item.pdf ? '' : 'title="PDF no longer stored"'} >Download</button>
                    <button data-action="delete" data-id="${escapeHtml(item.id)}" class="text-red-500 hover:underline text-sm font-semibold">Delete</button>
                </div>
            </td>
        </tr>
    `).join('');
}

document.getElementById('applications-table-body')?.addEventListener('click', (e) => {
    const button = e.target.closest('button[data-action]');
    if (!button) return;
    const id = button.getAttribute('data-id');
    if (button.dataset.action === 'download') window.downloadFromHistory(id);
    if (button.dataset.action === 'delete') window.deleteFromHistory(id);
});

window.downloadFromHistory = function(id) {
    const item = readHistory().find(h => String(h.id) === String(id));
    if (!item) {
        showToast('That application could not be found.', 'warning');
        return;
    }
    if (!item.pdf) {
        showToast('This PDF is no longer stored in your browser. Please generate the resume again to download it.', 'info');
        return;
    }
    triggerDownload(item.pdf, item.name);
};

window.deleteFromHistory = function(id) {
    const history = readHistory().filter(h => String(h.id) !== String(id));
    writeHistory(history);
    renderApplicationsHistory();
};

function renderMasterResume() {
    if (!globalResumeData) return;
    const nameEl = document.getElementById('master-name-display');
    const skillsEl = document.getElementById('master-skills-display');
    if (nameEl) nameEl.textContent = globalResumeData.name || '';
    if (skillsEl) skillsEl.textContent = (globalResumeData.core_skills || []).slice(0, 8).join(', ');
}

// --- Match Resume Page Logic ---
document.getElementById('btn-run-match').addEventListener('click', async () => {
    if (!globalResumeData) {
        showToast("Please load your Master Resume in the 'Tailored Resume' tab first!", 'warning');
        return;
    }
    const jd = document.getElementById('match-jd-input').value.trim();
    if (jd.length < 50) {
        showToast('Job description is too short. Paste at least a few lines.', 'warning');
        return;
    }

    const btn = document.getElementById('btn-run-match');
    btn.innerHTML = `<i data-lucide="loader-2" class="w-4 h-4 mr-2 animate-spin"></i> Calculating...`;
    btn.disabled = true;
    refreshIcons();

    const selectedModel = getSelectedModel();
    const useLocal = isBrowserModel(selectedModel);

    try {
        let payload = { resume_data: globalResumeData, job_description: jd, template_id: 'classic' };
        if (selectedModelId) payload.model_id = selectedModelId;
        if (useLocal) {
            showLoading(
                'Calculating Match Score...',
                `Analyzing the job description with ${selectedModel.label} on your laptop...`,
                15
            );
            payload.jd_analysis = await getLocalJdAnalysis(jd, 15, 65);
            if (loadingDesc) loadingDesc.textContent = 'Calculating your match score...';
            setLoadingProgress(85);
        }
        const res = await fetch('/api/resume/match', withAICredentials({
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        }));
        if (!res.ok) throw new Error(await readErrorMessage(res));
        const data = await res.json();

        document.getElementById('match-results-area').classList.remove('hidden');

        const score = data.evaluation?.original_score ?? 0;
        document.getElementById('match-page-score-text').textContent = score;

        setTimeout(() => {
            document.getElementById('match-page-score-ring').style.strokeDashoffset = 314 - (score / 100) * 314;
        }, 50);

        document.getElementById('match-page-badge').textContent =
            data.evaluation?.keyword_analysis?.fit_level || 'Calculated';
    } catch (e) {
        showToast(errorMessage(e, 'Could not calculate the match score. Please try again.'), 'error');
    } finally {
        if (useLocal) hideLoading();
        btn.disabled = false;
        btn.innerHTML = `<i data-lucide="scan" class="w-4 h-4 mr-2"></i> Calculate Match Score`;
        refreshIcons();
    }
});

// Initialize App
renderSavedResumeNote();
updateView();
refreshIcons();
initModelSelector();
