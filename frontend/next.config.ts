import type { NextConfig } from "next";

const isGitHubPages = process.env.GITHUB_PAGES === "true";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  ...(isGitHubPages
    ? {
        output: "export",
        basePath: "/sauti-tanzania-ai",
        images: { unoptimized: true },
      }
    : {}),
};

export default nextConfig;
