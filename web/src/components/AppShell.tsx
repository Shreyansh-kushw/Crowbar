"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  Activity,
  FolderGit2,
  KeyRound,
  LogOut,
  PlayCircle,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import { bffFetch } from "@/lib/api-client";

export interface AuthMePayload {
  authenticated: boolean;
  subject?: string | null;
  auth_mode: string;
  oauth_configured: boolean;
  dev_bypass: boolean;
}

export function QueryProvider({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

const NAV_ITEMS = [
  { href: "/repositories", label: "Repositories", icon: FolderGit2 },
  { href: "/runs", label: "Runs", icon: PlayCircle },
  { href: "/connections", label: "Connections", icon: KeyRound },
  { href: "/health", label: "System Health", icon: Activity },
] as const;

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [signingOut, setSigningOut] = useState(false);

  const authQuery = useQuery<AuthMePayload>({
    queryKey: ["auth-me"],
    queryFn: async () => {
      const res = await fetch("/api/auth/me", { credentials: "same-origin" });
      return (await res.json()) as AuthMePayload;
    },
  });

  useEffect(() => {
    if (authQuery.data && !authQuery.data.authenticated && !authQuery.data.dev_bypass) {
      router.push("/login");
    }
  }, [authQuery.data, router]);

  async function handleSignOut() {
    setSigningOut(true);
    try {
      await bffFetch("/api/auth/logout", { method: "POST" });
    } finally {
      setSigningOut(false);
      router.push("/login");
    }
  }

  return (
    <div className="min-h-screen flex bg-background text-foreground">
      <aside className="w-64 shrink-0 border-r border-border bg-surface flex flex-col">
        <div className="h-16 px-5 border-b border-border flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-accent/15 border border-accent/30 flex items-center justify-center text-accent">
            <Wrench className="h-5 w-5" />
          </div>
          <div>
            <div className="font-semibold tracking-tight text-sm">Crowbar</div>
            <div className="text-xs text-muted">Python Modernizer</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? "bg-accent/15 text-accent border border-accent/30"
                    : "text-muted hover:text-foreground hover:bg-surface-elevated border border-transparent"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-4 border-t border-border space-y-3">
          {authQuery.data && (
            <div className="rounded-lg bg-surface-elevated border border-border px-3 py-2 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-muted">Auth Mode</span>
                <span className="inline-flex items-center gap-1 font-mono text-foreground">
                  <ShieldCheck className="h-3.5 w-3.5 text-success" />
                  {authQuery.data.auth_mode}
                </span>
              </div>
              {authQuery.data.dev_bypass && (
                <div className="text-[11px] text-warning font-medium">
                  Local dev bypass active
                </div>
              )}
              {authQuery.data.subject && (
                <div className="text-[11px] text-muted truncate">
                  {authQuery.data.subject}
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={handleSignOut}
            disabled={signingOut}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg border border-border bg-surface-elevated hover:bg-border/40 text-xs font-medium text-muted hover:text-foreground transition-colors disabled:opacity-50"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>{signingOut ? "Signing out..." : "Sign Out"}</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="min-h-16 px-8 py-4 border-b border-border bg-surface/60 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-3">{actions}</div>}
        </header>

        <main className="flex-1 p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
