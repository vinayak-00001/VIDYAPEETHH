import { NextRequest } from "next/server";

export const ADMIN_SESSION_COOKIE = "vidyapeethh_admin_session";
export const ADMIN_SESSION_MAX_AGE_SECONDS = 60 * 60 * 8;

export function getBackendBaseUrl(): string {
  const configured = process.env.BACKEND_URL || process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL;
  if (configured && configured.trim()) {
    return configured.trim().replace(/\/$/, "");
  }
  if (process.env.NODE_ENV === "production" && process.env.VERCEL === "1") {
    throw new Error(
      "BACKEND_URL or API_INTERNAL_URL or NEXT_PUBLIC_API_URL must be configured on Vercel production."
    );
  }
  return "http://127.0.0.1:8000";
}

export function getSessionCookieOptions(maxAgeSeconds: number) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: maxAgeSeconds,
  };
}

export function isSameOriginRequest(request: NextRequest): boolean {
  const fetchSite = (request.headers.get("sec-fetch-site") || "").toLowerCase();
  if (fetchSite && fetchSite !== "same-origin" && fetchSite !== "none") {
    return false;
  }

  const origin = request.headers.get("origin");
  if (!origin) {
    return true;
  }

  const host =
    request.headers.get("x-forwarded-host") || request.headers.get("host");
  if (!host) {
    return false;
  }

  try {
    const parsedOrigin = new URL(origin);
    return parsedOrigin.host.toLowerCase() === host.toLowerCase();
  } catch {
    return false;
  }
}
