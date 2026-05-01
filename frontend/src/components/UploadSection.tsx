import { useState, useRef, useCallback } from "react";
import "./UploadSection.css";

interface UploadSectionProps {
  onComplete: (
    resumeData: any,
    jobDescription: string,
    file?: File,
    rawText?: string
  ) => void;
  isLoading: boolean;
}

export default function UploadSection({
  onComplete,
  isLoading,
}: UploadSectionProps) {
  const [file, setFile] = useState<File | null>(null);
  const [resumeText, setResumeText] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [useTextInput, setUseTextInput] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile?.type === "application/pdf") {
      setFile(droppedFile);
      setError("");
    } else {
      setError("Please drop a PDF file.");
    }
  }, []);

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    if (selected) {
      if (selected.type !== "application/pdf") {
        setError("Only PDF files are supported.");
        return;
      }
      if (selected.size > 5 * 1024 * 1024) {
        setError("File too large. Maximum 5MB.");
        return;
      }
      setFile(selected);
      setError("");
    }
  };

  const handleSubmit = () => {
    if (!useTextInput && !file) {
      setError("Please upload your resume PDF.");
      return;
    }
    if (useTextInput && resumeText.trim().length < 50) {
      setError("Resume text is too short. Please provide more content.");
      return;
    }
    if (jobDescription.trim().length < 20) {
      setError("Please paste a complete job description.");
      return;
    }
    setError("");
    onComplete(
      null,
      jobDescription,
      useTextInput ? undefined : file!,
      useTextInput ? resumeText : undefined
    );
  };

  return (
    <div className="upload-section animate-fadeInUp">
      {/* Hero */}
      <div className="upload-hero">
        <div className="hero-badge">AI-Powered Resume Tailoring</div>
        <h1 className="hero-title">
          Craft the <span className="gradient-text">Perfect Resume</span> for
          Every Job
        </h1>
        <p className="hero-subtitle">
          Upload your master resume, paste the job description, and let AI
          optimize it for maximum impact.
        </p>
      </div>

      <div className="upload-grid">
        {/* Resume Upload Card */}
        <div className="upload-card">
          <div className="card-header">
            <span className="card-step">1</span>
            <h2>Your Master Resume</h2>
          </div>

          <div className="input-toggle">
            <button
              className={`toggle-btn ${!useTextInput ? "active" : ""}`}
              onClick={() => setUseTextInput(false)}
            >
              📄 Upload PDF
            </button>
            <button
              className={`toggle-btn ${useTextInput ? "active" : ""}`}
              onClick={() => setUseTextInput(true)}
            >
              ✍️ Paste Text
            </button>
          </div>

          {!useTextInput ? (
            <div
              className={`dropzone ${isDragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf"
                onChange={handleFileSelect}
                hidden
              />
              {file ? (
                <div className="file-info">
                  <div className="file-icon">✅</div>
                  <div className="file-name">{file.name}</div>
                  <div className="file-size">
                    {(file.size / 1024).toFixed(1)} KB
                  </div>
                  <button
                    className="remove-file"
                    onClick={(e) => {
                      e.stopPropagation();
                      setFile(null);
                    }}
                  >
                    Remove
                  </button>
                </div>
              ) : (
                <div className="dropzone-content">
                  <div className="dropzone-icon">📤</div>
                  <div className="dropzone-text">
                    <strong>Drag & drop your PDF here</strong>
                    <span>or click to browse</span>
                  </div>
                  <div className="dropzone-hint">PDF only, max 5MB</div>
                </div>
              )}
            </div>
          ) : (
            <textarea
              className="resume-textarea"
              placeholder="Paste your full resume text here..."
              value={resumeText}
              onChange={(e) => setResumeText(e.target.value)}
              rows={10}
            />
          )}
        </div>

        {/* Job Description Card */}
        <div className="upload-card">
          <div className="card-header">
            <span className="card-step">2</span>
            <h2>Target Job Description</h2>
          </div>
          <textarea
            className="jd-textarea"
            placeholder="Paste the complete job description here...&#10;&#10;Include the job title, requirements, responsibilities, and qualifications for the best results."
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            rows={14}
          />
          {jobDescription.length > 0 && (
            <div className="char-count">
              {jobDescription.length} characters
            </div>
          )}
        </div>
      </div>

      {error && <div className="error-message">{error}</div>}

      <button
        className={`submit-btn ${isLoading ? "loading" : ""}`}
        onClick={handleSubmit}
        disabled={isLoading}
      >
        {isLoading ? (
          <>
            <span className="spinner" /> Extracting Resume...
          </>
        ) : (
          <>Continue to Templates →</>
        )}
      </button>
    </div>
  );
}
