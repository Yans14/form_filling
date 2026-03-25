import { useEffect, useMemo, useState } from "react";

import type { LayoutTemplateSummary, TemplateGroup, User } from "../lib/types";
import { classNames, formatDateTime, shortPath, templateStatusLabel } from "../lib/utils";
import { Button, InfoBanner } from "./ui";

interface AdminLayoutWorkspaceProps {
  user: User;
  templates: LayoutTemplateSummary[];
  pendingAction?: string | null;
  error?: string | null;
  onLogout: () => Promise<void>;
  onDownloadArtifact: (templateId: string, artifact: "docx" | "json") => Promise<void>;
  onSaveSchema: (templateId: string, payload: Partial<LayoutTemplateSummary>) => Promise<void>;
  onApproveSchema: (templateId: string) => Promise<void>;
}

function stringifyJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

export function AdminLayoutWorkspace({
  user,
  templates,
  pendingAction,
  error,
  onLogout,
  onDownloadArtifact,
  onSaveSchema,
  onApproveSchema,
}: AdminLayoutWorkspaceProps) {
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>(templates[0]?.id ?? "");
  const [localError, setLocalError] = useState<string | null>(null);
  const [templateNameDraft, setTemplateNameDraft] = useState("");
  const [groupsJson, setGroupsJson] = useState("[]");
  const [fieldsJson, setFieldsJson] = useState("[]");

  useEffect(() => {
    if (!selectedTemplateId && templates[0]) {
      setSelectedTemplateId(templates[0].id);
    }
  }, [selectedTemplateId, templates]);

  const selectedTemplate = templates.find((template) => template.id === selectedTemplateId) ?? templates[0];
  const orderedGroups = useMemo(
    () => [...(selectedTemplate?.groups ?? [])].sort((left, right) => left.order - right.order),
    [selectedTemplate],
  );

  useEffect(() => {
    if (!selectedTemplate) {
      setTemplateNameDraft("");
      setGroupsJson("[]");
      setFieldsJson("[]");
      return;
    }
    setTemplateNameDraft(selectedTemplate.name);
    setGroupsJson(stringifyJson(selectedTemplate.groups));
    setFieldsJson(stringifyJson(selectedTemplate.fields));
  }, [selectedTemplate]);

  async function handleLogout() {
    setLocalError(null);
    try {
      await onLogout();
    } catch (caught) {
      setLocalError(caught instanceof Error ? caught.message : "Could not sign out.");
    }
  }

  async function handleSaveSchema() {
    if (!selectedTemplate) {
      return;
    }
    setLocalError(null);
    try {
      await onSaveSchema(selectedTemplate.id, {
        template_name: templateNameDraft,
        groups: JSON.parse(groupsJson) as TemplateGroup[],
        fields: JSON.parse(fieldsJson) as LayoutTemplateSummary["fields"],
      } as Partial<LayoutTemplateSummary>);
    } catch (caught) {
      setLocalError(caught instanceof Error ? caught.message : "Could not save the reviewed schema.");
    }
  }

  async function handleApprove() {
    if (!selectedTemplate) {
      return;
    }
    setLocalError(null);
    try {
      await onApproveSchema(selectedTemplate.id);
    } catch (caught) {
      setLocalError(caught instanceof Error ? caught.message : "Could not approve the template.");
    }
  }

  return (
    <div className="shell-card grid min-h-[calc(100vh-2rem)] overflow-hidden lg:grid-cols-[290px_minmax(0,1fr)_360px]">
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
                  <p className="mt-1 text-sm text-ink-700">{template.placeholder_count} fields</p>
                  <p className="mt-2 font-mono text-[0.7rem] uppercase tracking-[0.16em] text-ink-700/60">
                    {template.review_status ?? templateStatusLabel(template)}
                  </p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </aside>

      <main className="flex min-w-0 flex-col bg-[linear-gradient(180deg,rgba(255,255,255,0.85),rgba(255,255,255,0.65))]">
        <div className="border-b border-ink-900/8 px-6 py-5">
          <p className="section-label">Schema Review</p>
          <h2 className="mt-2 text-3xl font-semibold text-ink-950">{selectedTemplate?.name ?? "No templates loaded"}</h2>
          <p className="mt-2 text-sm text-ink-700">
            Review detected clause groups, edit dependencies and options, and approve only after the generated schema matches the legal drafting intent.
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
              <div className="grid gap-4 md:grid-cols-4">
                <div className="panel-card px-5 py-5">
                  <p className="section-label">Review Status</p>
                  <p className="mt-2 text-xl font-semibold text-ink-950">{selectedTemplate.review_status ?? "unknown"}</p>
                </div>
                <div className="panel-card px-5 py-5">
                  <p className="section-label">Schema Version</p>
                  <p className="mt-2 text-xl font-semibold text-ink-950">{selectedTemplate.schema_version ?? "legacy"}</p>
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

              <div className="panel-card px-6 py-5">
                <p className="section-label">Template Metadata</p>
                <label className="mt-3 block">
                  <span className="section-label">Template name</span>
                  <input
                    className="mt-2 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm outline-none focus:border-seal-500"
                    value={templateNameDraft}
                    onChange={(event) => setTemplateNameDraft(event.target.value)}
                  />
                </label>
              </div>

              <div className="panel-card overflow-hidden">
                <div className="border-b border-ink-900/8 px-6 py-5">
                  <p className="section-label">Detected Group Tree</p>
                  <h3 className="mt-2 text-xl font-semibold text-ink-950">Clause structure</h3>
                </div>
                <div className="space-y-3 px-6 py-5">
                  {orderedGroups
                    .filter((group) => group.id !== "group_root")
                    .map((group) => (
                      <div key={group.id} className="rounded-3xl border border-ink-900/10 bg-paper-50 px-4 py-4">
                        <div className="flex items-center justify-between gap-3">
                          <div>
                            <p className="font-semibold text-ink-950">{group.label}</p>
                            <p className="mt-1 text-xs uppercase tracking-[0.14em] text-ink-700/60">{group.kind}</p>
                          </div>
                          <p className="font-mono text-xs text-ink-700/70">{group.field_keys.length} fields</p>
                        </div>
                        {group.description && <p className="mt-3 text-sm leading-7 text-ink-700">{group.description}</p>}
                        {group.clause_preview && (
                          <pre className="mt-3 overflow-x-auto rounded-2xl bg-white px-4 py-3 text-xs leading-6 text-ink-800">
                            {group.clause_preview}
                          </pre>
                        )}
                      </div>
                    ))}
                </div>
              </div>

              <div className="grid gap-4 xl:grid-cols-2">
                <div className="panel-card px-6 py-5">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="section-label">Groups JSON</p>
                      <p className="mt-1 text-sm text-ink-700">Use this for advanced split, merge, and hierarchy edits.</p>
                    </div>
                    <span className="font-mono text-xs text-ink-700/70">{selectedTemplate.groups.length} groups</span>
                  </div>
                  <textarea
                    className="mt-4 min-h-[24rem] w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 font-mono text-xs leading-6 outline-none focus:border-seal-500"
                    value={groupsJson}
                    onChange={(event) => setGroupsJson(event.target.value)}
                  />
                </div>

                <div className="panel-card px-6 py-5">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="section-label">Fields JSON</p>
                      <p className="mt-1 text-sm text-ink-700">Edit modes, options, exclusivity, dependencies, and render targets here.</p>
                    </div>
                    <span className="font-mono text-xs text-ink-700/70">{selectedTemplate.fields.length} fields</span>
                  </div>
                  <textarea
                    className="mt-4 min-h-[24rem] w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 font-mono text-xs leading-6 outline-none focus:border-seal-500"
                    value={fieldsJson}
                    onChange={(event) => setFieldsJson(event.target.value)}
                  />
                </div>
              </div>

              <div className="panel-card overflow-hidden">
                <div className="border-b border-ink-900/8 px-6 py-5">
                  <p className="section-label">Detection Candidates</p>
                  <h3 className="mt-2 text-xl font-semibold text-ink-950">Candidate excerpts</h3>
                </div>
                <div className="space-y-3 px-6 py-5">
                  {(selectedTemplate.detection_candidates ?? []).slice(0, 12).map((candidate, index) => (
                    <div key={`${candidate.candidate_id ?? index}`} className="rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-4 text-sm text-ink-800">
                      <div className="flex flex-wrap items-center gap-3">
                        <span className="font-mono text-xs uppercase tracking-[0.14em] text-ink-700/60">
                          {String(candidate.strategy ?? "candidate")}
                        </span>
                        <span className="font-mono text-xs text-ink-700/70">{String(candidate.location ?? "")}</span>
                        {candidate.highlighted ? (
                          <span className="rounded-full bg-warning-50 px-3 py-1 text-xs font-semibold text-warning-600">Highlighted</span>
                        ) : null}
                      </div>
                      <p className="mt-3 leading-7">{String(candidate.span_text ?? "")}</p>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </main>

      <aside className="border-t border-ink-900/8 bg-white/72 px-5 py-5 lg:border-l lg:border-t-0">
        {selectedTemplate && (
          <div className="panel-card flex h-full flex-col px-5 py-5">
            <p className="section-label">Review Actions</p>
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
                <p className="font-semibold text-ink-950">Status</p>
                <p className="mt-1 text-base font-semibold text-ink-950">{templateStatusLabel(selectedTemplate)}</p>
              </div>
            </div>
            <div className="mt-6 space-y-3">
              <Button fullWidth busy={pendingAction === "save-schema"} onClick={handleSaveSchema}>
                Save review
              </Button>
              <Button fullWidth busy={pendingAction === "approve-schema"} onClick={handleApprove}>
                Approve schema
              </Button>
              <Button
                fullWidth
                variant="secondary"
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
