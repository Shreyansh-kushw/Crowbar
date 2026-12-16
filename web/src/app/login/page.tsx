"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { GitBranch, KeyRound, ShieldAlert, Wrench } from "lucide-react";
import type { AuthMePayload } from "@/components/AppShell";

export default function LoginPage() {
  const router = useRouter();
  const [passphrase, setPassphrase] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const authMeQuery = useQuery<AuthMePayload>({
    queryKey: ["login-auth-me"],
    queryFn: async () => {
      const res = await fetch("/api/auth/me", { credentials: "same-origin" });
      return (await res.json()) as AuthMePayload;
    },
  });

  async function submitPassphrase(rawPassphrase: string) {
    setError(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ passphrase: rawPassphrase }),
      });
      const data = (await res.json().catch(() => ({}))) as { detail?: string };
      if (!res.ok) {
        setError(data.detail || "Authentication failed");
        return;
      }
      router.push("/repositories");
    } catch {
      setError("Failed to contact Crowbar BFF login endpoint");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-6">
      <div className="w-full max-w-md rounded-xl border border-border bg-surface p-7 shadow-2xl space-y-6">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-lg bg-accent/15 border border-accent/30 flex items-center justify-center text-accent">
            <Wrench className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight">
              Sign in to Crowbar
            </h1>
            <p className="text-xs text-muted">
              Self-hosted Python modernization control plane
            </p>
          </div>
        </div>

        {authMeQuery.data?.dev_bypass && (
          <div className="rounded-lg border border-warning/40 bg-warning/10 p-3.5 text-xs space-y-2">
            <div className="flex items-center gap-2 font-medium text-warning">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>Local Dev Bypass Active (CROWBAR_DEV_BYPASS_AUTH=true)</span>
            </div>
            <p className="text-muted">
              Loopback development bypass is enabled. Continue directly or sign
              in with a passphrase/GitHub OAuth if configured.
            </p>
            <button
              type="button"
              onClick={() => submitPassphrase("")}
              disabled={submitting}
              className="w-full py-2 px-3 rounded-lg bg-warning text-background font-medium text-xs hover:opacity-90 disabled:opacity-50"
            >
              Continue with Local Dev Session
            </button>
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void submitPassphrase(passphrase);
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <label
              htmlFor="passphrase"
              className="block text-xs font-medium text-muted"
            >
              Team Admin Passphrase
            </label>
            <div className="relative">
              <KeyRound className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="passphrase"
                type="password"
                value={passphrase}
                onChange={(e) => setPassphrase(e.target.value)}
                placeholder="Enter CROWBAR_ADMIN_PASSPHRASE"
                className="w-full pl-9 pr-3 py-2 rounded-lg border border-border bg-surface-elevated text-sm text-foreground placeholder:text-muted/60 focus:outline-none focus:border-accent"
                required={!authMeQuery.data?.dev_bypass}
              />
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 px-4 rounded-lg bg-accent text-accent-foreground text-sm font-medium hover:opacity-95 disabled:opacity-50 transition-opacity"
          >
            {submitting ? "Signing in..." : "Sign in with Passphrase"}
          </button>
        </form>

        {authMeQuery.data?.oauth_configured && (
          <div className="pt-4 border-t border-border space-y-3">
            <div className="text-center text-xs text-muted">or</div>
            <a
              href="/api/auth/github/start"
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg border border-border bg-surface-elevated hover:bg-border/40 text-sm font-medium transition-colors"
            >
              <GitBranch className="h-4 w-4" />
              <span>Sign in with GitHub</span>
            </a>
          </div>
        )}
      </div>
    </div>
  );
}
