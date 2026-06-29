// --- State Management ---
let currentStep = 1;
let selectedTemplateId = 'classic';
let globalResumeData = null;
let generatedPdfBase64 = null;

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

const fileInput = document.getElementById('file-input');
const btnNext1 = document.getElementById('btn-next-1');
const jdInput = document.getElementById('jd-input');
const btnNext2 = document.getElementById('btn-next-2');
const templateGrid = document.getElementById('template-grid');
const btnNext3 = document.getElementById('btn-next-3');
const btnNext4 = document.getElementById('btn-next-4');
const clarifyingQuestionsStep = document.getElementById('clarifying-questions-step');
const projectLinksStep = document.getElementById('project-links-step');
const userContextInput = document.getElementById('user-context-input');
const btnDownload = document.getElementById('btn-download');
let projectLinkInputs = [];

// --- Sidebar Routing ---
function switchView(targetViewId) {
    pageViews.forEach(view => view.classList.add('hidden'));
    document.getElementById(targetViewId).classList.remove('hidden');
    
    navBtns.forEach(btn => {
        btn.classList.remove('bg-slate-100', 'text-slate-900');
        btn.classList.add('text-slate-600');
    });
    
    const activeBtn = document.querySelector(`[id="nav-${targetViewId.split('-')[1]}"]`);
    if(activeBtn) {
        activeBtn.classList.remove('text-slate-600');
        activeBtn.classList.add('bg-slate-100', 'text-slate-900');
    }
    
    if (targetViewId === 'view-applications-container') renderApplicationsHistory();
    if (targetViewId === 'view-master-container') renderMasterResume();
}

document.getElementById('nav-wizard').addEventListener('click', () => switchView('view-wizard-container'));
document.getElementById('nav-applications').addEventListener('click', () => switchView('view-applications-container'));
// document.getElementById('nav-master').addEventListener('click', () => switchView('view-master-container'));
document.getElementById('nav-match').addEventListener('click', () => switchView('view-match-container'));
// --- Wizard Navigation ---
function updateView() {
    stepViews.forEach((view, index) => {
        if(index + 1 === currentStep) view.classList.remove('hidden');
        else view.classList.add('hidden');
    });

    if(currentStep === 5) progressContainer.classList.add('hidden');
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
    lucide.createIcons();
}

document.querySelectorAll('.btn-back').forEach(btn => {
    btn.addEventListener('click', () => { currentStep = Math.max(1, currentStep - 1); updateView(); });
});

document.querySelectorAll('.btn-start-over').forEach(btn => {
    btn.addEventListener('click', () => {
        currentStep = 1;
        globalResumeData = null;
        generatedPdfBase64 = null;
        fileInput.value = '';
        jdInput.value = '';
        document.getElementById('file-display').classList.add('hidden');
        document.getElementById('upload-prompt').classList.remove('hidden');
        btnNext1.disabled = true;
        btnNext1.classList.add('opacity-50');
        updateView();
    });
});

// --- Step 1: Upload ---
fileInput.addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (file) {
        document.getElementById('file-name').textContent = file.name;
        document.getElementById('file-size').textContent = (file.size / 1024 / 1024).toFixed(2) + ' MB';
        document.getElementById('upload-prompt').classList.add('hidden');
        document.getElementById('file-display').classList.remove('hidden');
        document.getElementById('file-display').classList.add('flex');
        btnNext1.disabled = false;
        btnNext1.classList.remove('opacity-50', 'cursor-not-allowed');
    }
});

btnNext1.addEventListener('click', async () => {
    const file = fileInput.files[0];
    if (!file) return;

    loadingTitle.textContent = "Extracting Resume...";
    loadingDesc.textContent = "Parsing your master resume data.";
    loadingOverlay.classList.remove('hidden');
    loadingOverlay.classList.add('flex');

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch('/api/resume/upload', { method: 'POST', body: formData });
        if (!response.ok) throw new Error(await response.text());
        const data = await response.json();
        globalResumeData = data.resume_data;
        currentStep = 2;
        updateView();
    } catch (error) {
        alert("Upload failed: " + error.message);
    } finally {
        loadingOverlay.classList.add('hidden');
        loadingOverlay.classList.remove('flex');
    }
});

