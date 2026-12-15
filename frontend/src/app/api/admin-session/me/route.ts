import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  getBackendBaseUrl,
  getSessionCookieOptions,
} from "@/lib/server-auth";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(ADMIN_SESSION_COOKIE)?.value;
  if (!token) {
    return NextResponse.json(
      { detail: "Not authenticated." },
      { status: 401, headers: { "Cache-Control": "no-store" } }
    );
  }

  let backendRes: Response;
  try {
    backendRes = await fetch(`${getBackendBaseUrl()}/api/admin/auth/me`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Authentication service is unavailable." },
      { status: 503, headers: { "Cache-Control": "no-store" } }
    );
  }

  if (!backendRes.ok) {
    const res = NextResponse.json(
      { detail: "Session expired or revoked." },
      { status: 401, headers: { "Cache-Control": "no-store" } }
    );
    res.cookies.set(ADMIN_SESSION_COOKIE, "", getSessionCookieOptions(0));
    return res;
  }

  const admin = await backendRes.json();
  return NextResponse.json(
    { admin, access_token: token },
    { status: 200, headers: { "Cache-Control": "no-store" } }
  );
}
