import { timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE_NAME = "crowbar_session";
export const CSRF_COOKIE_NAME = "crowbar_csrf";
export const OAUTH_STATE_COOKIE_NAME = "crowbar_oauth_state";
export const CSRF_HEADER_NAME = "x-crowbar-csrf";

export interface CookieOptions {
  httpOnly: boolean;
  sameSite: "lax";
  secure: boolean;
  path: string;
  maxAge: number;
}

function timingSafeStringEqual(
  a: string | null | undefined,
  b: string | null | undefined,
): boolean {
  if (!a || !b) {
    return false;
  }
  const bufA = Buffer.from(a, "utf8");
  const bufB = Buffer.from(b, "utf8");
  if (bufA.length !== bufB.length) {
    return false;
  }
  return timingSafeEqual(bufA, bufB);
}

export function verifyCsrfTokens(
  headerToken: string | null | undefined,
  cookieToken: string | null | undefined,
): boolean {
  return timingSafeStringEqual(headerToken, cookieToken);
}

export function verifyOAuthState(
  queryState: string | null | undefined,
  cookieState: string | null | undefined,
): boolean {
  return timingSafeStringEqual(queryState, cookieState);
}

function extractHttpHost(rawUrl: string): string | null {
  try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return parsed.host.toLowerCase();
  } catch {
    return null;
  }
}

export function verifyRequestOrigin(
  originHeader: string | null | undefined,
  refererHeader: string | null | undefined,
  hostHeader: string | null | undefined,
): boolean {
  if (!hostHeader || !hostHeader.trim()) {
    return false;
  }
  const expectedHost = hostHeader.trim().toLowerCase();

  if (originHeader) {
    const originHost = extractHttpHost(originHeader);
    return originHost !== null && originHost === expectedHost;
  }

  if (refererHeader) {
    const refererHost = extractHttpHost(refererHeader);
    return refererHost !== null && refererHost === expectedHost;
  }

  return false;
}

export function buildSessionCookieOptions(
  isSecure: boolean,
  maxAgeSeconds = 60 * 60 * 12,
): CookieOptions {
  return {
    httpOnly: true,
    sameSite: "lax",
    secure: isSecure,
    path: "/",
    maxAge: maxAgeSeconds,
  };
}

export function buildCsrfCookieOptions(
  isSecure: boolean,
  maxAgeSeconds = 60 * 60 * 12,
): CookieOptions {
  return {
    httpOnly: false,
    sameSite: "lax",
    secure: isSecure,
    path: "/",
    maxAge: maxAgeSeconds,
  };
}

export function buildOAuthStateCookieOptions(
  isSecure: boolean,
  maxAgeSeconds = 600,
): CookieOptions {
  return {
    httpOnly: true,
    sameSite: "lax",
    secure: isSecure,
    path: "/",
    maxAge: maxAgeSeconds,
  };
}

export function buildSseProxyHeaders(): Record<string, string> {
  return {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache, no-transform",
    Connection: "keep-alive",
    "X-Accel-Buffering": "no",
  };
}
