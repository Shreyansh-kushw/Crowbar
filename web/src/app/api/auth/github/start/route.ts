import { randomBytes } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import {
  buildOAuthStateCookieOptions,
  isCookieSecure,
  OAUTH_STATE_COOKIE_NAME,
} from "@/lib/bff";

export async function GET(request: NextRequest): Promise<NextResponse> {
  const clientId = process.env.GITHUB_OAUTH_CLIENT_ID?.trim();
  if (!clientId) {
    return NextResponse.json(
      { detail: "GitHub OAuth is not configured" },
      { status: 503 },
    );
  }

  const state = randomBytes(32).toString("hex");
  const publicBase = (
    process.env.CROWBAR_PUBLIC_URL || request.nextUrl.origin
  ).replace(/\/+$/, "");
  const redirectUri = `${publicBase}/api/auth/github/callback`;

  const authorizeUrl = new URL("https://github.com/login/oauth/authorize");
  authorizeUrl.searchParams.set("client_id", clientId);
  authorizeUrl.searchParams.set("redirect_uri", redirectUri);
  authorizeUrl.searchParams.set("scope", "repo read:user");
  authorizeUrl.searchParams.set("state", state);

  const response = NextResponse.redirect(authorizeUrl);
  response.cookies.set(
    OAUTH_STATE_COOKIE_NAME,
    state,
    buildOAuthStateCookieOptions(isCookieSecure(), 600),
  );
  return response;
}
