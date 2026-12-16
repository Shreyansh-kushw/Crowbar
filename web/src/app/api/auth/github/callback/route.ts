import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";
import {
  applySessionCookies,
  buildOAuthStateCookieOptions,
  getApiBaseUrl,
  isCookieSecure,
  OAUTH_STATE_COOKIE_NAME,
} from "@/lib/bff";
import { verifyOAuthState } from "@/lib/bff-security";

export async function GET(request: NextRequest): Promise<NextResponse> {
  const cookieStore = await cookies();
  const cookieState = cookieStore.get(OAUTH_STATE_COOKIE_NAME)?.value;
  const queryState = request.nextUrl.searchParams.get("state");
  const code = request.nextUrl.searchParams.get("code");
  const oauthError = request.nextUrl.searchParams.get("error");
  const secure = isCookieSecure();

  if (!verifyOAuthState(queryState, cookieState)) {
    const res = NextResponse.json(
      { detail: "Invalid OAuth state parameter" },
      { status: 403 },
    );
    res.cookies.set(OAUTH_STATE_COOKIE_NAME, "", {
      ...buildOAuthStateCookieOptions(secure, 0),
    });
    return res;
  }

  const publicBase = (
    process.env.CROWBAR_PUBLIC_URL || request.nextUrl.origin
  ).replace(/\/+$/, "");

  if (oauthError) {
    const res = NextResponse.redirect(
      new URL(`/login?error=${encodeURIComponent(oauthError)}`, publicBase),
    );
    res.cookies.set(OAUTH_STATE_COOKIE_NAME, "", {
      ...buildOAuthStateCookieOptions(secure, 0),
    });
    return res;
  }

  if (!code) {
    const res = NextResponse.json(
      { detail: "Missing OAuth authorization code" },
      { status: 400 },
    );
    res.cookies.set(OAUTH_STATE_COOKIE_NAME, "", {
      ...buildOAuthStateCookieOptions(secure, 0),
    });
    return res;
  }

  const redirectUri = `${publicBase}/api/auth/github/callback`;
  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/auth/oauth/github`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code, redirect_uri: redirectUri }),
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
    detail?: string;
  };

  if (!upstream.ok) {
    const res = NextResponse.json(
      { detail: payload.detail || "GitHub OAuth code exchange failed" },
      { status: upstream.status },
    );
    res.cookies.set(OAUTH_STATE_COOKIE_NAME, "", {
      ...buildOAuthStateCookieOptions(secure, 0),
    });
    return res;
  }

  const jwtToken = payload.access_token || payload.token;
  if (!jwtToken) {
    const res = NextResponse.json(
      { detail: "Control plane did not issue a session token" },
      { status: 502 },
    );
    res.cookies.set(OAUTH_STATE_COOKIE_NAME, "", {
      ...buildOAuthStateCookieOptions(secure, 0),
    });
    return res;
  }

  const response = NextResponse.redirect(new URL("/repositories", publicBase));
  response.cookies.set(OAUTH_STATE_COOKIE_NAME, "", {
    ...buildOAuthStateCookieOptions(secure, 0),
  });
  return applySessionCookies(response, jwtToken);
}
