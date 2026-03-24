import { useQuery } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";

import { api } from "../lib/api";
import { LoadingState } from "../components/ui";

export function RootRedirectPage() {
  const sessionQuery = useQuery({
    queryKey: ["session", "me"],
    queryFn: () => api.me(),
  });
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: async () => (await api.listMatters()).matters,
    enabled: sessionQuery.data?.role === "lawyer",
  });

  if (sessionQuery.isLoading || mattersQuery.isLoading) {
    return <LoadingState />;
  }
  if (!sessionQuery.data) {
    return <Navigate to="/login" replace />;
  }
  if (sessionQuery.data.role === "admin") {
    return <Navigate to="/admin/layouts" replace />;
  }
  if (mattersQuery.data?.length) {
    return <Navigate to={`/matters/${mattersQuery.data[0].id}`} replace />;
  }
  return <Navigate to="/matters" replace />;
}
