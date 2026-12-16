"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe, Lock, Search, X } from "lucide-react";
import type { ConnectionItem } from "@/app/connections/page";
import { ApiError, bffFetch } from "@/lib/api-client";

interface RemoteRepoItem {
  full_name: string;
  owner: string;
  name: string;
  repo_url: string;
  default_branch: string;
  is_private: boolean;
}

export interface RepositoryItem {
  id: string;
  owner: string;
  name: string;
  full_name: string;
  repo_url: string;
  default_branch: string;
  is_private: boolean;
  github_connection_id: string | null;
  github_connection_hint: string | null;
  created_at: string;
}

export function ConnectRepoDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [selectedConnectionId, setSelectedConnectionId] = useState("");
  const [remoteFilter, setRemoteFilter] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [defaultBranch, setDefaultBranch] = useState("main");
  const [isPrivate, setIsPrivate] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const connectionsQuery = useQuery<ConnectionItem[]>({
    queryKey: ["connections"],
    queryFn: () => bffFetch<ConnectionItem[]>("connections"),
    enabled: open,
  });

  const remoteReposQuery = useQuery<RemoteRepoItem[]>({
    queryKey: ["remote-github-repos", selectedConnectionId, remoteFilter],
    queryFn: () =>
      bffFetch<RemoteRepoItem[]>(
        `repos/github/${selectedConnectionId}?q=${encodeURIComponent(remoteFilter)}`,
      ),
    enabled: open && Boolean(selectedConnectionId),
  });

  const connectMutation = useMutation({
    mutationFn: (payload: {
      repo_url: string;
      default_branch: string;
      is_private: boolean;
      github_connection_id: string | null;
    }) =>
      bffFetch<RepositoryItem>("repos", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setSubmitError(null);
      setRepoUrl("");
      setDefaultBranch("main");
      void queryClient.invalidateQueries({ queryKey: ["repositories"] });
      onClose();
    },
    onError: (err: unknown) => {
      setSubmitError(
        err instanceof ApiError ? err.message : "Failed to connect repository",
      );
    },
  });

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="w-full max-w-lg bg-surface border-l border-border h-full flex flex-col shadow-2xl">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold">Connect Repository</h2>
            <p className="text-xs text-muted mt-0.5">
              Pick from an encrypted GitHub connection or enter any GitHub URL.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="p-1.5 rounded-lg text-muted hover:text-foreground hover:bg-surface-elevated"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          <div className="space-y-3">
            <label
              htmlFor="drawer-connection"
              className="block text-xs font-medium text-muted"
            >
              1. Optional GitHub Connection (required for private repositories)
            </label>
            <select
              id="drawer-connection"
              value={selectedConnectionId}
              onChange={(e) => setSelectedConnectionId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-border bg-surface-elevated text-sm focus:outline-none focus:border-accent"
            >
              <option value="">Anonymous (public repositories only)</option>
              {(connectionsQuery.data ?? []).map((conn) => (
                <option key={conn.id} value={conn.id}>
                  {conn.name} (@{conn.github_login} • {conn.token_hint})
                </option>
              ))}
            </select>

            {selectedConnectionId && (
              <div className="rounded-lg border border-border bg-surface-elevated p-3 space-y-2.5">
                <div className="relative">
                  <Search className="h-3.5 w-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={remoteFilter}
                    onChange={(e) => setRemoteFilter(e.target.value)}
                    placeholder="Filter accessible repositories..."
                    className="w-full pl-8 pr-3 py-1.5 rounded border border-border bg-background text-xs focus:outline-none focus:border-accent"
                  />
                </div>
                <div className="max-h-44 overflow-y-auto divide-y divide-border/60">
                  {remoteReposQuery.isLoading ? (
                    <div className="py-3 text-xs text-muted">
                      Listing repositories...
                    </div>
                  ) : !remoteReposQuery.data?.length ? (
                    <div className="py-3 text-xs text-muted">
                      No matching repositories found.
                    </div>
                  ) : (
                    remoteReposQuery.data.map((item) => (
                      <button
                        key={item.full_name}
                        type="button"
                        onClick={() => {
                          setRepoUrl(item.repo_url);
                          setDefaultBranch(item.default_branch);
                          setIsPrivate(item.is_private);
                        }}
                        className="w-full py-2 px-2 text-left hover:bg-surface rounded flex items-center justify-between gap-2 text-xs"
                      >
                        <span className="font-mono truncate">
                          {item.full_name}
                        </span>
                        <span className="inline-flex items-center gap-1 text-[11px] text-muted shrink-0">
                          {item.is_private ? (
                            <Lock className="h-3 w-3 text-warning" />
                          ) : (
                            <Globe className="h-3 w-3 text-success" />
                          )}
                          {item.default_branch}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSubmitError(null);
              connectMutation.mutate({
                repo_url: repoUrl,
                default_branch: defaultBranch,
                is_private: isPrivate,
                github_connection_id: selectedConnectionId || null,
              });
            }}
            className="space-y-4 pt-4 border-t border-border"
          >
            <div>
              <label
                htmlFor="repo-url-input"
                className="block text-xs font-medium text-muted mb-1"
              >
                2. GitHub Repository (`owner/repo` or HTTPS URL)
              </label>
              <input
                id="repo-url-input"
                type="text"
                required
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                placeholder="owner/repo or https://github.com/owner/repo"
                className="w-full px-3 py-2 rounded-lg border border-border bg-surface-elevated text-sm font-mono focus:outline-none focus:border-accent"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="repo-branch-input"
                  className="block text-xs font-medium text-muted mb-1"
                >
                  Default Branch
                </label>
                <input
                  id="repo-branch-input"
                  type="text"
                  required
                  value={defaultBranch}
                  onChange={(e) => setDefaultBranch(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-border bg-surface-elevated text-sm font-mono focus:outline-none focus:border-accent"
                />
              </div>

              <div className="flex items-end pb-2">
                <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
                  <input
                    type="checkbox"
                    checked={isPrivate}
                    onChange={(e) => setIsPrivate(e.target.checked)}
                    className="rounded border-border"
                  />
                  <span>Private repository</span>
                </label>
              </div>
            </div>

            {submitError && (
              <div className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
                {submitError}
              </div>
            )}

            <button
              type="submit"
              disabled={connectMutation.isPending}
              className="w-full py-2.5 px-4 rounded-lg bg-accent text-accent-foreground text-sm font-medium hover:opacity-95 disabled:opacity-50"
            >
              {connectMutation.isPending
                ? "Connecting..."
                : "Connect Repository"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