// --- Step 2: JD ---
jdInput.addEventListener('input', (e) => {
    const len = e.target.value.length;
    document.getElementById('char-count').textContent = `${len} chars`;
    btnNext2.disabled = len < 50;
    if(len >= 50) btnNext2.classList.remove('opacity-50', 'cursor-not-allowed');
    else btnNext2.classList.add('opacity-50', 'cursor-not-allowed');
});

btnNext2.addEventListener('click', () => {
    currentStep = 3;
    loadClarifyingQuestions();
});

async function loadClarifyingQuestions() {
    loadingTitle.textContent = "Gathering Evidence Checks...";
    loadingDesc.textContent = "Finding missing proof before tailoring.";
    loadingOverlay.classList.remove('hidden');
    loadingOverlay.classList.add('flex');

    try {
        const response = await fetch('/api/resume/questions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                resume_data: globalResumeData,
                job_description: jdInput.value,
                template_id: selectedTemplateId
            })
        });
        if (!response.ok) throw new Error(await response.text());
        const data = await response.json();
        const questions = data.clarifying_questions || [];
        if (clarifyingQuestionsStep) {
            clarifyingQuestionsStep.innerHTML = questions.length
                ? questions.map(q => `
                    <div class="border border-amber-200 bg-amber-50 rounded-lg p-3 text-sm text-amber-900">${q}</div>
                `).join('')
                : '<p class="text-sm text-slate-500">No clarification questions were needed.</p>';
        }
        renderProjectLinkInputs();
        updateView();
    } catch (error) {
        alert("Could not load clarification questions: " + error.message);
    } finally {
        loadingOverlay.classList.add('hidden');
        loadingOverlay.classList.remove('flex');
    }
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
                    <p class="font-semibold text-slate-900">${proj.name}</p>
                    <p class="text-xs text-slate-500">${proj.tech_stack || ''}</p>
                </div>
            </div>
            <label class="block text-xs font-medium text-slate-600 mb-1" for="project-link-${idx}">Project link or deployed URL</label>
            <input data-project-id="${proj.project_id || ''}" id="project-link-${idx}" type="url" value="${proj.link || ''}" placeholder="https://github.com/..." class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 bg-white" />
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

// --- Step 3: Device-Agnostic Template Rendering ---
function renderTemplates() {
    templateGrid.innerHTML = TEMPLATES.map(tmpl => `
        <div onclick="selectTemplate('${tmpl.id}')" class="flex flex-col rounded-xl border-2 cursor-pointer overflow-hidden transition-all duration-200 ${selectedTemplateId === tmpl.id ? 'border-slate-900 ring-2 ring-slate-900/10' : 'border-slate-200 hover:border-slate-300'}">
            <!-- Thumbnail preview area -->
            <div class="relative h-28 ${tmpl.color} flex-shrink-0 overflow-hidden">
                <!-- Mini resume skeleton lines -->
                <div class="absolute inset-0 flex flex-col p-3">
                    <div class="w-1/2 h-2 rounded mb-1" style="background:${tmpl.accent};opacity:0.8"></div>
                    <div class="w-1/3 h-1.5 bg-slate-300 rounded mb-2"></div>
                    <div class="w-full h-0.5 rounded mb-2" style="background:${tmpl.accent};opacity:0.4"></div>
                    <div class="w-1/4 h-1.5 rounded mb-1" style="background:${tmpl.accent};opacity:0.6"></div>
                    <div class="w-full h-1 bg-slate-200 rounded mb-1"></div>
                    <div class="w-full h-1 bg-slate-200 rounded mb-1"></div>
                    <div class="w-4/5 h-1 bg-slate-200 rounded"></div>
                </div>
                <!-- Preview button — top-right corner -->
                <button
                    onclick="event.stopPropagation(); openTemplatePreview('${tmpl.id}', '${tmpl.name}')"
                    class="absolute top-1.5 right-1.5 z-10 flex items-center gap-1 bg-white/90 hover:bg-white text-slate-700 hover:text-slate-900 text-[9px] font-semibold px-2 py-1 rounded-md shadow-sm border border-slate-200 transition-all duration-150"
                    title="Preview ${tmpl.name}"
                >
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                        <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                    Preview
                </button>
            </div>
            <!-- Card footer -->
            <div class="p-3 bg-white border-t border-slate-100 flex-grow min-h-[60px]">
                <h3 class="font-bold text-xs sm:text-sm text-slate-900 leading-tight">${tmpl.name}</h3>
                <p class="text-[9px] sm:text-[10px] text-slate-500 uppercase tracking-wider mt-1">${tmpl.type}</p>
            </div>
        </div>
    `).join('');
}

