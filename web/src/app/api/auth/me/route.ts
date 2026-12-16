import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { getApiBaseUrl, SESSION_COOKIE_NAME } from "@/lib/bff";

export const dynamic = "force-dynamic";

export async function GET(): Promise<NextResponse> {
  const cookieStore = await cookies();
  const sessionToken = cookieStore.get(SESSION_COOKIE_NAME)?.value;

  const headers: Record<string, string> = {};
  if (sessionToken) {
    headers.Authorization = `Bearer ${sessionToken}`;
  }

  try {
    const upstream = await fetch(`${getApiBaseUrl()}/api/v1/auth/me`, {
      headers,
      cache: "no-store",
    });
    const payload = await upstream.json().catch(() => ({}));
    return NextResponse.json(payload, { status: upstream.status });
  } catch {
    return NextResponse.json(
      {
        authenticated: false,
        auth_mode: "unavailable",
        oauth_configured: Boolean(process.env.GITHUB_OAUTH_CLIENT_ID?.trim()),
        dev_bypass: process.env.CROWBAR_DEV_BYPASS_AUTH === "true",
      },
      { status: 502 },
    );
  }
}
