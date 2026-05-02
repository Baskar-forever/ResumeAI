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
    const target = result.real_score;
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
  }, [result.real_score]);

  const scoreColor =
    result.real_score >= 80
      ? "#10b981"
      : result.real_score >= 60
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
              <span className="score-label">Real Score</span>
            </div>
          </div>
          <p className="score-desc">
            {result.real_score >= 80
              ? "Excellent match! Your resume is well-aligned with this role."
              : result.real_score >= 60
                ? "Good match. Consider addressing the missing keywords below."
                : "Fair match. Review the suggestions to improve your fit."}
          </p>
          <div className="score-metrics">
            <div className="score-metric">
              <span>Keyword score</span>
              <strong>{result.evaluation.keyword_score}%</strong>
            </div>
            <div className="score-metric">
              <span>Semantic score</span>
              <strong>{result.evaluation.semantic_score}%</strong>
            </div>
            <div className="score-metric">
              <span>LLM self-score</span>
              <strong>{result.llm_score}%</strong>
            </div>
          </div>
        </div>

        <div className="keywords-card">
          <h3>Explainable Evaluation</h3>
          <div className="evaluation-strip">
            <div className="evaluation-pill">
              <span>Summary</span>
              <strong>{result.evaluation.summary_semantic_score}%</strong>
            </div>
            <div className="evaluation-pill">
              <span>Experience</span>
              <strong>{result.evaluation.experience_semantic_score}%</strong>
            </div>
            <div className="evaluation-pill">
              <span>Semantic method</span>
              <strong>
                {result.evaluation.semantic_method === "azure_openai_embeddings"
                  ? "Embeddings"
                  : "Fallback"}
              </strong>
            </div>
          </div>
          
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

      {(result.changes.updated_summary ||
        result.changes.updated_bullets.length > 0 ||
        result.changes.added_keywords.length > 0 ||
        result.changes.reordered_skills.length > 0) && (
        <div className="changes-card">
          <h3>What Changed</h3>

          {result.changes.updated_summary && (
            <div className="change-block">
              <div className="change-header">
                <span className="change-badge modified">Modified</span>
                <strong>Profile Summary</strong>
              </div>
              <div className="change-copy">
                <p className="change-before">{result.changes.updated_summary.before}</p>
                <p className="change-after">{result.changes.updated_summary.after}</p>
              </div>
            </div>
          )}

          {result.changes.updated_bullets.length > 0 && (
            <div className="change-block">
              <div className="change-header">
                <strong>Updated Bullets</strong>
              </div>
              <div className="change-list">
                {result.changes.updated_bullets.map((change, index) => (
                  <div
                    key={`${change.context}-${index}`}
                    className={`change-item ${change.change_type}`}
                  >
                    <div className="change-meta">
                      <span className={`change-badge ${change.change_type}`}>
                        {change.change_type === "added" ? "Added" : "Modified"}
                      </span>
                      <strong>{change.context}</strong>
                    </div>
                    {change.before && <p className="change-before">{change.before}</p>}
                    <p className="change-after">{change.after}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.changes.added_keywords.length > 0 && (
            <div className="change-block">
              <div className="change-header">
                <strong>New JD Keywords Added</strong>
              </div>
              <div className="keyword-tags">
                {result.changes.added_keywords.map((keyword) => (
                  <span key={keyword} className="keyword-tag added">
                    {keyword}
                  </span>
                ))}
              </div>
            </div>
          )}

          {result.changes.reordered_skills.length > 0 && (
            <div className="change-block">
              <div className="change-header">
                <strong>Reordered Skills</strong>
              </div>
              <div className="reorder-list">
                {result.changes.reordered_skills.map((change) => (
                  <div key={`${change.skill}-${change.to_position}`} className="reorder-item">
                    <span>{change.skill}</span>
                    <strong>
                      {change.from_position} → {change.to_position}
                    </strong>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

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
