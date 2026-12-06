import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next",
  allowedDevOrigins: ["localhost", "127.0.0.1"],
  outputFileTracingRoot: process.cwd(),
  // Keep long-running scraper requests open up to Node's maximum timer duration.
  experimental: { proxyTimeout: 2_147_483_647 },
  async rewrites() {
    const backendUrl = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};

export default nextConfig;
