"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  KeyRound,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { AppShell, type AuthMePayload } from "@/components/AppShell";
import { ApiError, bffFetch } from "@/lib/api-client";

export interface ConnectionItem {
  id: string;
  name: string;
  auth_type: "pat" | "oauth" | string;
  github_login: string;
  scopes: string[];
  token_hint: string;
  verified_at: string;
  created_at: string;
}

export default function ConnectionsPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [token, setToken] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const authMeQuery = useQuery<AuthMePayload>({
    queryKey: ["auth-me"],
    queryFn: async () => {
      const res = await fetch("/api/auth/me", { credentials: "same-origin" });
      return (await res.json()) as AuthMePayload;
    },
  });

  const connectionsQuery = useQuery<ConnectionItem[]>({
    queryKey: ["connections"],
    queryFn: () => bffFetch<ConnectionItem[]>("connections"),
  });

  const createMutation = useMutation({
    mutationFn: (payload: { name: string; token: string }) =>
      bffFetch<ConnectionItem>("connections", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setName("");
      setToken("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["connections"] });
    },
    onError: (err: unknown) => {
      setFormError(
        err instanceof ApiError ? err.message : "Failed to save GitHub PAT",
      );
    },
  });

  const verifyMutation = useMutation({
    mutationFn: (id: string) =>
      bffFetch<ConnectionItem>(`connections/${id}/verify`, {
        method: "POST",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["connections"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      bffFetch<void>(`connections/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["connections"] });
    },
  });

  return (
    <AppShell
      title="GitHub Connections"
      subtitle="Manage encrypted GitHub OAuth credentials and Personal Access Tokens (PATs). Raw tokens are never returned to the browser."
    >
      <div className="space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="rounded-xl border border-border bg-surface p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Plus className="h-4 w-4 text-accent" />
              <span>Add GitHub PAT</span>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setFormError(null);
                createMutation.mutate({ name, token });
              }}
              className="space-y-3"
            >
              <div>
                <label
                  htmlFor="conn-name"
                  className="block text-xs text-muted mb-1"
                >
                  Connection Label
                </label>
                <input
                  id="conn-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. team-ci-pat"
                  className="w-full px-3 py-2 rounded-lg border border-border bg-surface-elevated text-sm focus:outline-none focus:border-accent"
                />
              </div>
              <div>
                <label
                  htmlFor="conn-token"
                  className="block text-xs text-muted mb-1"
                >
                  Personal Access Token
                </label>
                <input
                  id="conn-token"
                  type="password"
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="ghp_... or github_pat_..."
                  className="w-full px-3 py-2 rounded-lg border border-border bg-surface-elevated text-sm font-mono focus:outline-none focus:border-accent"
                />
              </div>
              {formError && (
                <div className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
                  {formError}
                </div>
              )}
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="w-full py-2 px-4 rounded-lg bg-accent text-accent-foreground text-sm font-medium hover:opacity-95 disabled:opacity-50"
              >
                {createMutation.isPending
                  ? "Verifying & Encrypting..."
                  : "Verify & Save PAT"}
              </button>
            </form>

            <div className="pt-3 border-t border-border text-xs space-y-2">
              <div className="flex items-center justify-between text-muted">
                <span>GitHub OAuth App</span>
                <span className="font-mono text-foreground">
                  {authMeQuery.data?.oauth_configured
                    ? "Configured"
                    : "Not configured"}
                </span>
              </div>
              {authMeQuery.data?.oauth_configured && (
                <a
                  href="/api/auth/github/start"
                  className="inline-flex items-center justify-center w-full py-2 px-3 rounded-lg border border-border bg-surface-elevated hover:bg-border/40 text-xs font-medium"
                >
                  Connect / Refresh via GitHub OAuth
                </a>
              )}
            </div>
          </div>

          <div className="lg:col-span-2 rounded-xl border border-border bg-surface overflow-hidden">
            <div className="px-5 py-4 border-b border-border flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <KeyRound className="h-4 w-4 text-accent" />
                <span>Encrypted Token Vault</span>
              </div>
              <span className="text-xs text-muted">
                {connectionsQuery.data?.length ?? 0} saved
              </span>
            </div>

            {connectionsQuery.isLoading ? (
              <div className="p-6 text-sm text-muted">
                Loading connections...
              </div>
            ) : !connectionsQuery.data?.length ? (
              <div className="p-8 text-center text-sm text-muted">
                No GitHub connections stored yet. Add a PAT on the left to
                connect private repositories or browse your GitHub repos.
              </div>
            ) : (
              <div className="divide-y divide-border">
                {connectionsQuery.data.map((conn) => (
                  <div
                    key={conn.id}
                    className="p-5 flex flex-wrap items-center justify-between gap-4"
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-2.5">
                        <span className="font-semibold text-sm">
                          {conn.name}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-mono uppercase bg-surface-elevated border border-border text-muted">
                          {conn.auth_type}
                        </span>
                        <span className="inline-flex items-center gap-1 text-xs text-success">
                          <CheckCircle2 className="h-3.5 w-3.5" />@
                          {conn.github_login}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                        <span className="font-mono text-foreground bg-surface-elevated px-2 py-0.5 rounded border border-border">
                          {conn.token_hint}
                        </span>
                        <span>
                          Verified {new Date(conn.verified_at).toLocaleString()}
                        </span>
                      </div>
                      {conn.scopes.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {conn.scopes.map((scope) => (
                            <span
                              key={scope}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] bg-accent/10 text-accent border border-accent/25 font-mono"
                            >
                              <ShieldCheck className="h-3 w-3" />
                              {scope}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => verifyMutation.mutate(conn.id)}
                        disabled={verifyMutation.isPending}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-surface-elevated hover:bg-border/40 text-xs font-medium"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        <span>Re-verify</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => deleteMutation.mutate(conn.id)}
                        disabled={deleteMutation.isPending}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-danger/30 bg-danger/10 hover:bg-danger/20 text-xs font-medium text-danger"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
