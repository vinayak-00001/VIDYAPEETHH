import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  getBackendBaseUrl,
  getSessionCookieOptions,
  isSameOriginRequest,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  if (!isSameOriginRequest(request)) {
    return NextResponse.json(
      { detail: "Cross-origin logout request rejected." },
      { status: 403 }
    );
  }

  const authHeader = request.headers.get("authorization");
  const bearerToken =
    authHeader && authHeader.toLowerCase().startsWith("bearer ")
      ? authHeader.slice(7).trim()
      : null;
  const cookieToken = request.cookies.get(ADMIN_SESSION_COOKIE)?.value;
  const token = bearerToken || cookieToken || null;

  if (token) {
    try {
      await fetch(`${getBackendBaseUrl()}/api/admin/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
    } catch {
      // Clear local session cookie even if backend is temporarily unreachable
    }
  }

  const res = NextResponse.json(
    { status: "logged_out" },
    { status: 200, headers: { "Cache-Control": "no-store" } }
  );
  res.cookies.set(ADMIN_SESSION_COOKIE, "", getSessionCookieOptions(0));
  return res;
}
