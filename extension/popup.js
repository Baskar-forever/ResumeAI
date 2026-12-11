// popup.js — ResumeAI Extension
const API_URL = "https://resumeai.works/api/resume";
let globalResumeData = null;

// Elements
const fileInput   = document.getElementById("file-input");
const btnExtract  = document.getElementById("btn-extract");
const jdInput     = document.getElementById("jd-input");
const btnGenerate = document.getElementById("btn-generate");
const statusDiv   = document.getElementById("status");
const progressBar = document.getElementById("progress-bar");
const charCount   = document.getElementById("char-count");
const dropzone    = document.getElementById("dropzone");

// Cards
const cardJd       = document.getElementById("card-jd");
const cardGenerate = document.getElementById("card-generate");

// Step labels / numbers
const lbl1 = document.getElementById("lbl-1");
const lbl2 = document.getElementById("lbl-2");
const lbl3 = document.getElementById("lbl-3");
const num1 = document.getElementById("num-1");
const num2 = document.getElementById("num-2");

// ─── Storage helpers ──────────────────────────────────────────────────────────

function saveState() {
    chrome.storage.session.set({
        resumeData:   globalResumeData,
        jdText:       jdInput.value,
        fileName:     document.getElementById("file-name").textContent,
        fileSize:     document.getElementById("file-size").textContent,
        optScore:     document.getElementById("opt-score").textContent,
        fitLevel:     document.getElementById("fit-level-badge").textContent,
        scoreDelta:   document.getElementById("score-delta").textContent,
        matchMode:    document.getElementById("score-delta-suffix").style.display === "none",
        scoreVisible: document.getElementById("score-display").classList.contains("show"),
        statusText:   statusDiv.textContent,
        statusType:   statusDiv.className
    });
}

function restoreState(s) {
    if (!s || !s.resumeData) return; // nothing saved yet

    // Restore data
    globalResumeData = s.resumeData;

    // Restore file display
    document.getElementById("file-name").textContent = s.fileName || "";
    document.getElementById("file-size").textContent = s.fileSize || "";
    document.getElementById("upload-prompt").style.display = "none";
    document.getElementById("file-info").style.display     = "block";
    dropzone.classList.add("has-file");
    num1.classList.add("done");

    // Restore JD text
    if (s.jdText) {
        jdInput.value = s.jdText;
        charCount.textContent = s.jdText.length.toLocaleString();
    }

    // Show step 2 + 3 cards instantly (no animation on restore)
    cardJd.classList.remove("hidden-card");
    cardJd.classList.add("visible-card");
    cardGenerate.style.display = "block";
    cardGenerate.style.opacity = "1";

    // Restore score if present
    if (s.scoreVisible) {
        renderScore({
            score: s.optScore || 0,
            delta: s.scoreDelta || "+0%",
            matchMode: Boolean(s.matchMode),
            fitLevel: s.fitLevel || ""
        });
    }

    // Restore progress bar
    if (s.jdText && s.jdText.length > 50) {
        setProgress(s.scoreVisible ? 100 : 66, s.scoreVisible ? 3 : 3);
        num2.classList.add("done");
    } else {
        setProgress(33, 2);
    }

    // Restore status
    if (s.statusText) setStatus(s.statusText, s.statusType || "");
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function setStatus(msg, type = "") {
    statusDiv.textContent = msg;
    statusDiv.className   = type;
}

function setProgress(pct, activeStep) {
    progressBar.style.width = pct + "%";
    [lbl1, lbl2, lbl3].forEach((l, i) => {
        l.className = "step-label";
        if      (i + 1 < activeStep)  l.classList.add("done");
        else if (i + 1 === activeStep) l.classList.add("active");
    });
}

function renderScore({ score, delta, matchMode = false, fitLevel = "" }) {
    const scoreDisplay = document.getElementById("score-display");
    const circle = document.getElementById("score-circle");
    const badge = document.getElementById("fit-level-badge");
    const deltaEl = document.getElementById("score-delta");
    const caption = document.getElementById("score-delta-caption");
    const suffix = document.getElementById("score-delta-suffix");

    document.getElementById("opt-score").textContent = score;
    if (fitLevel) badge.textContent = fitLevel;
    if (matchMode) {
        caption.textContent = "Baseline match for this job";
        deltaEl.textContent = "";
        suffix.textContent = "";
        suffix.style.display = "none";
    } else {
        caption.textContent = "Improved by";
        deltaEl.textContent = delta;
        suffix.textContent = "from original";
        suffix.style.display = "";
    }

    scoreDisplay.style.display = "flex";
    scoreDisplay.classList.add("show");

    setTimeout(() => {
        circle.style.strokeDashoffset = 314 - (Number(score) / 100) * 314;
    }, 50);

    if (score >= 80) {
        badge.style.background = "var(--green-50)"; badge.style.color = "var(--green-700)";
        circle.style.stroke = "var(--green-600)";
    } else if (score >= 60) {
        badge.style.background = "#fef9c3"; badge.style.color = "#854d0e";
        circle.style.stroke = "#eab308";
    } else {
        badge.style.background = "var(--red-50)"; badge.style.color = "var(--red-600)";
        circle.style.stroke = "var(--red-500)";
    }
}

function revealCard(card) {
    card.style.display = "block";
    card.offsetHeight; // force reflow
    card.classList.remove("hidden-card");
    card.classList.add("visible-card", "fade-in");
}

function formatBytes(bytes) {
    if (bytes < 1024)    return bytes + " B";
    if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / 1048576).toFixed(2) + " MB";
}