// --- Template Preview Modal ---
window.openTemplatePreview = function(id, name) {
    // Create modal if it doesn't exist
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
        // Close on backdrop click
        modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
    }
    document.getElementById('preview-modal-title').textContent = name + ' — Preview';
    document.getElementById('preview-iframe').src = '/api/templates/' + id + '/preview';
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

btnNext4.addEventListener('click', async () => {
    loadingTitle.textContent = "Analyzing & Generating...";
    loadingDesc.textContent = "Tailoring your experience to the JD and building the PDF.";
    loadingOverlay.classList.remove('hidden');
    loadingOverlay.classList.add('flex');
    
    try {
        const response = await fetch('/api/resume/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                resume_data: globalResumeData,
                job_description: jdInput.value,
                template_id: selectedTemplateId,
                user_context: userContextInput ? userContextInput.value : "",
                project_link_mappings: collectProjectLinkMappings()
            })
        });

        if (!response.ok) throw new Error(await response.text());
        const data = await response.json();
        
        generatedPdfBase64 = data.pdf_base64;
        saveApplicationToHistory(data, generatedPdfBase64);
        
        currentStep = 5;
        renderReviewData(data);
        updateView();
    } catch (error) {
        alert("Generation failed: " + error.message);
    } finally {
        loadingOverlay.classList.add('hidden');
        loadingOverlay.classList.remove('flex');
    }
});

// --- Step 4: Review ---
function renderReviewData(data) {
    document.getElementById('review-score').textContent = data.evaluation.real_score;
    document.getElementById('original-score').textContent = data.evaluation.original_score || 0;
    document.getElementById('summary-display').textContent = data.optimized_resume.profile_summary;
    
    // 1. Populate Fit Level Badge
    const fitBadge = document.getElementById('fit-level-display');
    const fitLevel = data.evaluation.keyword_analysis.fit_level || "Calculated";
    fitBadge.textContent = fitLevel;
    fitBadge.classList.remove('hidden');
    
    // Style badge based on score
    if(data.evaluation.real_score >= 80) {
        fitBadge.className = "bg-green-50 text-green-700 px-3 py-1 rounded-full font-bold text-xs border border-green-100";
    } else if(data.evaluation.real_score >= 60) {
        fitBadge.className = "bg-yellow-50 text-yellow-700 px-3 py-1 rounded-full font-bold text-xs border border-yellow-100";
    } else {
        fitBadge.className = "bg-red-50 text-red-700 px-3 py-1 rounded-full font-bold text-xs border border-red-100";
    }

    // 2. Render Experience
    document.getElementById('experience-container').innerHTML = data.optimized_resume.experience.map(exp => `
        <div class="border-l-2 border-slate-200 pl-4 mb-4">
            <h5 class="font-semibold">${exp.job_title} <span class="text-sm font-normal text-slate-500">at ${exp.company}</span></h5>
            <ul class="list-disc pl-4 text-sm mt-2">${exp.bullets.map(b => `<li>${b}</li>`).join('')}</ul>
        </div>
    `).join('');

    // 3. Render Matched Keywords (Extracting 'keyword' from the object)
    const matched = data.evaluation.keyword_analysis.matched_keywords || [];
    document.getElementById('skills-matched-container').innerHTML = matched.map(k => 
        // Note: Backend returns objects like {keyword: "Python", type: "exact"}, so we use k.keyword
        `<span class="bg-green-100 text-green-800 text-xs px-2 py-1 rounded border border-green-200 shadow-sm">${k.keyword || k}</span>`
    ).join('');
        
    // 4. Render Missing Keywords
    const missing = data.evaluation.keyword_analysis.missing_keywords || [];
    if(missing.length > 0) {
        document.getElementById('skills-missing-wrapper').classList.remove('hidden');
        document.getElementById('skills-missing-container').innerHTML = missing.map(k => 
            `<span class="bg-slate-50 text-slate-500 text-xs px-2 py-1 rounded border border-slate-200 line-through">${k}</span>`
        ).join('');
    } else {
        document.getElementById('skills-missing-wrapper').classList.add('hidden');
    }

}

