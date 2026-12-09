import type { NextConfig } from "next";

// The browser only ever talks to this Next.js origin. /api/* is rewritten to
// the FastAPI backend, so the auth cookie stays first-party (no cross-site
// cookie problems). BACKEND_URL comes from the environment.
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
      },
    },
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/:path*`,
      },
    ];
  },
};

export default nextConfig;
