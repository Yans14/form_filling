import type {
  LayoutTemplateSummary,
  MatterDetailResponse,
  MatterSummary,
  User,
} from "../lib/types";

export const lawyerUser: User = {
  id: "user-lawyer",
  name: "Julian Park",
  email: "julian.park@ma-legal.local",
  role: "lawyer",
};

export const adminUser: User = {
  id: "user-admin",
  name: "Nora Stein",
  email: "nora.stein@ma-legal.local",
  role: "admin",
};

export const readyTemplate: LayoutTemplateSummary = {
  id: "layout_stock_purchase",
  name: "Stock Purchase Agreement",
  version: "layout",
  docx_path: "/tmp/stock_purchase.docx",
  json_path: "/tmp/stock_purchase.json",
  schema_status: "ready",
  placeholder_count: 3,
  updated_at: "2026-03-24T10:00:00+00:00",
  metadata_source: "llm",
  error: "",
  placeholders: [
    {
      key: "buyer_name",
      label: "Buyer Name",
      description: "Provide the buyer entity name.",
      input_mode: "fill",
      kind: "party",
      options: [],
    },
    {
      key: "governing_law",
      label: "Governing Law",
      description: "Choose the governing law.",
      input_mode: "choose",
      kind: "enum",
      options: ["Delaware", "France"],
    },
    {
      key: "purchase_price",
      label: "Purchase Price",
      description: "Provide the purchase price.",
      input_mode: "fill",
      kind: "currency",
      options: [],
    },
  ],
};

export const invalidTemplate: LayoutTemplateSummary = {
  id: "layout_invalid",
  name: "Broken Template",
  version: "layout",
  docx_path: "/tmp/broken.docx",
  json_path: "/tmp/broken.json",
  schema_status: "invalid_json",
  placeholder_count: 0,
  updated_at: "2026-03-24T11:00:00+00:00",
  metadata_source: "unknown",
  error: "Invalid JSON document.",
  placeholders: [],
};

export const matterSummaries: MatterSummary[] = [
  {
    id: "matter-1",
    name: "Project Cedar",
    template_version_id: readyTemplate.id,
    template_name: readyTemplate.name,
    updated_at: "2026-03-24T12:00:00+00:00",
    unresolved_count: 2,
    follow_up_present: false,
    field_count: 3,
    last_history_title: "Extraction complete",
  },
  {
    id: "matter-2",
    name: "Project Oak",
    template_version_id: readyTemplate.id,
    template_name: readyTemplate.name,
    updated_at: "2026-03-24T13:00:00+00:00",
    unresolved_count: 0,
    follow_up_present: true,
    field_count: 3,
    last_history_title: "Final export generated",
  },
];

export const matterDetail: MatterDetailResponse = {
  matter: {
    id: "matter-1",
    name: "Project Cedar",
    template_version_id: readyTemplate.id,
    current_fields: [
      {
        key: "buyer_name",
        value: "Cedar Buyer LLC",
        found: true,
        confidence: 95,
        status: "confirmed",
        evidence_quote: "Buyer: Cedar Buyer LLC",
        notes: "Confirmed from the email.",
      },
      {
        key: "governing_law",
        value: "Delaware",
        found: false,
        confidence: 70,
        status: "ambiguous",
        evidence_quote: "Please default to Delaware unless France is required.",
        notes: "Internal team should verify.",
      },
      {
        key: "purchase_price",
        value: "",
        found: false,
        confidence: 0,
        status: "missing",
        evidence_quote: "",
        notes: "",
      },
    ],
  },
  template: readyTemplate,
  source_email: "Buyer: Cedar Buyer LLC\nPlease default to Delaware unless France is required.",
  fields: [
    {
      key: "buyer_name",
      value: "Cedar Buyer LLC",
      found: true,
      confidence: 95,
      status: "confirmed",
      evidence_quote: "Buyer: Cedar Buyer LLC",
      notes: "Confirmed from the email.",
    },
    {
      key: "governing_law",
      value: "Delaware",
      found: false,
      confidence: 70,
      status: "ambiguous",
      evidence_quote: "Please default to Delaware unless France is required.",
      notes: "Internal team should verify.",
    },
    {
      key: "purchase_price",
      value: "",
      found: false,
      confidence: 0,
      status: "missing",
      evidence_quote: "",
      notes: "",
    },
  ],
  history: [
    {
      id: "h1",
      matter_id: "matter-1",
      role: "system",
      kind: "matter_created",
      title: "Matter created",
      body_markdown: "Matter **Project Cedar** created.",
      payload: {},
      created_at: "2026-03-24T10:00:00+00:00",
    },
    {
      id: "h2",
      matter_id: "matter-1",
      role: "assistant",
      kind: "extraction_run",
      title: "Extraction complete",
      body_markdown: "Resolved fields: 1\n\nUnresolved keys: governing_law, purchase_price",
      payload: { unresolved_keys: ["governing_law", "purchase_price"] },
      created_at: "2026-03-24T10:04:00+00:00",
    },
  ],
  drafts: [
    {
      id: "draft-1",
      matter_id: "matter-1",
      template_version_id: readyTemplate.id,
      field_snapshot: [],
      docx_blob_id: "blob-1",
      filename: "project-cedar-preview.docx",
      status: "preview",
      created_by: lawyerUser.id,
      created_at: "2026-03-24T11:00:00+00:00",
    },
  ],
  audits: [],
  follow_up_email: "Subject: Project Cedar | Missing inputs\n\nPlease confirm purchase price.",
  summary: matterSummaries[0],
};
