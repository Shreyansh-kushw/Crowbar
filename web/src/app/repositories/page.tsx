"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  FolderGit2,
  GitBranch,
  Globe,
  Lock,
  Plus,
  Search,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  ConnectRepoDrawer,
  type RepositoryItem,
} from "@/components/ConnectRepoDrawer";
import { bffFetch } from "@/lib/api-client";

export default function RepositoriesPage() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [search, setSearch] = useState("");

  const reposQuery = useQuery<RepositoryItem[]>({
    queryKey: ["repositories"],
    queryFn: () => bffFetch<RepositoryItem[]>("repos"),
  });

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (reposQuery.data ?? []).filter(
      (repo) =>
        !q ||
        repo.full_name.toLowerCase().includes(q) ||
        repo.default_branch.toLowerCase().includes(q),
    );
  }, [reposQuery.data, search]);

  return (
    <AppShell
      title="Repositories"
      subtitle="Connected public and private Python repositories available for modernization runs."
      actions={
        <button
          type="button"
          onClick={() => setDrawerOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-accent text-accent-foreground text-xs font-medium hover:opacity-95"
        >
          <Plus className="h-4 w-4" />
          <span>Connect Repository</span>
        </button>
      }
    >
      <div className="space-y-5">
        <div className="relative max-w-md">
          <Search className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search repositories by owner/name or branch..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-border bg-surface text-sm focus:outline-none focus:border-accent"
          />
        </div>

        {reposQuery.isLoading ? (
          <div className="text-sm text-muted">Loading repositories...</div>
        ) : !filtered.length ? (
          <div className="rounded-xl border border-border bg-surface p-10 text-center space-y-3">
            <FolderGit2 className="h-8 w-8 text-muted mx-auto" />
            <div className="text-sm font-medium">
              No connected repositories yet
            </div>
            <p className="text-xs text-muted max-w-md mx-auto">
              Connect any public GitHub repo or select an encrypted GitHub
              connection to onboard a private Python repository.
            </p>
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-accent text-accent-foreground text-xs font-medium"
            >
              <Plus className="h-4 w-4" />
              <span>Connect First Repository</span>
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filtered.map((repo) => (
              <Link
                key={repo.id}
                href={`/repositories/${repo.id}`}
                className="group rounded-xl border border-border bg-surface hover:border-accent/60 p-5 flex items-center justify-between gap-4 transition-colors"
              >
                <div className="min-w-0 space-y-2">
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono font-semibold text-sm truncate">
                      {repo.full_name}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                        repo.is_private
                          ? "bg-warning/10 text-warning border-warning/30"
                          : "bg-success/10 text-success border-success/30"
                      }`}
                    >
                      {repo.is_private ? (
                        <Lock className="h-3 w-3" />
                      ) : (
                        <Globe className="h-3 w-3" />
                      )}
                      {repo.is_private ? "Private" : "Public"}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
                    <span className="inline-flex items-center gap-1 font-mono">
                      <GitBranch className="h-3.5 w-3.5" />
                      {repo.default_branch}
                    </span>
                    {repo.github_connection_hint && (
                      <span className="font-mono">
                        Token: {repo.github_connection_hint}
                      </span>
                    )}
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 text-muted group-hover:text-accent shrink-0 transition-colors" />
              </Link>
            ))}
          </div>
        )}
      </div>

      <ConnectRepoDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
      />
    </AppShell>
  );
}
