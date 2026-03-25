import { useEffect, useState } from "react";

import type { FieldResult, PlaceholderDefinition } from "../lib/types";
import { Button } from "./ui";

function toDateInputValue(value: string): string {
  if (!value) {
    return "";
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return value;
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  return parsed.toISOString().slice(0, 10);
}

const statusOptions: FieldResult["status"][] = [
  "filled",
  "ambiguous",
  "missing",
  "confirmed",
  "manual_override",
];

function parseChooseFillValue(placeholder: PlaceholderDefinition, value: string): { option: string; fill: string } {
  const normalized = String(value ?? "").trim();
  for (const option of [...placeholder.options].sort((left, right) => right.length - left.length)) {
    if (normalized.toLowerCase() === option.toLowerCase()) {
      return { option, fill: "" };
    }
    const prefix = `${option.toLowerCase()} `;
    if (normalized.toLowerCase().startsWith(prefix)) {
      return {
        option,
        fill: normalized.slice(option.length).trim(),
      };
    }
  }
  return { option: "", fill: normalized };
}

function buildChooseFillValue(option: string, fill: string): string {
  return [option.trim(), fill.trim()].filter(Boolean).join(" ").trim();
}

function parsePartyListValue(valuePayload: Record<string, unknown> | undefined, value: string): string[] {
  const payloadParties = Array.isArray(valuePayload?.parties)
    ? valuePayload.parties
        .map((item) => {
          if (!item || typeof item !== "object") {
            return "";
          }
          return String((item as { legal_name?: string }).legal_name ?? "").trim();
        })
        .filter(Boolean)
    : [];
  if (payloadParties.length) {
    return payloadParties;
  }
  return String(value ?? "")
    .split(";")
    .map((item) => item.trim())
    .filter(Boolean);
}

function isFieldComplete(placeholder: PlaceholderDefinition, draft: FieldResult): boolean {
  const normalized = String(draft.value ?? "").trim();
  if (placeholder.input_mode === "toggle") {
    return "enabled" in (draft.value_payload ?? {});
  }
  if (placeholder.input_mode === "party_list") {
    return parsePartyListValue(draft.value_payload, draft.value).length > 0;
  }
  if (!normalized) {
    return false;
  }
  if (placeholder.input_mode !== "choose_fill") {
    return true;
  }
  const parsed = parseChooseFillValue(placeholder, normalized);
  return Boolean(parsed.option && parsed.fill.trim());
}

interface FieldEditorPanelProps {
  placeholder?: PlaceholderDefinition;
  field?: FieldResult;
  saving?: boolean;
  onSave: (nextField: FieldResult) => void;
}

export function FieldEditorPanel({ placeholder, field, saving = false, onSave }: FieldEditorPanelProps) {
  const [draft, setDraft] = useState<FieldResult | null>(field ?? null);

  useEffect(() => {
    setDraft(field ?? null);
  }, [field]);

  if (!placeholder || !draft) {
    return (
      <div className="panel-card flex h-full items-center justify-center px-8 py-12 text-center text-ink-700">
        Select a placeholder from the right rail to review its value, evidence, and drafting status.
      </div>
    );
  }

  const currentValue = draft.value ?? "";
  const toggleEnabled = Boolean((draft.value_payload ?? {}).enabled);
  const partyListValue = parsePartyListValue(draft.value_payload, currentValue).join("\n");
  const chooseOptions = placeholder.input_mode === "choose" ? ["", ...placeholder.options] : [];
  const nextOptions =
    placeholder.input_mode === "choose" && currentValue && !chooseOptions.includes(currentValue)
      ? [...chooseOptions, currentValue]
      : chooseOptions;
  const chooseFill = placeholder.input_mode === "choose_fill" ? parseChooseFillValue(placeholder, currentValue) : null;
  const chooseFillOptions =
    placeholder.input_mode === "choose_fill"
      ? ["", ...placeholder.options, ...(chooseFill?.option && !placeholder.options.includes(chooseFill.option) ? [chooseFill.option] : [])]
      : [];

  return (
    <div className="panel-card h-full overflow-y-auto px-6 py-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="section-label">Field Review</p>
          <h2 className="mt-2 text-2xl font-semibold text-ink-950">{placeholder.label}</h2>
          <p className="mt-2 max-w-2xl text-sm leading-7 text-ink-700">{placeholder.description}</p>
        </div>
        <div className="rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-3 text-right">
          <p className="font-mono text-[0.7rem] uppercase tracking-[0.14em] text-ink-700/60">Confidence</p>
          <p className="mt-1 text-2xl font-semibold text-ink-950">{draft.confidence}%</p>
        </div>
      </div>

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-4">
          <p className="section-label">Input Mode</p>
          <p className="mt-2 text-sm font-semibold text-ink-900">{placeholder.input_mode}</p>
        </div>
        <div className="rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-4">
          <p className="section-label">Kind</p>
          <p className="mt-2 text-sm font-semibold text-ink-900">{placeholder.kind}</p>
        </div>
        <div className="rounded-2xl border border-ink-900/10 bg-paper-50 px-4 py-4">
          <p className="section-label">Found</p>
          <p className="mt-2 text-sm font-semibold text-ink-900">{draft.found ? "Yes" : "No"}</p>
        </div>
      </div>

      <div className="mt-6 space-y-5">
        <label className="block">
          <span className="section-label">Value</span>
          {placeholder.input_mode === "toggle" ? (
            <label className="mt-2 flex items-center gap-3 rounded-2xl border border-ink-900/10 bg-white px-4 py-4 text-sm text-ink-950">
              <input
                type="checkbox"
                checked={toggleEnabled}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    value: event.target.checked ? "Included" : "",
                    value_payload: { enabled: event.target.checked },
                  })
                }
              />
              <span>Include this clause</span>
            </label>
          ) : placeholder.input_mode === "party_list" ? (
            <textarea
              className="mt-2 min-h-28 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
              value={partyListValue}
              onChange={(event) => {
                const parties = event.target.value
                  .split("\n")
                  .map((item) => item.trim())
                  .filter(Boolean);
                setDraft({
                  ...draft,
                  value: parties.join("; "),
                  value_payload: {
                    parties: parties.map((legal_name) => ({ legal_name })),
                  },
                });
              }}
            />
          ) : placeholder.input_mode === "choose" ? (
            <select
              className="mt-2 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
              value={currentValue}
              onChange={(event) => setDraft({ ...draft, value: event.target.value })}
            >
              {nextOptions.map((option) => (
                <option key={option || "__empty__"} value={option}>
                  {option || "Select an option"}
                </option>
              ))}
            </select>
          ) : placeholder.input_mode === "choose_fill" ? (
            <div className="mt-2 grid gap-3 md:grid-cols-[220px_minmax(0,1fr)]">
              <select
                aria-label="Choice"
                className="w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
                value={chooseFill?.option ?? ""}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    value: buildChooseFillValue(event.target.value, chooseFill?.fill ?? ""),
                    value_payload: { option: event.target.value, fill: chooseFill?.fill ?? "" },
                  })
                }
              >
                {chooseFillOptions.map((option) => (
                  <option key={option || "__empty__"} value={option}>
                    {option || "Select an option"}
                  </option>
                ))}
              </select>
              <input
                type="text"
                aria-label={placeholder.fill_label || "Value"}
                className="w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
                value={chooseFill?.fill ?? ""}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    value: buildChooseFillValue(chooseFill?.option ?? "", event.target.value),
                    value_payload: { option: chooseFill?.option ?? "", fill: event.target.value },
                  })
                }
              />
            </div>
          ) : placeholder.kind === "date" ? (
            <input
              type="date"
              className="mt-2 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
              value={toDateInputValue(currentValue)}
              onChange={(event) => setDraft({ ...draft, value: event.target.value })}
            />
          ) : (
            <input
              type="text"
              className="mt-2 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
              value={currentValue}
              onChange={(event) => setDraft({ ...draft, value: event.target.value })}
            />
          )}
        </label>

        <label className="block">
          <span className="section-label">Status</span>
          <select
            className="mt-2 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
            value={draft.status}
            onChange={(event) => setDraft({ ...draft, status: event.target.value as FieldResult["status"] })}
          >
            {statusOptions.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="section-label">Evidence Quote</span>
          <textarea
            className="mt-2 min-h-28 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
            value={draft.evidence_quote}
            onChange={(event) => setDraft({ ...draft, evidence_quote: event.target.value })}
          />
        </label>

        <label className="block">
          <span className="section-label">Notes</span>
          <textarea
            className="mt-2 min-h-28 w-full rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm text-ink-950 outline-none focus:border-seal-500"
            value={draft.notes}
            onChange={(event) => setDraft({ ...draft, notes: event.target.value })}
          />
        </label>
      </div>

      <div className="mt-8 flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm text-ink-700">
          {placeholder.extraction_hint ? `Hint: ${placeholder.extraction_hint}` : "The backend will normalize and persist the field on save."}
        </div>
        <Button
          busy={saving}
          onClick={() =>
            onSave({
              ...draft,
              found: isFieldComplete(placeholder, draft) && draft.status !== "ambiguous",
            })
          }
        >
          Save field decisions
        </Button>
      </div>
    </div>
  );
}
