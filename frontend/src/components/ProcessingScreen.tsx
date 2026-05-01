import { useEffect, useState } from "react";
import type { GenerationStatus } from "../utils/api";
import "./ProcessingScreen.css";

const steps = [
  { stage: "analyzing_jd", icon: "1", text: "Analyzing job description..." },
  {
    stage: "optimizing_resume",
    icon: "2",
    text: "Optimizing your content with AI...",
  },
  { stage: "rendering_template", icon: "3", text: "Applying template design..." },
  { stage: "generating_pdf", icon: "4", text: "Generating your PDF..." },
  { stage: "complete", icon: "5", text: "Finalizing..." },
];

const tips = [
  "Tip: Quantified achievements get more recruiter attention.",
  "Tip: Many resumes are rejected by ATS before a human sees them.",
  "Tip: Tailoring your resume for each job increases interview chances.",
  "Tip: Action verbs like Led, Built, and Optimized make bullets stronger.",
  "Tip: Recruiters scan resumes quickly, so clarity matters.",
];

interface ProcessingScreenProps {
  status: GenerationStatus | null;
}

export default function ProcessingScreen({ status }: ProcessingScreenProps) {
  const [tipIndex, setTipIndex] = useState(0);
  const currentStep = Math.max(
    0,
    steps.findIndex((step) => step.stage === status?.stage)
  );
  const progress = status?.progress ?? 5;

  useEffect(() => {
    const tipInterval = setInterval(() => {
      setTipIndex((prev) => (prev + 1) % tips.length);
    }, 4000);
    return () => clearInterval(tipInterval);
  }, []);

  return (
    <div className="processing-screen animate-fadeIn">
      <div className="processing-card">
        <div className="orb-container">
          <div className="orb" />
          <div className="orb-ring" />
          <div className="orb-ring ring-2" />
        </div>

        <h2 className="processing-title">Crafting Your Resume</h2>
        <p className="processing-subtitle">
          Our AI is optimizing your resume for maximum impact
        </p>

        <div className="steps-list">
          {steps.map((step, i) => (
            <div
              key={step.stage}
              className={`step-item ${i < currentStep ? "done" : ""} ${i === currentStep ? "active" : ""} ${i > currentStep ? "pending" : ""}`}
            >
              <span className="step-icon">{i < currentStep ? "OK" : step.icon}</span>
              <span className="step-text">
                {i === currentStep && status?.message ? status.message : step.text}
              </span>
              {i === currentStep && <span className="step-spinner" />}
            </div>
          ))}
        </div>

        <div className="progress-container">
          <div className="progress-bar">
            <div className="progress-fill" style={{ width: `${progress}%` }} />
          </div>
          <span className="progress-pct">{Math.round(progress)}%</span>
        </div>

        <div className="tip-container">
          <p className="tip-text" key={tipIndex}>
            {tips[tipIndex]}
          </p>
        </div>
      </div>
    </div>
  );
}