// ─── File Upload ──────────────────────────────────────────────────────────────

dropzone.addEventListener("click", () => fileInput.click());

document.getElementById("btn-remove").addEventListener("click", (e) => {
    e.stopPropagation();
    removeFile();
});

function removeFile() {
    fileInput.value  = "";
    globalResumeData = null;

    document.getElementById("upload-prompt").style.display = "";
    document.getElementById("file-info").style.display     = "none";
    dropzone.classList.remove("has-file");

    cardJd.classList.add("hidden-card");
    cardJd.classList.remove("visible-card");
    cardGenerate.style.display  = "none";
    cardGenerate.style.opacity  = "0";

    document.getElementById("score-display").classList.remove("show");
    document.getElementById("score-display").style.display = "none";
    jdInput.value = "";
    charCount.textContent = "0";

    num1.classList.remove("done");
    num2.classList.remove("done");
    setProgress(0, 1);
    setStatus("");

    // Clear saved state
    chrome.storage.session.clear();
}

fileInput.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    document.getElementById("file-name").textContent        = file.name;
    document.getElementById("file-size").textContent        = formatBytes(file.size);
    document.getElementById("upload-prompt").style.display  = "none";
    document.getElementById("file-info").style.display      = "block";
    dropzone.classList.add("has-file");

    setStatus("Extracting resume data…");
    setProgress(15, 1);

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch(`${API_URL}/upload`, { method: "POST", body: formData });
        if (!response.ok) {
            let detail = "Upload failed";
            try {
                const parsed = await response.json();
                if (parsed && parsed.detail) detail = parsed.detail;
            } catch { /* keep generic message */ }
            throw new Error(detail);
        }
        const data = await response.json();

        globalResumeData = data.resume_data;
        num1.classList.add("done");
        setProgress(33, 2);
        setStatus("Resume loaded! Paste or auto-extract a job description.", "success");

        revealCard(cardJd);
        cardGenerate.style.display = "block";
        setTimeout(() => {
            cardGenerate.style.opacity    = "1";
            cardGenerate.style.transition = "opacity 0.3s";
        }, 80);

        saveState();

    } catch (err) {
        setStatus(err.message || "Error parsing resume. Please try again.", "error");
        removeFile();
    }
});

// Drag-and-drop
dropzone.addEventListener("dragover",  (e) => { e.preventDefault(); dropzone.classList.add("drag-over"); });
dropzone.addEventListener("dragleave", ()  => dropzone.classList.remove("drag-over"));
dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    const allowed = [".pdf", ".docx", ".txt", ".md"];
    const name = (file?.name || "").toLowerCase();
    if (file && allowed.some(ext => name.endsWith(ext))) {
        const dt = new DataTransfer();
        dt.items.add(file);
        fileInput.files = dt.files;
        fileInput.dispatchEvent(new Event("change"));
    } else {
        setStatus("Please upload a PDF, DOCX, or TXT file.", "error");
    }
});

// ─── Auto-Extract ─────────────────────────────────────────────────────────────

