import type { NextConfig } from "next";

import path from "path";

// Pinned to this folder (not the current working directory): the repo root has
// its own package.json / lockfile for the dev scripts, and letting Next infer
// that as the workspace root causes the "React Client Manifest" error.
const frontendRoot = path.resolve(__dirname);

const nextConfig: NextConfig = {
  outputFileTracingRoot: frontendRoot,
  turbopack: {
    root: frontendRoot,
  },
};

export default nextConfig;
