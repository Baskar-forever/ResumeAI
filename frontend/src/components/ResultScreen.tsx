import { useEffect, useState } from "react";
import type { GenerateResult } from "../utils/api";
import { downloadPdf } from "../utils/api";
import "./ResultScreen.css";

interface ResultScreenProps {
  result: GenerateResult;
  onNewResume: () => void;
  onTryTemplate: () => void;
}

export default function ResultScreen({
  result,
  onNewResume,
  onTryTemplate,
}: ResultScreenProps) {
  const [scoreAnimated, setScoreAnimated] = useState(0);
  const [downloaded, setDownloaded] = useState(false);

  useEffect(() => {
    // Animate score counting up
    let current = 0;
    const target = result.match_score;
    const step = target / 40;
    const interval = setInterval(() => {
      current += step;
      if (current >= target) {
        current = target;
        clearInterval(interval);
      }
      setScoreAnimated(Math.round(current));
    }, 25);
    return () => clearInterval(interval);
  }, [result.match_score]);

  const scoreColor =
    result.match_score >= 80
      ? "#10b981"
      : result.match_score >= 60
        ? "#f59e0b"
        : "#f43f5e";

  const circumference = 2 * Math.PI * 45;
  const offset = circumference - (scoreAnimated / 100) * circumference;

  const handleDownload = () => {
    downloadPdf(result.pdf_base64, "tailored_resume.pdf");
    setDownloaded(true);
    setTimeout(() => setDownloaded(false), 3000);
  };

  return (
    <div className="result-screen animate-fadeInUp">
      <div className="result-header">
        <h2>
          Your Resume is <span className="gradient-text">Ready!</span>
        </h2>
        <p>AI-optimized and tailored for your target role</p>
      </div>

      <div className="result-grid">
        {/* Match Score */}
        <div className="score-card">
          <div className="score-circle">
            <svg viewBox="0 0 100 100" className="score-svg">
              <circle
                cx="50"
                cy="50"
                r="45"
                fill="none"
                stroke="rgba(255,255,255,0.06)"
                strokeWidth="6"
              />
              <circle
                cx="50"
                cy="50"
                r="45"
                fill="none"
                stroke={scoreColor}
                strokeWidth="6"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={offset}
                transform="rotate(-90 50 50)"
                style={{ transition: "stroke-dashoffset 1s ease" }}
              />
            </svg>
            <div className="score-value">
              <span className="score-number" style={{ color: scoreColor }}>
                {scoreAnimated}%
              </span>
              <span className="score-label">Match</span>
            </div>
          </div>
          <p className="score-desc">
            {result.match_score >= 80
              ? "Excellent match! Your resume is well-aligned with this role."
              : result.match_score >= 60
                ? "Good match. Consider addressing the missing keywords below."
                : "Fair match. Review the suggestions to improve your fit."}
          </p>
        </div>

        {/* Keywords Analysis */}
        <div className="keywords-card">
          <h3>Keyword Analysis</h3>
          
          {result.matched_keywords.length > 0 && (
            <div className="keyword-group">
              <h4 className="keyword-group-title matched">
                ✅ Matched ({result.matched_keywords.length})
              </h4>
              <div className="keyword-tags">
                {result.matched_keywords.map((kw) => (
                  <span key={kw} className="keyword-tag matched">
                    {kw}
                  </span>
                ))}
              </div>
            </div>
          )}

          {result.missing_keywords.length > 0 && (
            <div className="keyword-group">
              <h4 className="keyword-group-title missing">
                ❌ Missing ({result.missing_keywords.length})
              </h4>
              <div className="keyword-tags">
                {result.missing_keywords.map((kw) => (
                  <span key={kw} className="keyword-tag missing">
                    {kw}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Suggestions */}
      {result.suggestions.length > 0 && (
        <div className="suggestions-card">
          <h3>💡 Improvement Suggestions</h3>
          <ul>
            {result.suggestions.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Action Buttons */}
      <div className="result-actions">
        <button
          className={`download-btn ${downloaded ? "downloaded" : ""}`}
          onClick={handleDownload}
        >
          {downloaded ? "✅ Downloaded!" : "📥 Download PDF"}
        </button>
        <button className="secondary-btn" onClick={onTryTemplate}>
          🎨 Try Another Template
        </button>
        <button className="secondary-btn" onClick={onNewResume}>
          📄 New Resume
        </button>
      </div>
    </div>
  );
}
