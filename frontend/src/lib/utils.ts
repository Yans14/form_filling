import type {
  FieldResult,
  LayoutTemplateSummary,
  MatterDetailResponse,
  MatterSummary,
  PlaceholderDefinition,
} from "./types";

export const LOW_CONFIDENCE_THRESHOLD = 80;

export type ChecklistTone = "green" | "yellow" | "red";

export interface PlaceholderChecklistItem {
  key: string;
  label: string;
  valuePreview: string;
  confidence: number;
  status: string;
  tone: ChecklistTone;
  toneLabel: string;
}

export function classNames(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function classifyPlaceholderCheck(placeholder: PlaceholderDefinition, field?: FieldResult): PlaceholderChecklistItem {
  const value = String(field?.value ?? "").trim();
  const status = String(field?.status ?? "missing");
  const confidence = Number(field?.confidence ?? 0);

  if (!value || status === "missing") {
    return {
      key: placeholder.key,
      label: placeholder.label,
      valuePreview: "Missing",
      confidence,
      status,
      tone: "red",
      toneLabel: "Missing",
    };
  }

  if (status === "ambiguous" || confidence < LOW_CONFIDENCE_THRESHOLD) {
    return {
      key: placeholder.key,
      label: placeholder.label,
      valuePreview: value,
      confidence,
      status,
      tone: "yellow",
      toneLabel: "Needs review",
    };
  }

  return {
    key: placeholder.key,
    label: placeholder.label,
    valuePreview: value,
    confidence,
    status,
    tone: "green",
    toneLabel: "Resolved",
  };
}

export function buildPlaceholderChecklist(detail?: MatterDetailResponse): PlaceholderChecklistItem[] {
  if (!detail?.template) {
    return [];
  }
  const fieldMap = new Map(detail.fields.map((field) => [field.key, field]));
  const placeholders = detail.template.fields?.length ? detail.template.fields : detail.template.placeholders;
  return placeholders.map((placeholder) =>
    classifyPlaceholderCheck(placeholder, fieldMap.get(placeholder.key)),
  );
}

export function buildChecklistCounts(items: PlaceholderChecklistItem[]): Record<ChecklistTone, number> {
  return {
    green: items.filter((item) => item.tone === "green").length,
    yellow: items.filter((item) => item.tone === "yellow").length,
    red: items.filter((item) => item.tone === "red").length,
  };
}

export function resolvedProgress(items: PlaceholderChecklistItem[]): number {
  if (!items.length) {
    return 0;
  }
  const counts = buildChecklistCounts(items);
  return Math.round((counts.green / items.length) * 100);
}

export function filterMatters(matters: MatterSummary[], query: string): MatterSummary[] {
  const needle = query.trim().toLowerCase();
  if (!needle) {
    return matters;
  }
  return matters.filter(
    (matter) =>
      matter.name.toLowerCase().includes(needle) ||
      matter.template_name.toLowerCase().includes(needle),
  );
}

export function formatDateTime(value?: string): string {
  if (!value) {
    return "Unknown";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

export function statusToneClass(tone: ChecklistTone): string {
  if (tone === "green") {
    return "bg-success-50 text-success-600 ring-1 ring-success-500/20";
  }
  if (tone === "yellow") {
    return "bg-warning-50 text-warning-600 ring-1 ring-warning-500/25";
  }
  return "bg-danger-50 text-danger-600 ring-1 ring-danger-500/20";
}

export function toneDotClass(tone: ChecklistTone): string {
  if (tone === "green") {
    return "bg-success-500";
  }
  if (tone === "yellow") {
    return "bg-warning-500";
  }
  return "bg-danger-500";
}

export function shortPath(path: string): string {
  const parts = path.split("/");
  return parts.slice(-2).join("/");
}

export function templateStatusLabel(template?: LayoutTemplateSummary | null): string {
  if (!template) {
    return "Unavailable";
  }
  if (template.review_status === "approved") {
    return "Approved";
  }
  if (template.review_status === "approved_legacy") {
    return "Approved (legacy)";
  }
  if (template.review_status === "draft_detected") {
    return "Review required";
  }
  if (template.schema_status === "ready") {
    return "Ready";
  }
  if (template.schema_status === "invalid_json") {
    return "Invalid JSON";
  }
  return template.schema_status;
}
