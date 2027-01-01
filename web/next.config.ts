import type { NextConfig } from "next";

// GitHub Pages serves the site from /costgate. Vercel serves it from the root.
const base = process.env.VERCEL ? "" : "/costgate";

const config: NextConfig = {
  output: "export",
  basePath: base,
  trailingSlash: true,
  env: { NEXT_PUBLIC_BASE: base },
};

export default config;
