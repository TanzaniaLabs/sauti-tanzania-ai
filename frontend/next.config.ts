import type { NextConfig } from "next";

const isGitHubPages = process.env.GITHUB_PAGES === "true";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_BASE_PATH: isGitHubPages ? "/sauti-tanzania-ai" : "",
  },
  ...(isGitHubPages
    ? {
        output: "export",
        basePath: "/sauti-tanzania-ai",
        images: { unoptimized: true },
      }
    : {}),
};

export default nextConfig;
