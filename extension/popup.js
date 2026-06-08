// popup.js
const API_URL = "https://resumeai.works/api/resume";
let globalResumeData = null;

const fileInput = document.getElementById("resume-upload");
const btnExtract = document.getElementById("btn-extract");
const jdInput = document.getElementById("jd-input");
const btnGenerate = document.getElementById("btn-generate");
const statusDiv = document.getElementById("status");

// Containers for Progressive Disclosure
const step2Container = document.getElementById("step-2-container");
const step3Container = document.getElementById("step-3-container");

// 1. Upload Master Resume
fileInput.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    statusDiv.textContent = "Extracting resume data...";
    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch(`${API_URL}/upload`, { method: "POST", body: formData });
        if (!response.ok) throw new Error("Upload failed");
        const data = await response.json();
        
        globalResumeData = data.resume_data;
        statusDiv.textContent = "Resume loaded! Paste or extract JD.";
        
        // UNHIDE Step 2 and Step 3 smoothly
        step2Container.classList.remove("hidden");
        step3Container.classList.remove("hidden");
        // Small delay to allow display block to apply before fading in
        setTimeout(() => {
            step2Container.classList.remove("opacity-0");
            step3Container.classList.remove("opacity-0");
        }, 50);

    } catch (err) {
        statusDiv.textContent = "Error parsing resume. Try again.";
    }
});

// 2. Auto-Extract Feature
btnExtract.addEventListener("click", async () => {
    statusDiv.textContent = "Scanning page...";
    btnExtract.disabled = true;
    
    try {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        
        const results = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            files: ["content.js"]
        });

        const jdText = results[0].result;
        
        if (jdText && jdText.length > 50) {
            jdInput.value = jdText;
            statusDiv.textContent = "✨ JD extracted successfully!";
        } else {
            statusDiv.textContent = "Couldn't detect JD. Paste manually.";
        }
    } catch (err) {
        statusDiv.textContent = "Cannot read this page.";
    } finally {
        btnExtract.disabled = false;
    }
});

// 3. Generate the PDF
btnGenerate.addEventListener("click", async () => {
    const currentJdText = jdInput.value.trim();

    if (!globalResumeData || currentJdText.length < 50) {
        statusDiv.textContent = "Missing resume or valid JD.";
        return;
    }

    statusDiv.textContent = "Tailoring... (~15s)";
    btnGenerate.disabled = true;
    btnGenerate.innerHTML = `<svg class="animate-spin h-3.5 w-3.5 mr-2 text-white" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83M2 12h4m12 0h4M4.93 19.07l2.83-2.83m8.48-8.48l2.83-2.83"></path></svg> Generating PDF...`;

    try {
        const response = await fetch(`${API_URL}/generate`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                resume_data: globalResumeData,
                job_description: currentJdText,
                template_id: "classic" 
            })
        });

        if (!response.ok) throw new Error("Generation failed");
        const data = await response.json();

        const origScore = data.evaluation.original_score || 0;
        const optScore = data.evaluation.real_score || 0;
        
        document.getElementById("ext-orig-score").textContent = origScore;
        document.getElementById("ext-opt-score").textContent = optScore;
        
        const scoreDisplay = document.getElementById("score-display");
        scoreDisplay.classList.remove("hidden");
        scoreDisplay.classList.add("flex");
        
        // Exact PDF Naming Logic from your main website
        const candidateName = globalResumeData.name;
        const cleanName = candidateName ? candidateName.replace(/[^a-zA-Z0-9]/g, '_').replace(/_+/g, '_') : 'Candidate';
        const dynamicFilename = `${cleanName}.pdf`;
        
        // Trigger Download
        const link = document.createElement("a");
        link.href = `data:application/pdf;base64,${data.pdf_base64}`;
        link.download = dynamicFilename;
        link.click();

        
        statusDiv.textContent = `Success! ATS match improved by ${optScore - origScore}%.`;
    } catch (err) {
        statusDiv.textContent = "Error generating PDF.";
    } finally {
        btnGenerate.disabled = false;
        btnGenerate.textContent = "Generate Tailored Resume";
    }
});