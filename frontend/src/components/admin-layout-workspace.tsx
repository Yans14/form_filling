import { useEffect, useState } from "react";

import type { LayoutTemplateSummary, User } from "../lib/types";
import { classNames, formatDateTime, shortPath, templateStatusLabel } from "../lib/utils";
import { Button, InfoBanner } from "./ui";

interface AdminLayoutWorkspaceProps {
  user: User;
  templates: LayoutTemplateSummary[];
  pendingAction?: string | null;
  error?: string | null;
  onLogout: () => Promise<void>;
  onDownloadArtifact: (templateId: string, artifact: "docx" | "json") => Promise<void>;
}

export function AdminLayoutWorkspace({
  user,
  templates,
  pendingAction,
  error,
  onLogout,
  onDownloadArtifact,
}: AdminLayoutWorkspaceProps) {
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>(templates[0]?.id ?? "");
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedTemplateId && templates[0]) {
      setSelectedTemplateId(templates[0].id);
    }
  }, [selectedTemplateId, templates]);

  const selectedTemplate = templates.find((template) => template.id === selectedTemplateId) ?? templates[0];

  async function handleLogout() {
    setLocalError(null);
    try {
      await onLogout();
    } catch (caught) {
      setLocalError(caught instanceof Error ? caught.message : "Could not sign out.");
    }
  }

  return (
    <div className="shell-card grid min-h-[calc(100vh-2rem)] overflow-hidden lg:grid-cols-[290px_minmax(0,1fr)_320px]">
      <aside className="border-b border-ink-900/8 bg-white/80 lg:border-b-0 lg:border-r">
        <div className="flex h-full flex-col px-5 py-6">
          <div>
            <p className="section-label">Admin Registry</p>
            <h1 className="mt-2 text-2xl font-semibold text-ink-950">Layout Control</h1>
            <div className="mt-5 rounded-3xl border border-ink-900/10 bg-paper-50 px-4 py-4">
              <p className="font-semibold text-ink-950">{user.name}</p>
              <p className="mt-1 text-sm text-ink-700">{user.role}</p>
              <Button className="mt-4" fullWidth variant="secondary" onClick={handleLogout}>
                Sign out
              </Button>
            </div>
          </div>

          <div className="mt-6 flex-1 overflow-hidden">
            <div className="flex items-center justify-between gap-3">
              <p className="section-label">Templates</p>
              <span className="font-mono text-xs text-ink-700/70">{templates.length}</span>
            </div>
            <div className="mt-3 space-y-2 overflow-y-auto pr-1">
              {templates.map((template) => (
                <button
                  type="button"
                  key={template.id}
                  onClick={() => setSelectedTemplateId(template.id)}
                  className={classNames(
                    "w-full rounded-3xl border px-4 py-3 text-left transition",
                    template.id === selectedTemplate?.id
                      ? "border-ink-950/15 bg-ink-900/[0.04]"
                      : "border-transparent bg-white/60 hover:border-ink-900/10 hover:bg-white",
                  )}
                >
                  <p className="font-semibold text-ink-950">{template.name}</p>
                  <p className="mt-1 text-sm text-ink-700">{template.placeholder_count} placeholders</p>
                  <p className="mt-2 font-mono text-[0.7rem] uppercase tracking-[0.16em] text-ink-700/60">
                    {templateStatusLabel(template)}
                  </p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </aside>

      <main className="flex min-w-0 flex-col bg-[linear-gradient(180deg,rgba(255,255,255,0.85),rgba(255,255,255,0.65))]">
        <div className="border-b border-ink-900/8 px-6 py-5">
          <p className="section-label">Layout Registry</p>
          <h2 className="mt-2 text-3xl font-semibold text-ink-950">{selectedTemplate?.name ?? "No templates loaded"}</h2>
          <p className="mt-2 text-sm text-ink-700">
            Read-only inspection of template JSON health, placeholder metadata, and downloadable artifacts in the `layout/` folder.
          </p>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {(error || localError) && <InfoBanner tone="error">{error || localError}</InfoBanner>}
          {!selectedTemplate && (
            <div className="panel-card flex items-center justify-center px-8 py-12 text-center text-ink-700">
              Drop a `.docx` file into `layout/` and restart the backend to populate the registry.
            </div>
          )}
          {selectedTemplate && (
            <>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="panel-card px-5 py-5">
                  <p className="section-label">Schema Status</p>
                  <p className="mt-2 text-xl font-semibold text-ink-950">{templateStatusLabel(selectedTemplate)}</p>
                </div>
                <div className="panel-card px-5 py-5">
                  <p className="section-label">Metadata Source</p>
                  <p className="mt-2 text-xl font-semibold text-ink-950">{selectedTemplate.metadata_source ?? "unknown"}</p>
                </div>
                <div className="panel-card px-5 py-5">
                  <p className="section-label">Updated</p>
                  <p className="mt-2 text-xl font-semibold text-ink-950">{formatDateTime(selectedTemplate.updated_at)}</p>
                </div>
              </div>

              {selectedTemplate.error && <InfoBanner tone="error">{selectedTemplate.error}</InfoBanner>}

              <div className="panel-card overflow-hidden">
                <div className="border-b border-ink-900/8 px-6 py-5">
                  <p className="section-label">Placeholder Preview</p>
                  <h3 className="mt-2 text-xl font-semibold text-ink-950">Schema-driven fields</h3>
                </div>
                <div className="overflow-x-auto px-2 py-2">
                  <table className="min-w-full border-separate border-spacing-y-2">
                    <thead>
                      <tr className="text-left text-xs uppercase tracking-[0.16em] text-ink-700/60">
                        <th className="px-4 py-2">Label</th>
                        <th className="px-4 py-2">Mode</th>
                        <th className="px-4 py-2">Kind</th>
                        <th className="px-4 py-2">Options</th>
                        <th className="px-4 py-2">Description</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedTemplate.placeholders.map((placeholder) => (
                        <tr key={placeholder.key} className="rounded-2xl bg-paper-50 text-sm text-ink-900">
                          <td className="px-4 py-4 font-semibold">{placeholder.label}</td>
                          <td className="px-4 py-4">{placeholder.input_mode}</td>
                          <td className="px-4 py-4">{placeholder.kind}</td>
                          <td className="px-4 py-4">{placeholder.options.join(" | ") || "None"}</td>
                          <td className="px-4 py-4">{placeholder.description}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </main>

      <aside className="border-t border-ink-900/8 bg-white/72 px-5 py-5 lg:border-l lg:border-t-0">
        {selectedTemplate && (
          <div className="panel-card flex h-full flex-col px-5 py-5">
            <p className="section-label">Template Summary</p>
            <div className="mt-4 space-y-4 text-sm text-ink-800">
              <div>
                <p className="font-semibold text-ink-950">Docx artifact</p>
                <p className="mt-1 font-mono text-xs text-ink-700/70">{shortPath(selectedTemplate.docx_path)}</p>
              </div>
              <div>
                <p className="font-semibold text-ink-950">JSON artifact</p>
                <p className="mt-1 font-mono text-xs text-ink-700/70">{shortPath(selectedTemplate.json_path)}</p>
              </div>
              <div>
                <p className="font-semibold text-ink-950">Placeholder count</p>
                <p className="mt-1 text-2xl font-semibold text-ink-950">{selectedTemplate.placeholder_count}</p>
              </div>
            </div>
            <div className="mt-6 space-y-3">
              <Button
                fullWidth
                busy={pendingAction === "download-docx"}
                onClick={() => onDownloadArtifact(selectedTemplate.id, "docx")}
              >
                Download DOCX
              </Button>
              <Button
                fullWidth
                variant="secondary"
                busy={pendingAction === "download-json"}
                onClick={() => onDownloadArtifact(selectedTemplate.id, "json")}
              >
                Download JSON
              </Button>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
