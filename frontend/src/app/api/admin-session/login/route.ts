import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  ADMIN_SESSION_MAX_AGE_SECONDS,
  getBackendBaseUrl,
  getSessionCookieOptions,
  isSameOriginRequest,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  if (!isSameOriginRequest(request)) {
    return NextResponse.json(
      { detail: "Cross-origin session login request rejected." },
      { status: 403 }
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { detail: "Invalid login payload." },
      { status: 400 }
    );
  }

  const forwardHeaders: Record<string, string> = {
    "Content-Type": "application/json",
  };
  const ua = request.headers.get("user-agent");
  if (ua) forwardHeaders["User-Agent"] = ua;

  let backendRes: Response;
  try {
    backendRes = await fetch(`${getBackendBaseUrl()}/api/admin/auth/login`, {
      method: "POST",
      headers: forwardHeaders,
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Authentication service is unavailable." },
      { status: 503 }
    );
  }

  const responseData = await backendRes
    .json()
    .catch(() => ({ detail: "Authentication request failed." }));

  if (!backendRes.ok) {
    const errHeaders = new Headers({ "Cache-Control": "no-store" });
    const retryAfter = backendRes.headers.get("Retry-After");
    if (retryAfter) errHeaders.set("Retry-After", retryAfter);
    return NextResponse.json(responseData, {
      status: backendRes.status,
      headers: errHeaders,
    });
  }

  const token =
    typeof responseData?.access_token === "string"
      ? responseData.access_token
      : "";
  if (!token) {
    return NextResponse.json(
      { detail: "Authentication response did not contain an access token." },
      { status: 502 }
    );
  }

  const res = NextResponse.json(responseData, {
    status: 200,
    headers: { "Cache-Control": "no-store" },
  });
  res.cookies.set(
    ADMIN_SESSION_COOKIE,
    token,
    getSessionCookieOptions(ADMIN_SESSION_MAX_AGE_SECONDS)
  );
  return res;
}
