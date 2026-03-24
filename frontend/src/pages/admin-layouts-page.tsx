import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate } from "react-router-dom";

import { AdminLayoutWorkspace } from "../components/admin-layout-workspace";
import { LoadingState } from "../components/ui";
import { api } from "../lib/api";
import { triggerDownload } from "../lib/download";

export function AdminLayoutsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<string | null>(null);

  const sessionQuery = useQuery({
    queryKey: ["session", "me"],
    queryFn: () => api.me(),
  });
  const templatesQuery = useQuery({
    queryKey: ["layout-templates"],
    queryFn: () => api.listLayoutTemplates(),
    enabled: sessionQuery.data?.role === "admin",
  });
  const logoutMutation = useMutation({ mutationFn: () => api.logout() });

  if (sessionQuery.isLoading || templatesQuery.isLoading) {
    return <LoadingState />;
  }
  if (!sessionQuery.data) {
    return <Navigate to="/login" replace />;
  }
  if (sessionQuery.data.role !== "admin") {
    return <Navigate to="/" replace />;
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

  async function handleDownloadArtifact(templateId: string, artifact: "docx" | "json") {
    setPendingAction(artifact === "docx" ? "download-docx" : "download-json");
    setActionError(null);
    try {
      const payload = await api.downloadLayoutArtifact(templateId, artifact);
      triggerDownload(payload);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not download the artifact.");
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <AdminLayoutWorkspace
      user={sessionQuery.data}
      templates={templatesQuery.data?.templates ?? []}
      pendingAction={pendingAction}
      error={actionError}
      onLogout={handleLogout}
      onDownloadArtifact={handleDownloadArtifact}
    />
  );
}
