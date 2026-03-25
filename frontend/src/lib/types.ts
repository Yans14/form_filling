export type UserRole = "admin" | "lawyer";

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
}

export interface PlaceholderDefinition {
  key: string;
  label: string;
  description: string;
  input_mode: "fill" | "choose" | "choose_fill" | "toggle" | "party_list";
  kind: "text" | "date" | "enum" | "party" | "currency" | "boolean";
  options: string[];
  fill_label?: string;
  required?: boolean;
  format_rule?: string;
  extraction_hint?: string;
  token_text?: string;
  depends_on?: DependencyRule[];
  exclusive_with?: string[];
  default_rule?: string;
  render_target?: string;
  source_candidate_ids?: string[];
  source_locations?: string[];
  review_required?: boolean;
  detection_confidence?: number;
  instruction_text?: string;
  group_id?: string;
  value_payload?: Record<string, unknown>;
  value?: string;
  found?: boolean;
  confidence?: number;
}

export interface DependencyRule {
  field: string;
  equals: boolean | string;
}

export interface TemplateGroup {
  id: string;
  label: string;
  kind: "section" | "clause" | "clause_builder" | "repeatable_party_group";
  description: string;
  parent_group_id?: string | null;
  order: number;
  field_keys: string[];
  child_group_ids: string[];
  source_candidate_ids: string[];
  source_locations: string[];
  clause_preview?: string;
}

export interface FieldResult {
  key: string;
  label?: string;
  value: string;
  value_payload?: Record<string, unknown>;
  input_mode?: PlaceholderDefinition["input_mode"];
  options?: string[];
  fill_label?: string;
  found: boolean;
  confidence: number;
  status: "filled" | "ambiguous" | "missing" | "confirmed" | "manual_override";
  evidence_quote: string;
  notes: string;
}

export type DraftStatus = "preview" | "final" | "tracked";

export interface MatterHistoryItem {
  id: string;
  matter_id: string;
  role: string;
  kind: string;
  title: string;
  body_markdown: string;
  payload?: Record<string, unknown>;
  created_at: string;
}

export interface LayoutTemplateSummary {
  id: string;
  name: string;
  version: string;
  schema_version?: number | null;
  review_status?: "draft_detected" | "approved" | "approved_legacy" | "invalid" | string;
  docx_path: string;
  json_path: string;
  schema_status: string;
  placeholder_count: number;
  updated_at: string;
  metadata_source?: string;
  error?: string;
  token_texts?: string[];
  groups: TemplateGroup[];
  fields: PlaceholderDefinition[];
  detection_candidates?: Array<Record<string, unknown>>;
  placeholders: PlaceholderDefinition[];
}

export interface MatterSummary {
  id: string;
  name: string;
  template_version_id: string;
  template_name: string;
  template_schema_status?: string;
  created_by?: string;
  created_at?: string;
  updated_at: string;
  unresolved_count: number;
  field_count?: number;
  follow_up_present: boolean;
  last_history_title?: string;
  last_history_at?: string;
}

export interface DraftVersion {
  id: string;
  matter_id: string;
  template_version_id: string;
  field_snapshot: FieldResult[];
  docx_blob_id: string;
  filename: string;
  status: DraftStatus;
  created_by: string;
  created_at: string;
}

export interface MatterRecord {
  id: string;
  name: string;
  template_version_id: string;
  source_email_blob_id?: string;
  current_fields: FieldResult[];
  created_by?: string;
  created_at?: string;
  updated_at?: string;
}

export interface MatterDetailResponse {
  matter: MatterRecord;
  template: LayoutTemplateSummary | null;
  source_email: string;
  fields: FieldResult[];
  history: MatterHistoryItem[];
  drafts: DraftVersion[];
  audits: Array<Record<string, unknown>>;
  follow_up_email: string;
  summary: MatterSummary;
  extraction?: {
    model_name: string;
    unresolved_keys: string[];
    fields: FieldResult[];
  };
}

export interface LayoutTemplatesResponse {
  templates: LayoutTemplateSummary[];
  layout_status: Record<string, unknown>;
}

export interface DownloadArtifact {
  data: Blob;
  filename: string;
  mimeType: string;
}

export interface CreateMatterPayload {
  name: string;
  template_version_id: string;
  source_email: string;
}
