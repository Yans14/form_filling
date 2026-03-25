import type {
  CreateMatterPayload,
  DraftStatus,
  DownloadArtifact,
  FieldResult,
  LayoutTemplateSummary,
  LayoutTemplatesResponse,
  MatterDetailResponse,
  MatterHistoryItem,
  MatterSummary,
  User,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

function buildUrl(path: string): string {
  return `${API_BASE}${path}`;
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const payload = (await response.json()) as { detail?: string };
    if (payload?.detail) {
      return new ApiError(payload.detail, response.status);
    }
  } catch {
    // Ignore invalid JSON body.
  }
  return new ApiError(response.statusText || "Request failed.", response.status);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers ?? {});
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(buildUrl(path), {
    credentials: "include",
    ...init,
    headers,
  });

  if (!response.ok) {
    throw await parseError(response);
  }

  return (await response.json()) as T;
}

async function requestBlob(path: string): Promise<DownloadArtifact> {
  const response = await fetch(buildUrl(path), {
    credentials: "include",
  });

  if (!response.ok) {
    throw await parseError(response);
  }

  const disposition = response.headers.get("content-disposition") ?? "";
  const filenameMatch = disposition.match(/filename="([^"]+)"/);
  return {
    data: await response.blob(),
    filename: filenameMatch?.[1] ?? "download.bin",
    mimeType: response.headers.get("content-type") ?? "application/octet-stream",
  };
}

export const api = {
  listSessionUsers(): Promise<{ users: User[] }> {
    return requestJson("/api/session/users");
  },
  login(userId: string): Promise<{ user: User }> {
    return requestJson("/api/session/login", {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    });
  },
  logout(): Promise<{ ok: boolean }> {
    return requestJson("/api/session/logout", { method: "POST" });
  },
  async me(): Promise<User | null> {
    try {
      const payload = await requestJson<{ user: User }>("/api/session/me");
      return payload.user;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        return null;
      }
      throw error;
    }
  },
  listLayoutTemplates(): Promise<LayoutTemplatesResponse> {
    return requestJson("/api/layout/templates");
  },
  getLayoutTemplate(templateId: string): Promise<{ template: LayoutTemplateSummary }> {
    return requestJson(`/api/layout/templates/${templateId}`);
  },
  updateLayoutTemplateSchema(
    templateId: string,
    payload: Partial<LayoutTemplateSummary>,
  ): Promise<{ template: LayoutTemplateSummary }> {
    return requestJson(`/api/layout/templates/${templateId}/schema`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },
  approveLayoutTemplate(templateId: string): Promise<{ template: LayoutTemplateSummary }> {
    return requestJson(`/api/layout/templates/${templateId}/approve`, {
      method: "POST",
      body: JSON.stringify({}),
    });
  },
  listMatters(): Promise<{ matters: MatterSummary[] }> {
    return requestJson("/api/matters");
  },
  createMatter(payload: CreateMatterPayload): Promise<MatterDetailResponse> {
    return requestJson("/api/matters", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getMatter(matterId: string): Promise<MatterDetailResponse> {
    return requestJson(`/api/matters/${matterId}`);
  },
  getMatterHistory(matterId: string): Promise<{ history: MatterHistoryItem[] }> {
    return requestJson(`/api/matters/${matterId}/history`);
  },
  extractMatter(matterId: string): Promise<MatterDetailResponse> {
    return requestJson(`/api/matters/${matterId}/extract`, { method: "POST" });
  },
  updateFields(matterId: string, fields: FieldResult[]): Promise<MatterDetailResponse> {
    return requestJson(`/api/matters/${matterId}/fields`, {
      method: "PATCH",
      body: JSON.stringify({ fields }),
    });
  },
  generateDraft(matterId: string, status: DraftStatus): Promise<MatterDetailResponse> {
    return requestJson(`/api/matters/${matterId}/drafts`, {
      method: "POST",
      body: JSON.stringify({ status }),
    });
  },
  generateFollowUp(matterId: string): Promise<MatterDetailResponse> {
    return requestJson(`/api/matters/${matterId}/follow-up`, { method: "POST" });
  },
  downloadBlob(blobId: string): Promise<DownloadArtifact> {
    return requestBlob(`/download/${blobId}`);
  },
  downloadLayoutArtifact(templateId: string, artifact: "docx" | "json"): Promise<DownloadArtifact> {
    return requestBlob(`/layout-files/${templateId}/${artifact}`);
  },
};
