import path from "path";
import type { NextConfig } from "next";

function buildContentSecurityPolicy(): string {
  const configuredApi = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  let apiOrigin = "";
  if (configuredApi) {
    try {
      apiOrigin = new URL(configuredApi).origin;
    } catch {
      apiOrigin = "";
    }
  }
  const isDev = process.env.NODE_ENV === "development";
  const devOrigins = isDev
    ? ["http://localhost:8000", "http://127.0.0.1:8000"]
    : [];

  const scriptSrc = isDev
    ? "script-src 'self' 'unsafe-inline' 'unsafe-eval'"
    : "script-src 'self' 'unsafe-inline'";

  const connectTargets = Array.from(
    new Set(["'self'", ...devOrigins, ...(apiOrigin ? [apiOrigin] : []), "https://*.supabase.co"])
  ).join(" ");

  const frameTargets = Array.from(
    new Set(["'self'", "blob:", ...devOrigins, ...(apiOrigin ? [apiOrigin] : []), "https://*.supabase.co"])
  ).join(" ");

  return [
    "default-src 'self'",
    scriptSrc,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src ${connectTargets}`,
    `frame-src ${frameTargets}`,
    "object-src 'self' blob:",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    root: path.resolve(__dirname),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    const backendUrl = process.env.BACKEND_URL?.trim().replace(/\/+$/, "");
    if (!backendUrl) {
      return [];
    }
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
  async headers() {
    const csp = buildContentSecurityPolicy();
    return [
      {
        source: "/((?!api/papers/[^/]+/pdf).*)",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
      {
        source: "/admin/:path*",
        headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }],
      },
    ];
  },
};

export default nextConfig;
