import { useDeferredValue, useEffect, useState } from "react";

import type {
  CreateMatterPayload,
  DraftStatus,
  FieldResult,
  LayoutTemplateSummary,
  MatterDetailResponse,
  MatterSummary,
  User,
} from "../lib/types";
import {
  buildPlaceholderChecklist,
  classNames,
  filterMatters,
  formatDateTime,
  shortPath,
  statusToneClass,
  templateStatusLabel,
} from "../lib/utils";
import { ConversationPanel } from "./conversation-panel";
import { DocumentsPanel } from "./documents-panel";
import { FieldEditorPanel } from "./field-editor-panel";
import { GroupedFieldsPanel } from "./grouped-fields-panel";
import { PlaceholderRail, type PlaceholderFilter } from "./placeholder-rail";
import { Button, InfoBanner, TabBar } from "./ui";

type WorkspaceTab = "conversation" | "fields" | "documents";

interface LawyerWorkspaceProps {
  user: User;
  matters: MatterSummary[];
  templates: LayoutTemplateSummary[];
  detail?: MatterDetailResponse;
  activeMatterId?: string;
  pendingAction?: string | null;
  error?: string | null;
  onSelectMatter: (matterId: string) => void;
  onCreateMatter: (payload: CreateMatterPayload) => Promise<void>;
  onSaveField: (field: FieldResult) => Promise<void>;
  onLogout: () => Promise<void>;
  onExtract: () => Promise<void>;
  onGenerateFollowUp: () => Promise<void>;
  onGenerateDraft: (status: DraftStatus) => Promise<void>;
  onDownloadDraft: (blobId: string) => Promise<void>;
}

