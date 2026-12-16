import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  buildCsrfCookieOptions,
  buildOAuthStateCookieOptions,
  buildSessionCookieOptions,
  buildSseProxyHeaders,
  verifyCsrfTokens,
  verifyOAuthState,
  verifyRequestOrigin,
} from "../src/lib/bff-security.ts";

describe("BFF security helpers", () => {
  it("verifyCsrfTokens accepts matching non-empty tokens", () => {
    const token = "a".repeat(64);
    assert.equal(verifyCsrfTokens(token, token), true);
  });

  it("verifyCsrfTokens rejects empty, mismatched, or differing-length tokens", () => {
    assert.equal(verifyCsrfTokens("", ""), false);
    assert.equal(verifyCsrfTokens(undefined, "abc"), false);
    assert.equal(verifyCsrfTokens("abc", null), false);
    assert.equal(verifyCsrfTokens("abc", "abd"), false);
    assert.equal(verifyCsrfTokens("short", "much-longer-token"), false);
  });

  it("verifyRequestOrigin accepts matching Origin or Referer host", () => {
    assert.equal(
      verifyRequestOrigin("http://localhost:3000", null, "localhost:3000"),
      true,
    );
    assert.equal(
      verifyRequestOrigin("https://crowbar.internal", null, "Crowbar.Internal"),
      true,
    );
    assert.equal(
      verifyRequestOrigin(
        null,
        "http://localhost:3000/repositories/123",
        "localhost:3000",
      ),
      true,
    );
  });

  it("verifyRequestOrigin rejects cross-origin, opaque, or missing headers", () => {
    assert.equal(
      verifyRequestOrigin("https://evil.example", null, "localhost:3000"),
      false,
    );
    assert.equal(
      verifyRequestOrigin(null, "https://evil.example/phish", "localhost:3000"),
      false,
    );
    assert.equal(verifyRequestOrigin("null", null, "localhost:3000"), false);
    assert.equal(verifyRequestOrigin(null, null, "localhost:3000"), false);
    assert.equal(
      verifyRequestOrigin("http://localhost:3000", null, ""),
      false,
    );
    assert.equal(
      verifyRequestOrigin("javascript:alert(1)", null, "localhost:3000"),
      false,
    );
  });

  it("verifyOAuthState enforces timing-safe equality and rejects missing or mismatched state", () => {
    const state = "9f86d081884c7d659a2feaa0c55ad015";
    assert.equal(verifyOAuthState(state, state), true);
    assert.equal(verifyOAuthState(undefined, state), false);
    assert.equal(verifyOAuthState(state, ""), false);
    assert.equal(verifyOAuthState("different", state), false);
    assert.equal(
      verifyOAuthState("9f86d081884c7d659a2feaa0c55ad016", state),
      false,
    );
  });

  it("buildSessionCookieOptions honors CROWBAR_COOKIE_SECURE flag for localhost and TLS", () => {
    const prev = process.env.CROWBAR_COOKIE_SECURE;
    try {
      process.env.CROWBAR_COOKIE_SECURE = "false";
      const localOpts = buildSessionCookieOptions(
        process.env.CROWBAR_COOKIE_SECURE === "true",
      );
      assert.deepEqual(localOpts, {
        httpOnly: true,
        sameSite: "lax",
        secure: false,
        path: "/",
        maxAge: 43200,
      });

      process.env.CROWBAR_COOKIE_SECURE = "true";
      const tlsOpts = buildSessionCookieOptions(
        process.env.CROWBAR_COOKIE_SECURE === "true",
      );
      assert.deepEqual(tlsOpts, {
        httpOnly: true,
        sameSite: "lax",
        secure: true,
        path: "/",
        maxAge: 43200,
      });
    } finally {
      if (prev === undefined) {
        delete process.env.CROWBAR_COOKIE_SECURE;
      } else {
        process.env.CROWBAR_COOKIE_SECURE = prev;
      }
    }
  });

  it("buildCsrfCookieOptions and buildOAuthStateCookieOptions return expected flags", () => {
    assert.equal(buildCsrfCookieOptions(false).httpOnly, false);
    assert.equal(buildCsrfCookieOptions(false).sameSite, "lax");
    assert.equal(buildOAuthStateCookieOptions(true).httpOnly, true);
    assert.equal(buildOAuthStateCookieOptions(true).secure, true);
    assert.equal(buildOAuthStateCookieOptions(true).maxAge, 600);
  });

  it("buildSseProxyHeaders disables proxy buffering and caching", () => {
    assert.deepEqual(buildSseProxyHeaders(), {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    });
  });
});
