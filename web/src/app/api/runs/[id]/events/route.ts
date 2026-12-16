import { cookies } from "next/headers";
import { NextRequest } from "next/server";
import { getApiBaseUrl, SESSION_COOKIE_NAME } from "@/lib/bff";
import { buildSseProxyHeaders } from "@/lib/bff-security";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
): Promise<Response> {
  const { id } = await context.params;
  const cookieStore = await cookies();
  const sessionToken = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  const devBypass = process.env.CROWBAR_DEV_BYPASS_AUTH === "true";

  if (!sessionToken && !devBypass) {
    return new Response("Unauthorized", { status: 401 });
  }

  const upstreamUrl = new URL(
    `${getApiBaseUrl()}/api/v1/runs/${encodeURIComponent(id)}/events`,
  );
  const afterSeq = request.nextUrl.searchParams.get("after_seq");
  if (afterSeq) {
    upstreamUrl.searchParams.set("after_seq", afterSeq);
  }

  const headers: Record<string, string> = { Accept: "text/event-stream" };
  if (sessionToken) {
    headers.Authorization = `Bearer ${sessionToken}`;
  }
  const lastEventId = request.headers.get("Last-Event-ID");
  if (lastEventId) {
    headers["Last-Event-ID"] = lastEventId;
  }

  let upstream: Response;
  try {
    upstream = await fetch(upstreamUrl, { headers, cache: "no-store" });
  } catch {
    return new Response("Control plane API unavailable", { status: 502 });
  }

  if (!upstream.ok || !upstream.body) {
    return new Response(upstream.statusText || "SSE upstream error", {
      status: upstream.status || 502,
    });
  }

  const reader = upstream.body.getReader();
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const onAbort = () => {
        reader.cancel().catch(() => {});
      };
      request.signal.addEventListener("abort", onAbort, { once: true });
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          controller.enqueue(value);
        }
      } finally {
        request.signal.removeEventListener("abort", onAbort);
        controller.close();
      }
    },
    cancel() {
      reader.cancel().catch(() => {});
    },
  });

  return new Response(stream, {
    headers: buildSseProxyHeaders(),
  });
}