// --- Download & History Logic ---
function triggerDownload(base64Data, candidateName) {
    if (!base64Data) return;
    const cleanName = candidateName ? candidateName.replace(/[^a-zA-Z0-9]/g, '_').replace(/_+/g, '_') : 'Candidate';
    const dynamicFilename = `${cleanName}.pdf`;

    const byteCharacters = atob(base64Data);
    const byteNumbers = new Array(byteCharacters.length);
    for (let i = 0; i < byteCharacters.length; i++) byteNumbers[i] = byteCharacters.charCodeAt(i);
    const blob = new Blob([new Uint8Array(byteNumbers)], { type: 'application/pdf' });
    
    const link = document.createElement('a');
    link.href = window.URL.createObjectURL(blob);
    link.download = dynamicFilename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

btnDownload.addEventListener('click', () => {
    triggerDownload(generatedPdfBase64, globalResumeData?.name);
});

function saveApplicationToHistory(apiData, pdfBase64) {
    let history = JSON.parse(localStorage.getItem('resumeHistory') || '[]');
    history.unshift({
        id: Date.now(),
        date: new Date().toLocaleDateString(),
        score: apiData.evaluation.real_score,
        name: apiData.optimized_resume.name,
        pdf: pdfBase64
    });
    localStorage.setItem('resumeHistory', JSON.stringify(history));
}

function renderApplicationsHistory() {
    const history = JSON.parse(localStorage.getItem('resumeHistory') || '[]');
    const tbody = document.getElementById('applications-table-body');
    const emptyState = document.getElementById('empty-state');
          
    if (history.length === 0) {
        tbody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }
          
    emptyState.classList.add('hidden');
    tbody.innerHTML = history.map(item => `
        <tr class="hover:bg-slate-50 transition-colors">
            <td class="p-4 text-slate-500">${item.date}</td>
            <td class="p-4 font-medium">${item.name}</td>
            <td class="p-4"><span class="bg-green-100 text-green-800 text-xs px-2 py-1 rounded">${item.score}%</span></td>
            <td class="p-4 flex items-center space-x-3">
                <button onclick="downloadFromHistory('${item.id}')" class="text-indigo-600 hover:underline text-sm font-semibold">Download</button>
                <button onclick="deleteFromHistory('${item.id}')" class="text-red-500 hover:underline text-sm font-semibold">Delete</button>
            </td>
        </tr>
    `).join('');
}

// Add this function to handle the deletion
window.deleteFromHistory = function(id) {
    let history = JSON.parse(localStorage.getItem('resumeHistory') || '[]');
    history = history.filter(h => h.id.toString() !== id.toString());
    localStorage.setItem('resumeHistory', JSON.stringify(history));
    renderApplicationsHistory(); // Re-render the table
};

function renderMasterResume() {
    if (globalResumeData) {
        document.getElementById('master-name-display').textContent = globalResumeData.name;
        document.getElementById('master-skills-display').textContent = globalResumeData.core_skills.slice(0, 8).join(', ');
    }
}

// --- Match Resume Page Logic ---
document.getElementById('btn-run-match').addEventListener('click', async () => {
    if (!globalResumeData) return alert("Please upload your Master Resume in the 'Tailored Resume' tab first!");
    const jd = document.getElementById('match-jd-input').value.trim();
    if (jd.length < 50) return alert("Job description is too short.");
    
    const btn = document.getElementById('btn-run-match');
    btn.innerHTML = `<i data-lucide="loader-2" class="w-4 h-4 mr-2 animate-spin"></i> Calculating...`;
    btn.disabled = true;
    
    try {
        const res = await fetch('/api/resume/match', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ resume_data: globalResumeData, job_description: jd, template_id: "classic" })
        });
        const data = await res.json();
        
        document.getElementById('match-results-area').classList.remove('hidden');
        
        const score = data.evaluation.original_score;
        document.getElementById('match-page-score-text').textContent = score;
        
        // Animate circle (314 is circumference)
        setTimeout(() => {
            document.getElementById('match-page-score-ring').style.strokeDashoffset = 314 - (score / 100) * 314;
        }, 50);
        
        document.getElementById('match-page-badge').textContent = data.evaluation.keyword_analysis.fit_level;
        
    } catch(e) {
        alert("Error calculating match.");
    } finally {
        btn.disabled = false;
        btn.innerHTML = `<i data-lucide="scan" class="w-4 h-4 mr-2"></i> Calculate Match Score`;
        lucide.createIcons();
    }
});

// Initialize App
updateView();
lucide.createIcons();
