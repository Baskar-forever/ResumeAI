import { useState, useRef, useEffect } from "react";
import type { TemplateInfo } from "../utils/api";
import { getTemplates } from "../utils/api";
import "./TemplateSelector.css";

interface TemplateSelectorProps {
  onSelect: (templateId: string, customHtml?: string) => void;
  isLoading: boolean;
}

export default function TemplateSelector({
  onSelect,
  isLoading,
}: TemplateSelectorProps) {
  const [templates, setTemplates] = useState<TemplateInfo[]>([]);
  const [selected, setSelected] = useState<string>("classic");
  const [showCloner, setShowCloner] = useState(false);
  const [cloneFile, setCloneFile] = useState<File | null>(null);
  const [clonerLoading, setClonerLoading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getTemplates()
      .then(setTemplates)
      .catch(() => {
        // fallback templates if backend not up
        setTemplates([
          {
            id: "classic",
            name: "The Classic",
            description: "Clean, traditional, single-column layout.",
            best_for: ["Finance", "Enterprise"],
            ats_score: 5,
            font: "Georgia",
            accent_color: "#1a365d",
            preview_gradient:
              "linear-gradient(135deg, #1a365d 0%, #2d4a7c 100%)",
          },
          {
            id: "modern",
            name: "The Modern",
            description: "Two-column layout with teal sidebar.",
            best_for: ["Startups", "Marketing"],
            ats_score: 4,
            font: "Inter",
            accent_color: "#0d9488",
            preview_gradient:
              "linear-gradient(135deg, #0d9488 0%, #14b8a6 100%)",
          },
          {
            id: "developer",
            name: "The Developer",
            description: "Minimalist, monospace-inspired design.",
            best_for: ["Engineering", "DevOps"],
            ats_score: 5,
            font: "JetBrains Mono",
            accent_color: "#6366f1",
            preview_gradient:
              "linear-gradient(135deg, #1e293b 0%, #6366f1 100%)",
          },
        ]);
      });
  }, []);

  const handleGenerate = () => {
    onSelect(selected);
  };

  const handleCloneSelect = async () => {
    if (!cloneFile) return;
    setClonerLoading(true);
    try {
      const { cloneLayout } = await import("../utils/api");
      const html = await cloneLayout(cloneFile);
      onSelect("custom", html);
    } catch (e: any) {
      alert("Layout cloning failed: " + e.message);
    } finally {
      setClonerLoading(false);
    }
  };

  const atsStars = (score: number) => "★".repeat(score) + "☆".repeat(5 - score);

  return (
    <div className="template-section animate-fadeInUp">
      <div className="template-header">
        <h2 className="template-title">
          Choose Your <span className="gradient-text">Template</span>
        </h2>
        <p className="template-subtitle">
          Select a proven ATS-optimized template, or let AI clone a design you
          love.
        </p>
      </div>

      {/* Pre-built Templates */}
      <div className="templates-grid">
        {templates.map((t) => (
          <div
            key={t.id}
            className={`template-card ${selected === t.id && !showCloner ? "selected" : ""}`}
            onClick={() => {
              setSelected(t.id);
              setShowCloner(false);
            }}
          >
            <div
              className="template-preview"
              style={{ background: t.preview_gradient }}
            >
              <div className="preview-lines">
                <div className="preview-line name" />
                <div className="preview-line short" />
                <div className="preview-spacer" />
                <div className="preview-line full" />
                <div className="preview-line full" />
                <div className="preview-line medium" />
                <div className="preview-spacer" />
                <div className="preview-line full" />
                <div className="preview-line short" />
              </div>
            </div>
            <div className="template-info">
              <h3>{t.name}</h3>
              <p>{t.description}</p>
              <div className="template-tags">
                {t.best_for.map((tag) => (
                  <span key={tag} className="tag">
                    {tag}
                  </span>
                ))}
              </div>
              <div className="template-meta">
                <span className="ats-badge" title="ATS Compatibility Score">
                  ATS {atsStars(t.ats_score)}
                </span>
                <span className="font-badge">{t.font}</span>
              </div>
            </div>
            {selected === t.id && !showCloner && (
              <div className="selected-check">✓</div>
            )}
          </div>
        ))}

        {/* Clone Card */}
        <div
          className={`template-card clone-card ${showCloner ? "selected" : ""}`}
          onClick={() => setShowCloner(true)}
        >
          <div
            className="template-preview clone-preview"
            style={{
              background:
                "linear-gradient(135deg, #7c3aed 0%, #ec4899 100%)",
            }}
          >
            <div className="clone-icon">🪄</div>
            <div className="clone-label">AI Clone</div>
          </div>
          <div className="template-info">
            <h3>Clone a Design</h3>
            <p>
              Upload a resume image you love and AI will replicate its layout.
            </p>
            <div className="template-tags">
              <span className="tag magic">✨ Magic Feature</span>
            </div>
          </div>
          {showCloner && <div className="selected-check">✓</div>}
        </div>
      </div>

      {/* Clone Upload Zone */}
      {showCloner && (
        <div className="clone-upload animate-fadeIn">
          <div className="clone-upload-inner">
            <h3>Upload a Resume Design to Clone</h3>
            <p>PNG, JPG, or PDF — we'll analyze the layout with AI Vision</p>
            <div
              className="clone-dropzone"
              onClick={() => fileRef.current?.click()}
            >
              <input
                ref={fileRef}
                type="file"
                accept=".png,.jpg,.jpeg,.pdf,.webp"
                hidden
                onChange={(e) => setCloneFile(e.target.files?.[0] || null)}
              />
              {cloneFile ? (
                <div className="file-info">
                  <span>✅ {cloneFile.name}</span>
                  <button
                    className="remove-clone"
                    onClick={(e) => {
                      e.stopPropagation();
                      setCloneFile(null);
                    }}
                  >
                    Remove
                  </button>
                </div>
              ) : (
                <span>📤 Click or drag to upload a design</span>
              )}
            </div>
            {cloneFile && (
              <button
                className="submit-btn clone-btn"
                onClick={handleCloneSelect}
                disabled={clonerLoading}
              >
                {clonerLoading ? (
                  <>
                    <span className="spinner" /> Analyzing Layout...
                  </>
                ) : (
                  <>🪄 Clone & Generate Resume</>
                )}
              </button>
            )}
          </div>
        </div>
      )}

      {/* Generate Button (for pre-built templates) */}
      {!showCloner && (
        <button
          className="submit-btn generate-btn"
          onClick={handleGenerate}
          disabled={isLoading}
        >
          {isLoading ? (
            <>
              <span className="spinner" /> Generating...
            </>
          ) : (
            <>⚡ Generate Tailored Resume</>
          )}
        </button>
      )}
    </div>
  );
}