export function LawyerWorkspace({
  user,
  matters,
  templates,
  detail,
  activeMatterId,
  pendingAction,
  error,
  onSelectMatter,
  onCreateMatter,
  onSaveField,
  onLogout,
  onExtract,
  onGenerateFollowUp,
  onGenerateDraft,
  onDownloadDraft,
}: LawyerWorkspaceProps) {
  const readyTemplates = templates.filter(
    (template) => template.schema_status === "ready" && ["approved", "approved_legacy"].includes(template.review_status ?? ""),
  );
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [tab, setTab] = useState<WorkspaceTab>("conversation");
  const [placeholderFilter, setPlaceholderFilter] = useState<PlaceholderFilter>("all");
  const [selectedPlaceholderKey, setSelectedPlaceholderKey] = useState<string>();
  const [fieldDrafts, setFieldDrafts] = useState<FieldResult[]>(detail?.fields ?? []);
  const [matterName, setMatterName] = useState("");
  const [matterTemplateId, setMatterTemplateId] = useState(readyTemplates[0]?.id ?? "");
  const [sourceEmail, setSourceEmail] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!matterTemplateId && readyTemplates[0]) {
      setMatterTemplateId(readyTemplates[0].id);
    }
  }, [matterTemplateId, readyTemplates]);

  useEffect(() => {
    setFieldDrafts(detail?.fields ?? []);
    const unresolved = detail?.fields.find((field) => field.status === "missing" || field.status === "ambiguous");
    setSelectedPlaceholderKey(unresolved?.key ?? detail?.template?.fields?.[0]?.key ?? detail?.template?.placeholders[0]?.key);
  }, [detail?.matter.id, detail?.summary.updated_at]);

  const filteredMatters = filterMatters(matters, deferredSearch);
  const activeDetail = detail
    ? {
        ...detail,
        fields: fieldDrafts,
      }
    : undefined;
  const checklist = buildPlaceholderChecklist(activeDetail);
  const selectedPlaceholder = (
    activeDetail?.template?.fields?.length ? activeDetail?.template?.fields : activeDetail?.template?.placeholders
  )?.find((placeholder) => placeholder.key === selectedPlaceholderKey);
  const selectedField = fieldDrafts.find((field) => field.key === selectedPlaceholderKey);
  const summary = activeDetail?.summary;

  async function handleCreateMatter() {
    setLocalError(null);
    try {
      await onCreateMatter({
        name: matterName,
        template_version_id: matterTemplateId,
        source_email: sourceEmail,
      });
      setMatterName("");
      setSourceEmail("");
    } catch (caught) {
      setLocalError(caught instanceof Error ? caught.message : "Could not create the matter.");
    }
  }

  async function handleSaveField(nextField: FieldResult) {
    setLocalError(null);
    try {
      setFieldDrafts((current) => current.map((field) => (field.key === nextField.key ? nextField : field)));
      await onSaveField(nextField);
    } catch (caught) {
      setLocalError(caught instanceof Error ? caught.message : "Could not save field decisions.");
    }
  }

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
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="section-label">Legal Operations</p>
                <h1 className="mt-2 text-2xl font-semibold text-ink-950">Matter Desk</h1>
              </div>
              <div className="rounded-2xl bg-ink-950 px-3 py-2 text-paper-50">
                <span className="font-mono text-xs uppercase tracking-[0.16em]">M&A</span>
              </div>
            </div>
            <div className="mt-5 rounded-3xl border border-ink-900/10 bg-paper-50 px-4 py-4">
              <p className="font-semibold text-ink-950">{user.name}</p>
              <p className="mt-1 text-sm text-ink-700">{user.role}</p>
              <Button className="mt-4" fullWidth variant="secondary" onClick={handleLogout}>
                Sign out
              </Button>
            </div>
          </div>

          <div className="mt-6 rounded-3xl border border-ink-900/10 bg-white/90 px-4 py-4">
            <p className="section-label">New Matter</p>
            <div className="mt-4 space-y-3">
              <input
                className="w-full rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-3 text-sm outline-none focus:border-seal-500"
                placeholder="Matter name"
                value={matterName}
                onChange={(event) => setMatterName(event.target.value)}
              />
              <select
                className="w-full rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-3 text-sm outline-none focus:border-seal-500"
                value={matterTemplateId}
                onChange={(event) => setMatterTemplateId(event.target.value)}
              >
                {readyTemplates.map((template) => (
                  <option key={template.id} value={template.id}>
                    {template.name}
                  </option>
                ))}
              </select>
              <textarea
                className="min-h-32 w-full rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-3 text-sm outline-none focus:border-seal-500"
                placeholder="Paste the source email"
                value={sourceEmail}
                onChange={(event) => setSourceEmail(event.target.value)}
              />
              <Button fullWidth onClick={handleCreateMatter} busy={pendingAction === "create"}>
                Create matter
              </Button>
            </div>
          </div>

          <div className="mt-6 flex-1 overflow-hidden">
            <div className="flex items-center justify-between gap-3">
              <p className="section-label">Matter History</p>
              <span className="font-mono text-xs text-ink-700/70">{filteredMatters.length}</span>
            </div>
            <input
              className="mt-3 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm outline-none focus:border-seal-500"
              placeholder="Search matters"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <div className="mt-3 space-y-2 overflow-y-auto pr-1">
              {filteredMatters.map((matter) => (
                <button
                  type="button"
                  key={matter.id}
                  onClick={() => onSelectMatter(matter.id)}
                  className={classNames(
                    "w-full rounded-3xl border px-4 py-3 text-left transition",
                    matter.id === activeMatterId
                      ? "border-ink-950/15 bg-ink-900/[0.04]"
                      : "border-transparent bg-white/60 hover:border-ink-900/10 hover:bg-white",
                  )}
                >
                  <p className="font-semibold text-ink-950">{matter.name}</p>
                  <p className="mt-1 text-sm text-ink-700">{matter.template_name}</p>
                  <div className="mt-3 flex items-center justify-between text-xs text-ink-700/70">
                    <span>{matter.unresolved_count} unresolved</span>
                    <span className="font-mono">{formatDateTime(matter.updated_at)}</span>
                  </div>
                </button>
              ))}
              {!filteredMatters.length && (
                <div className="rounded-3xl border border-dashed border-ink-900/10 bg-paper-50 px-4 py-6 text-sm text-ink-700">
                  No matter matches the current search.
                </div>
              )}
            </div>
          </div>
        </div>
      </aside>

      <main className="flex min-w-0 flex-col border-b border-ink-900/8 bg-[linear-gradient(180deg,rgba(255,255,255,0.85),rgba(255,255,255,0.65))] lg:border-b-0">
        <div className="border-b border-ink-900/8 px-6 py-5">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
            <div>
              <p className="section-label">Workspace</p>
              <h2 className="mt-2 text-3xl font-semibold text-ink-950">
                {summary?.name ?? "Select or create a matter"}
              </h2>
              <p className="mt-2 text-sm text-ink-700">
                {summary
                  ? `${summary.template_name} · updated ${formatDateTime(summary.updated_at)}`
                  : "Use the left rail to start a new M&A matter workspace."}
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-2xl border border-ink-900/10 bg-white px-4 py-3">
                <p className="section-label">Template</p>
                <p className="mt-2 text-sm font-semibold text-ink-950">{summary?.template_name ?? "None"}</p>
              </div>
              <div className="rounded-2xl border border-ink-900/10 bg-white px-4 py-3">
                <p className="section-label">Unresolved</p>
                <p className="mt-2 text-sm font-semibold text-ink-950">{summary?.unresolved_count ?? 0}</p>
              </div>
              <div className="rounded-2xl border border-ink-900/10 bg-white px-4 py-3">
                <p className="section-label">Follow-up</p>
                <p className="mt-2 text-sm font-semibold text-ink-950">
                  {summary?.follow_up_present ? "Drafted" : "Not drafted"}
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {(error || localError) && <InfoBanner tone="error">{error || localError}</InfoBanner>}
          {detail && (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <TabBar
                value={tab}
                onChange={(next) => setTab(next as WorkspaceTab)}
                tabs={[
                  { value: "conversation", label: "Conversation" },
                  { value: "fields", label: "Fields" },
                  { value: "documents", label: "Documents" },
                ]}
              />
              <div className="flex flex-wrap items-center gap-2 text-sm text-ink-700">
                <span className={classNames("rounded-full px-3 py-1", statusToneClass("green"))}>
                  {templateStatusLabel(detail.template)}
                </span>
                <span className="rounded-full bg-white px-3 py-1 font-mono text-xs text-ink-700">
                  {detail.template ? shortPath(detail.template.json_path) : "No template"}
                </span>
              </div>
            </div>
          )}

          {!detail && (
            <div className="panel-card flex h-full min-h-[30rem] items-center justify-center px-8 py-12 text-center">
              <div className="max-w-lg">
                <p className="section-label">No Active Matter</p>
                <h3 className="mt-3 text-3xl font-semibold text-ink-950">Create a workspace or pick one from the left rail</h3>
                <p className="mt-3 text-base leading-8 text-ink-700">
                  The lawyer workspace will show the conversation timeline, field controls, draft generation actions, and the live placeholder inspector here.
                </p>
              </div>
            </div>
          )}

          {detail && tab === "conversation" && <ConversationPanel history={detail.history} />}
          {detail && tab === "fields" && (
            <GroupedFieldsPanel
              template={detail.template!}
              fields={fieldDrafts}
              selectedKey={selectedPlaceholderKey}
              saving={pendingAction === "save-field"}
              onSelect={setSelectedPlaceholderKey}
              onSave={handleSaveField}
            />
          )}
          {detail && tab === "documents" && (
            <DocumentsPanel
              detail={detail}
              pendingAction={pendingAction}
              onExtract={onExtract}
              onGenerateFollowUp={onGenerateFollowUp}
              onGenerateDraft={onGenerateDraft}
              onDownloadDraft={onDownloadDraft}
            />
          )}
        </div>
      </main>

      <div className="bg-white/72 px-4 py-4">
        <PlaceholderRail
          items={checklist}
          filter={placeholderFilter}
          onFilterChange={setPlaceholderFilter}
          selectedKey={selectedPlaceholderKey}
          onSelect={setSelectedPlaceholderKey}
        />
      </div>
    </div>
  );
}
