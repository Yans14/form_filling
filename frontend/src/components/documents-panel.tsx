import { Button } from "./ui";
import { formatDateTime } from "../lib/utils";
import type { DraftStatus, MatterDetailResponse } from "../lib/types";

interface DocumentsPanelProps {
  detail: MatterDetailResponse;
  pendingAction?: string | null;
  onExtract: () => void;
  onGenerateFollowUp: () => void;
  onGenerateDraft: (status: DraftStatus) => void;
  onDownloadDraft: (blobId: string) => void;
}

function draftStatusLabel(status: DraftStatus): string {
  return status === "tracked" ? "tracked changes" : status;
}

export function DocumentsPanel({
  detail,
  pendingAction,
  onExtract,
  onGenerateFollowUp,
  onGenerateDraft,
  onDownloadDraft,
}: DocumentsPanelProps) {
  return (
    <div className="space-y-5">
      <div className="panel-card px-6 py-6">
        <p className="section-label">Matter Actions</p>
        <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-5">
          <Button busy={pendingAction === "extract"} onClick={onExtract}>
            Run extraction
          </Button>
          <Button busy={pendingAction === "follow-up"} onClick={onGenerateFollowUp} variant="secondary">
            Draft follow-up
          </Button>
          <Button busy={pendingAction === "preview"} onClick={() => onGenerateDraft("preview")} variant="secondary">
            Generate preview
          </Button>
          <Button busy={pendingAction === "tracked"} onClick={() => onGenerateDraft("tracked")} variant="secondary">
            Generate tracked changes
          </Button>
          <Button busy={pendingAction === "final"} onClick={() => onGenerateDraft("final")}>
            Generate final
          </Button>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="panel-card px-6 py-6">
          <p className="section-label">Internal Follow-up</p>
          <h2 className="mt-2 text-xl font-semibold text-ink-950">Drafted email</h2>
          <div className="mt-4 rounded-3xl border border-ink-900/10 bg-paper-50 px-5 py-5">
            <pre className="whitespace-pre-wrap font-sans text-sm leading-7 text-ink-800">
              {detail.follow_up_email || "No follow-up email has been drafted for this matter yet."}
            </pre>
          </div>
        </div>

        <div className="panel-card px-5 py-6">
          <p className="section-label">Source Email</p>
          <div className="mt-4 rounded-3xl border border-ink-900/10 bg-white px-4 py-4">
            <pre className="max-h-[20rem] overflow-y-auto whitespace-pre-wrap font-sans text-sm leading-7 text-ink-800">
              {detail.source_email}
            </pre>
          </div>
        </div>
      </div>

      <div className="panel-card px-6 py-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="section-label">Draft Versions</p>
            <h2 className="mt-2 text-xl font-semibold text-ink-950">Generated documents</h2>
          </div>
          <span className="font-mono text-xs text-ink-700">{detail.drafts.length} draft(s)</span>
        </div>
        <div className="mt-5 space-y-3">
          {detail.drafts.map((draft) => (
            <div
              key={draft.id}
              className="flex flex-col gap-3 rounded-3xl border border-ink-900/10 bg-paper-50 px-5 py-4 md:flex-row md:items-center md:justify-between"
            >
              <div>
                <p className="font-semibold text-ink-950">{draft.filename}</p>
                <p className="mt-1 text-sm text-ink-700">
                  {draftStatusLabel(draft.status)} · {formatDateTime(draft.created_at)}
                </p>
              </div>
              <Button variant="secondary" onClick={() => onDownloadDraft(draft.docx_blob_id)}>
                Download draft
              </Button>
            </div>
          ))}
          {!detail.drafts.length && (
            <div className="rounded-3xl border border-dashed border-ink-900/10 bg-white/60 px-5 py-8 text-center text-sm text-ink-700">
              No preview, tracked, or final drafts have been generated yet.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
