// --- State Management ---
let currentStep = 1;
let selectedTemplateId = 'classic';
let globalResumeData = null;
let generatedPdfBase64 = null;

const TEMPLATES = [
    { id: 'classic', name: 'The Clean Classic', type: 'Professional', color: 'bg-slate-100' },
    { id: 'modern', name: 'The Balanced', type: 'Creative', color: 'bg-blue-50' },
    { id: 'developer', name: 'The Developer', type: 'Technical', color: 'bg-stone-100' },
    { id: 'compact', name: 'The Compact', type: 'High Density', color: 'bg-indigo-50' }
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
const btnDownload = document.getElementById('btn-download');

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
document.getElementById('nav-master').addEventListener('click', () => switchView('view-master-container'));

// --- Wizard Navigation ---
function updateView() {
    stepViews.forEach((view, index) => {
        if(index + 1 === currentStep) view.classList.remove('hidden');
        else view.classList.add('hidden');
    });

    if(currentStep === 4) progressContainer.classList.add('hidden');
    else progressContainer.classList.remove('hidden');

    progressBar.style.width = `${((currentStep - 1) / 3) * 100}%`;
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
    renderTemplates();
    updateView();
});

// --- Step 3: Device-Agnostic Template Rendering ---
function renderTemplates() {
    templateGrid.innerHTML = TEMPLATES.map(tmpl => `
        <div onclick="selectTemplate('${tmpl.id}')" class="flex flex-col rounded-xl border-2 cursor-pointer overflow-hidden transition-all duration-200 ${selectedTemplateId === tmpl.id ? 'border-slate-900 ring-2 ring-slate-900/10' : 'border-slate-200 hover:border-slate-300'}">
            <div class="h-28 ${tmpl.color} flex-shrink-0 flex flex-col p-3 overflow-hidden">
                <div class="w-1/2 h-2 bg-slate-300 rounded mb-2"></div>
                <div class="w-full h-1.5 bg-slate-200 rounded mb-1"></div>
            </div>
            <div class="p-3 bg-white border-t border-slate-100 flex-grow min-h-[60px]">
                <h3 class="font-bold text-xs sm:text-sm text-slate-900 leading-tight">${tmpl.name}</h3>
                <p class="text-[9px] sm:text-[10px] text-slate-500 uppercase tracking-wider mt-1">${tmpl.type}</p>
            </div>
        </div>
    `).join('');
}

window.selectTemplate = function(id) {
    selectedTemplateId = id;
    renderTemplates();
};

btnNext3.addEventListener('click', async () => {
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
                template_id: selectedTemplateId
            })
        });

        if (!response.ok) throw new Error(await response.text());
        const data = await response.json();
        
        generatedPdfBase64 = data.pdf_base64;
        saveApplicationToHistory(data, generatedPdfBase64);
        
        currentStep = 4;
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
    document.getElementById('summary-display').textContent = data.optimized_resume.profile_summary;
    
    document.getElementById('experience-container').innerHTML = data.optimized_resume.experience.map(exp => `
        <div class="border-l-2 border-slate-200 pl-4 mb-4">
            <h5 class="font-semibold">${exp.job_title} <span class="text-sm font-normal text-slate-500">at ${exp.company}</span></h5>
            <ul class="list-disc pl-4 text-sm mt-2">${exp.bullets.map(b => `<li>${b}</li>`).join('')}</ul>
        </div>
    `).join('');

    document.getElementById('skills-matched-container').innerHTML = data.evaluation.keyword_analysis.matched_keywords.map(k => 
        `<span class="bg-green-100 text-green-800 text-xs px-2 py-1 rounded">${k.keyword}</span>`
    ).join('');

    document.getElementById('original-score').textContent = data.evaluation.original_score || 0;
    document.getElementById('review-score').textContent = data.evaluation.real_score;
        
    const missing = data.evaluation.keyword_analysis.missing_keywords;
    if(missing.length) {
        document.getElementById('skills-missing-wrapper').classList.remove('hidden');
        document.getElementById('skills-missing-container').innerHTML = missing.map(k => 
            `<span class="bg-slate-100 text-slate-600 text-xs px-2 py-1 rounded">${k}</span>`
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

// Initialize App
updateView();
lucide.createIcons();