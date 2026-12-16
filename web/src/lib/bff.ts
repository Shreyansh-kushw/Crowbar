import { randomBytes } from "node:crypto";
import { cookies, headers } from "next/headers";
import type { NextRequest, NextResponse } from "next/server";
import {
  buildCsrfCookieOptions,
  buildOAuthStateCookieOptions,
  buildSessionCookieOptions,
  CSRF_COOKIE_NAME,
  CSRF_HEADER_NAME,
  OAUTH_STATE_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  verifyCsrfTokens,
  verifyRequestOrigin,
} from "./bff-security.ts";

export {
  CSRF_COOKIE_NAME,
  CSRF_HEADER_NAME,
  OAUTH_STATE_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  buildOAuthStateCookieOptions,
};

export function getApiBaseUrl(): string {
  return (process.env.CROWBAR_API_URL || "http://localhost:8000").replace(
    /\/+$/,
    "",
  );
}

export function isCookieSecure(): boolean {
  return process.env.CROWBAR_COOKIE_SECURE === "true";
}

export async function verifyOriginOnly(
  request: NextRequest,
): Promise<{ ok: true } | { ok: false; reason: string; status: number }> {
  const headerStore = await headers();
  const origin = request.headers.get("origin") ?? headerStore.get("origin");
  const referer = request.headers.get("referer") ?? headerStore.get("referer");
  const host =
    request.headers.get("x-forwarded-host")?.split(",")[0]?.trim() ||
    request.headers.get("host") ||
    headerStore.get("x-forwarded-host")?.split(",")[0]?.trim() ||
    headerStore.get("host");

  if (!verifyRequestOrigin(origin, referer, host)) {
    return {
      ok: false,
      reason: "Origin verification failed",
      status: 403,
    };
  }
  return { ok: true };
}

export async function verifyCsrfAndOrigin(
  request: NextRequest,
): Promise<{ ok: true } | { ok: false; reason: string; status: number }> {
  const originCheck = await verifyOriginOnly(request);
  if (!originCheck.ok) {
    return originCheck;
  }

  const cookieStore = await cookies();
  const cookieToken = cookieStore.get(CSRF_COOKIE_NAME)?.value;
  const headerToken = request.headers.get(CSRF_HEADER_NAME);

  if (!verifyCsrfTokens(headerToken, cookieToken)) {
    return {
      ok: false,
      reason: "CSRF verification failed",
      status: 403,
    };
  }

  return { ok: true };
}

export function applySessionCookies(
  response: NextResponse,
  jwtToken: string,
): NextResponse {
  const secure = isCookieSecure();
  const csrfToken = randomBytes(32).toString("hex");

  response.cookies.set(
    SESSION_COOKIE_NAME,
    jwtToken,
    buildSessionCookieOptions(secure),
  );
  response.cookies.set(
    CSRF_COOKIE_NAME,
    csrfToken,
    buildCsrfCookieOptions(secure),
  );
  return response;
}

export function clearSessionCookies(response: NextResponse): NextResponse {
  const secure = isCookieSecure();

  response.cookies.set(SESSION_COOKIE_NAME, "", {
    ...buildSessionCookieOptions(secure, 0),
  });
  response.cookies.set(CSRF_COOKIE_NAME, "", {
    ...buildCsrfCookieOptions(secure, 0),
  });
  return response;
}
