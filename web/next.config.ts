import type { NextConfig } from "next";

const base = "/costgate";

const config: NextConfig = {
  output: "export",
  basePath: base,
  trailingSlash: true,
  env: { NEXT_PUBLIC_BASE: base },
};

export default config;
