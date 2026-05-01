import { useEffect, useState } from "react";
import UploadSection from "./components/UploadSection";
import TemplateSelector from "./components/TemplateSelector";
import ProcessingScreen from "./components/ProcessingScreen";
import ResultScreen from "./components/ResultScreen";
import type { GenerateResult, GenerationStatus, ResumeData } from "./utils/api";
import { uploadResume, generateResumeStream } from "./utils/api";
import "./App.css";

type Step = "upload" | "template" | "processing" | "result";

function App() {
  const [step, setStep] = useState<Step>("upload");
  const [resumeData, setResumeData] = useState<ResumeData | null>(null);
  const [jobDescription, setJobDescription] = useState("");
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [savedResume, setSavedResume] = useState<ResumeData | null>(null);
  const [showSavedResume, setShowSavedResume] = useState(false);
  const [generationStatus, setGenerationStatus] =
    useState<GenerationStatus | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem("masterResume");
    if (!saved) return;

    try {
      const parsed = JSON.parse(saved) as ResumeData;
      setSavedResume(parsed);
      setShowSavedResume(true);
    } catch {
      localStorage.removeItem("masterResume");
      localStorage.removeItem("masterResumeRaw");
    }
  }, []);

  // Step 1: Upload complete
  const handleUploadComplete = async (
    _resumeData: any,
    jd: string,
    file?: File,
    rawText?: string
  ) => {
    setIsLoading(true);
    setError("");
    setJobDescription(jd);

    try {
      const response = await uploadResume(file, rawText);
      setResumeData(response.resume_data);

      // Save to localStorage for returning users
      localStorage.setItem(
        "masterResume",
        JSON.stringify(response.resume_data)
      );
      localStorage.setItem("masterResumeRaw", response.raw_text);
      setSavedResume(response.resume_data);
      setShowSavedResume(false);

      setStep("template");
    } catch (e: any) {
      setError(e.message || "Upload failed. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  // Step 2: Template selected — generate
  const handleTemplateSelect = async (
    templateId: string,
    customHtml?: string
  ) => {
    if (!resumeData) return;

    setStep("processing");
    setError("");
    setGenerationStatus({
      stage: "analyzing_jd",
      message: "Starting generation...",
      progress: 5,
    });

    try {
      const genResult = await generateResumeStream(
        resumeData,
        jobDescription,
        templateId,
        customHtml,
        setGenerationStatus
      );
      setResult(genResult);
      setStep("result");
    } catch (e: any) {
      setError(e.message || "Generation failed. Please try again.");
      setStep("template");
    } finally {
      setGenerationStatus(null);
    }
  };

  // Reset to start
  const handleNewResume = () => {
    setStep("upload");
    setResumeData(null);
    setJobDescription("");
    setResult(null);
    setError("");
    setGenerationStatus(null);
    setShowSavedResume(Boolean(savedResume));
  };

  // Go back to template selection
  const handleTryTemplate = () => {
    setStep("template");
    setResult(null);
  };

  const handleUseSavedResume = () => {
    if (!savedResume) return;
    if (jobDescription.trim().length < 20) {
      setError("Please paste a complete job description.");
      return;
    }

    setResumeData(savedResume);
    setError("");
    setShowSavedResume(false);
    setStep("template");
  };

  const handleUploadNew = () => {
    setShowSavedResume(false);
    setError("");
  };

  return (
    <div className="app">
      {/* Ambient background */}
      <div className="ambient-bg">
        <div className="ambient-orb orb-1" />
        <div className="ambient-orb orb-2" />
        <div className="ambient-orb orb-3" />
      </div>

      {/* Navigation bar */}
      <nav className="navbar">
        <div className="nav-brand" onClick={handleNewResume}>
          <span className="nav-logo">⚡</span>
          <span className="nav-name">ResumeAI</span>
        </div>
        <div className="nav-steps">
          <span className={`nav-step ${step === "upload" ? "active" : ""} ${["template", "processing", "result"].includes(step) ? "done" : ""}`}>
            1. Upload
          </span>
          <span className="nav-divider">→</span>
          <span className={`nav-step ${step === "template" ? "active" : ""} ${["processing", "result"].includes(step) ? "done" : ""}`}>
            2. Template
          </span>
          <span className="nav-divider">→</span>
          <span className={`nav-step ${step === "processing" || step === "result" ? "active" : ""} ${step === "result" ? "done" : ""}`}>
            3. Generate
          </span>
        </div>
      </nav>

      {/* Error banner */}
      {error && (
        <div className="global-error animate-fadeIn">
          <span>⚠️ {error}</span>
          <button onClick={() => setError("")}>✕</button>
        </div>
      )}

      {/* Main content */}
      <main className="main-content">
        {step === "upload" && (
          <>
            {savedResume && showSavedResume && (
              <section className="saved-resume-panel animate-fadeIn">
                <div className="saved-resume-copy">
                  <span className="saved-resume-label">Saved resume</span>
                  <h2>{savedResume.name}</h2>
                  <p>
                    Use this master resume again and paste the next job
                    description.
                  </p>
                </div>
                <textarea
                  className="saved-jd-textarea"
                  placeholder="Paste the target job description here..."
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  rows={5}
                />
                <div className="saved-resume-actions">
                  <button
                    className="saved-primary-btn"
                    onClick={handleUseSavedResume}
                  >
                    Use saved resume
                  </button>
                  <button
                    className="saved-secondary-btn"
                    onClick={handleUploadNew}
                  >
                    Upload new
                  </button>
                </div>
              </section>
            )}
            {!showSavedResume && (
              <UploadSection
                onComplete={handleUploadComplete}
                isLoading={isLoading}
              />
            )}
          </>
        )}
        {step === "template" && (
          <TemplateSelector
            onSelect={handleTemplateSelect}
            isLoading={isLoading}
          />
        )}
        {step === "processing" && <ProcessingScreen status={generationStatus} />}
        {step === "result" && result && (
          <ResultScreen
            result={result}
            onNewResume={handleNewResume}
            onTryTemplate={handleTryTemplate}
          />
        )}
      </main>
    </div>
  );
}

export default App;
