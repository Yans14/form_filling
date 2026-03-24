import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";

import { ApiError, api } from "../lib/api";
import { AppShell, Button, InfoBanner, LoadingState } from "../components/ui";

export function LoginPage() {
  const queryClient = useQueryClient();
  const [selectedUserId, setSelectedUserId] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const sessionQuery = useQuery({
    queryKey: ["session", "me"],
    queryFn: () => api.me(),
  });
  const usersQuery = useQuery({
    queryKey: ["session", "users"],
    queryFn: () => api.listSessionUsers(),
  });

  const loginMutation = useMutation({
    mutationFn: (userId: string) => api.login(userId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["session"] });
    },
  });

  useEffect(() => {
    if (!selectedUserId && usersQuery.data?.users[0]) {
      setSelectedUserId(usersQuery.data.users[0].id);
    }
  }, [selectedUserId, usersQuery.data]);

  if (sessionQuery.isLoading || usersQuery.isLoading) {
    return <LoadingState title="Loading sign-in options..." />;
  }

  if (sessionQuery.data) {
    return <Navigate to="/" replace />;
  }

  async function handleLogin() {
    setLocalError(null);
    try {
      await loginMutation.mutateAsync(selectedUserId);
    } catch (error) {
      setLocalError(error instanceof ApiError ? error.message : "Could not sign in.");
    }
  }

  return (
    <AppShell>
      <div className="flex min-h-[calc(100vh-2rem)] items-center justify-center">
        <div className="grid max-w-6xl gap-6 lg:grid-cols-[1.1fr_0.9fr]">
          <section className="panel-card overflow-hidden bg-[radial-gradient(circle_at_top_left,rgba(158,109,45,0.18),transparent_24rem),linear-gradient(180deg,#132032_0%,#0d1420_100%)] px-8 py-10 text-paper-50">
            <p className="section-label text-paper-200/70">Internal legal tooling</p>
            <h1 className="mt-4 max-w-xl text-5xl font-semibold leading-tight">
              Run first-pass M&A drafting from one controlled workspace.
            </h1>
            <p className="mt-6 max-w-xl text-base leading-8 text-paper-100/80">
              Review extracted fields, track negotiation history, inspect placeholder readiness, and generate preview or final documents without leaving the matter record.
            </p>
            <div className="mt-10 grid gap-4 md:grid-cols-3">
              <div className="rounded-3xl border border-white/10 bg-white/5 px-5 py-5">
                <p className="section-label text-paper-200/70">Layouts</p>
                <p className="mt-2 text-2xl font-semibold">DOCX + JSON</p>
              </div>
              <div className="rounded-3xl border border-white/10 bg-white/5 px-5 py-5">
                <p className="section-label text-paper-200/70">Control</p>
                <p className="mt-2 text-2xl font-semibold">Human-in-loop</p>
              </div>
              <div className="rounded-3xl border border-white/10 bg-white/5 px-5 py-5">
                <p className="section-label text-paper-200/70">History</p>
                <p className="mt-2 text-2xl font-semibold">Matter timeline</p>
              </div>
            </div>
          </section>

          <section className="panel-card px-8 py-10">
            <p className="section-label">Sign In</p>
            <h2 className="mt-3 text-3xl font-semibold text-ink-950">Choose an internal role</h2>
            <p className="mt-3 text-sm leading-7 text-ink-700">
              v1 keeps the seeded-user access model. Sign in as a lawyer to work matters or as an admin to inspect the layout registry.
            </p>
            {(localError || usersQuery.error) && (
              <div className="mt-6">
                <InfoBanner tone="error">
                  {localError || (usersQuery.error instanceof Error ? usersQuery.error.message : "Could not load users.")}
                </InfoBanner>
              </div>
            )}
            <div className="mt-8 space-y-4">
              {usersQuery.data?.users.map((user) => (
                <button
                  type="button"
                  key={user.id}
                  onClick={() => setSelectedUserId(user.id)}
                  className={`w-full rounded-3xl border px-5 py-4 text-left transition ${
                    selectedUserId === user.id
                      ? "border-seal-500/40 bg-paper-50"
                      : "border-ink-900/10 bg-white hover:bg-paper-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="font-semibold text-ink-950">{user.name}</p>
                      <p className="mt-1 text-sm text-ink-700">{user.email}</p>
                    </div>
                    <span className="rounded-full bg-ink-950 px-3 py-1 font-mono text-xs uppercase tracking-[0.14em] text-paper-50">
                      {user.role}
                    </span>
                  </div>
                </button>
              ))}
            </div>
            <Button className="mt-8" fullWidth busy={loginMutation.isPending} onClick={handleLogin}>
              Enter workspace
            </Button>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
