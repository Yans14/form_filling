import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router-dom";

import { LawyerWorkspace } from "../components/lawyer-workspace";
import { LoadingState } from "../components/ui";
import { api } from "../lib/api";
import { triggerDownload } from "../lib/download";
import type { DraftStatus, FieldResult } from "../lib/types";

export function LawyerWorkspacePage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const params = useParams<{ matterId?: string }>();
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<string | null>(null);

  const sessionQuery = useQuery({
    queryKey: ["session", "me"],
    queryFn: () => api.me(),
  });
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: async () => (await api.listMatters()).matters,
    enabled: sessionQuery.data?.role === "lawyer",
  });
  const templatesQuery = useQuery({
    queryKey: ["layout-templates"],
    queryFn: () => api.listLayoutTemplates(),
    enabled: sessionQuery.data?.role === "lawyer",
  });
  const detailQuery = useQuery({
    queryKey: ["matter-detail", params.matterId],
    queryFn: () => api.getMatter(params.matterId!),
    enabled: Boolean(params.matterId && sessionQuery.data?.role === "lawyer"),
  });

  const createMatterMutation = useMutation({ mutationFn: api.createMatter });
  const saveFieldsMutation = useMutation({
    mutationFn: ({ matterId, fields }: { matterId: string; fields: FieldResult[] }) =>
      api.updateFields(matterId, fields),
  });
  const logoutMutation = useMutation({ mutationFn: () => api.logout() });

  if (sessionQuery.isLoading || mattersQuery.isLoading || templatesQuery.isLoading || detailQuery.isLoading) {
    return <LoadingState />;
  }
  if (!sessionQuery.data) {
    return <Navigate to="/login" replace />;
  }
  if (sessionQuery.data.role !== "lawyer") {
    return <Navigate to="/admin/layouts" replace />;
  }

  async function refreshMatter(matterId?: string) {
    await queryClient.invalidateQueries({ queryKey: ["matters"] });
    await queryClient.invalidateQueries({ queryKey: ["matter-detail", matterId] });
  }

  async function handleCreateMatter(payload: { name: string; template_version_id: string; source_email: string }) {
    setPendingAction("create");
    setActionError(null);
    try {
      const created = await createMatterMutation.mutateAsync(payload);
      await refreshMatter(created.matter.id);
      navigate(`/matters/${created.matter.id}`);
    } finally {
      setPendingAction(null);
    }
  }

  async function handleSaveField(nextField: FieldResult) {
    if (!params.matterId || !detailQuery.data) {
      return;
    }
    setPendingAction("save-field");
    setActionError(null);
    try {
      const nextFields = detailQuery.data.fields.map((field) => (field.key === nextField.key ? nextField : field));
      await saveFieldsMutation.mutateAsync({ matterId: params.matterId, fields: nextFields });
      await refreshMatter(params.matterId);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not save field.");
      throw caught;
    } finally {
      setPendingAction(null);
    }
  }

  async function handleLogout() {
    setPendingAction("logout");
    setActionError(null);
    try {
      await logoutMutation.mutateAsync();
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      navigate("/login");
    } finally {
      setPendingAction(null);
    }
  }

  async function handleServerAction(
    action: string,
    callback: () => Promise<unknown>,
  ) {
    setPendingAction(action);
    setActionError(null);
    try {
      await callback();
      await refreshMatter(params.matterId);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "The action failed.");
    } finally {
      setPendingAction(null);
    }
  }

  async function handleDownloadDraft(blobId: string) {
    setPendingAction("download-draft");
    setActionError(null);
    try {
      const artifact = await api.downloadBlob(blobId);
      triggerDownload(artifact);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not download the draft.");
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <LawyerWorkspace
      user={sessionQuery.data}
      matters={mattersQuery.data ?? []}
      templates={templatesQuery.data?.templates ?? []}
      detail={detailQuery.data}
      activeMatterId={params.matterId}
      pendingAction={pendingAction}
      error={actionError}
      onSelectMatter={(matterId) => navigate(`/matters/${matterId}`)}
      onCreateMatter={handleCreateMatter}
      onSaveField={handleSaveField}
      onLogout={handleLogout}
      onExtract={() => handleServerAction("extract", () => api.extractMatter(params.matterId!))}
      onGenerateFollowUp={() => handleServerAction("follow-up", () => api.generateFollowUp(params.matterId!))}
      onGenerateDraft={(status: DraftStatus) =>
        handleServerAction(status, () => api.generateDraft(params.matterId!, status))
      }
      onDownloadDraft={handleDownloadDraft}
    />
  );
}
