import { NextRequest, NextResponse } from "next/server";
import {
  applySessionCookies,
  getApiBaseUrl,
  verifyOriginOnly,
} from "@/lib/bff";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const originCheck = await verifyOriginOnly(request);
  if (!originCheck.ok) {
    return NextResponse.json(
      { detail: originCheck.reason },
      { status: originCheck.status },
    );
  }

  let body: { passphrase?: string } = {};
  try {
    const text = await request.text();
    if (text.trim()) {
      body = JSON.parse(text) as { passphrase?: string };
    }
  } catch {
    return NextResponse.json(
      { detail: "Invalid JSON request body" },
      { status: 400 },
    );
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/auth/passphrase`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ passphrase: body.passphrase ?? "" }),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Control plane API is unavailable" },
      { status: 502 },
    );
  }

  const payload = (await upstream.json().catch(() => ({}))) as {
    access_token?: string;
    token?: string;
    auth_mode?: string;
    detail?: string;
  };

  if (!upstream.ok) {
    return NextResponse.json(
      { detail: payload.detail || "Authentication failed" },
      { status: upstream.status },
    );
  }

  const jwtToken = payload.access_token || payload.token;
  if (!jwtToken) {
    return NextResponse.json(
      { detail: "Control plane did not issue a session token" },
      { status: 502 },
    );
  }

  const response = NextResponse.json(
    {
      authenticated: true,
      auth_mode: payload.auth_mode ?? "passphrase",
    },
    { status: 200 },
  );
  return applySessionCookies(response, jwtToken);
}
