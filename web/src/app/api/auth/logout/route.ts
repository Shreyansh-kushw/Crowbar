import { NextRequest, NextResponse } from "next/server";
import { clearSessionCookies, verifyCsrfAndOrigin } from "@/lib/bff";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const check = await verifyCsrfAndOrigin(request);
  if (!check.ok) {
    return NextResponse.json({ detail: check.reason }, { status: check.status });
  }

  const response = NextResponse.json(
    { authenticated: false },
    { status: 200 },
  );
  return clearSessionCookies(response);
}