btnExtract.addEventListener("click", async () => {
    setStatus("Scanning page…");
    btnExtract.disabled = true;

    try {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        const results = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            files:  ["content.js"]
        });

        const jdText = results[0].result;

        if (jdText && jdText.length > 50) {
            jdInput.value = jdText;
            charCount.textContent = jdText.length.toLocaleString();
            setStatus("✨ Job description extracted!", "success");
            setProgress(66, 3);
            num2.classList.add("done");
            saveState();
        } else {
            setStatus("Couldn't detect a JD on this page. Paste manually.", "error");
        }
    } catch (err) {
        setStatus("Cannot read this page.", "error");
    } finally {
        btnExtract.disabled = false;
    }
});

// ─── Live char count ──────────────────────────────────────────────────────────

jdInput.addEventListener("input", () => {
    const len = jdInput.value.length;
    charCount.textContent = len.toLocaleString();
    if (len > 50 && globalResumeData) {
        setProgress(66, 3);
        num2.classList.add("done");
    }
    saveState();
});

// ─── Generate PDF ─────────────────────────────────────────────────────────────

btnGenerate.addEventListener("click", async () => {
    const jdText = jdInput.value.trim();

    if (!globalResumeData) {
        setStatus("Please upload your master resume first.", "error"); return;
    }
    if (jdText.length < 50) {
        setStatus("Job description is too short. Add more detail.", "error"); return;
    }

    setStatus("Tailoring your resume… (~15s)");
    setProgress(80, 3);
    btnGenerate.disabled = true;
    btnGenerate.innerHTML = `<div class="spinner"></div> Generating PDF…`;

    try {
        const response = await fetch(`${API_URL}/generate`, {
            method:  "POST",
            headers: { "Content-Type": "application/json" },
            body:    JSON.stringify({
                resume_data:     globalResumeData,
                job_description: jdText,
                template_id:     "classic"
            })
        });

        if (!response.ok) throw new Error("Generation failed");
        const data = await response.json();

        const origScore = data.evaluation?.original_score || 0;
        const optScore  = data.evaluation?.real_score     || 0;
        const delta     = optScore - origScore;
        const fitLevel  = data.evaluation?.keyword_analysis?.fit_level || "Unknown Fit";

        // Update score panel (delta + fit badge + circular progress)
        renderScore({
            score: optScore,
            delta: `${delta >= 0 ? "+" : ""}${delta}%`,
            matchMode: false,
            fitLevel
        });

        // Trigger download
        const cleanName = (globalResumeData.name || "Candidate")
            .replace(/[^a-zA-Z0-9]/g, "_").replace(/_+/g, "_");
        const link      = document.createElement("a");
        link.href       = `data:application/pdf;base64,${data.pdf_base64}`;
        link.download   = `${cleanName}.pdf`;
        link.click();

        setProgress(100, 3);
        setStatus(`✅ Done! ATS score improved by ${delta}%.`, "success");
        saveState();

    } catch (err) {
        setStatus("Error generating PDF. Please try again.", "error");
    } finally {
        btnGenerate.disabled  = false;
        btnGenerate.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>
            </svg>
            Auto-Tailor Resume`;
    }
});

// --- Match Only Logic ---
document.getElementById("btn-match-only").addEventListener("click", async () => {
    const jdText = jdInput.value.trim();
    if (!globalResumeData) return setStatus("Upload master resume first.", "error");
    if (jdText.length < 50) return setStatus("Job description too short.", "error");
    
    setStatus("Analyzing Match...");
    const btn = document.getElementById("btn-match-only");
    btn.disabled = true;
    btn.textContent = "Calculating...";
    
    try {
        const response = await fetch(`${API_URL}/match`, {
            method:  "POST",
            headers: { "Content-Type": "application/json" },
            body:    JSON.stringify({
                resume_data:     globalResumeData,
                job_description: jdText,
                template_id:     "classic"
            })
        });
        
        if (!response.ok) throw new Error("Match calculation failed");
        const data = await response.json();
        const score = data.evaluation?.original_score || 0;
        const fitLevel = data.evaluation?.keyword_analysis?.fit_level || "Calculated";

        renderScore({ score, matchMode: true, fitLevel });

        setStatus(`Baseline Match: ${score}%`, "success");
        saveState();
    } catch (err) {
        setStatus("Error calculating match.", "error");
    } finally {
        btn.disabled = false;
        btn.textContent = "Check Match Score";
    }
});

// ─── Restore state on popup open ─────────────────────────────────────────────

chrome.storage.session.get(null, (saved) => {
    restoreState(saved);
});