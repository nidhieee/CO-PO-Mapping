import type { NextConfig } from "next";

import path from "path";
import { loadEnvConfig } from "@next/env";

// Pinned to this folder (not the current working directory): the repo root has
// its own package.json / lockfile for the dev scripts, and letting Next infer
// that as the workspace root causes the "React Client Manifest" error.
const frontendRoot = path.resolve(__dirname);

// All configuration lives in ONE file: `.env` in the repository root (see
// `.env.example`). Real environment variables win over the file.
//
// That file also holds backend-only secrets (DATABASE_URL, the Supabase
// service-role key, ...). Next.js only ever puts NEXT_PUBLIC_* variables into
// browser code; as a second guard, everything else the file added is removed
// from this process again, so the frontend cannot use a secret by accident.
const repoRoot = path.resolve(frontendRoot, "..");
const alreadySet = new Set(Object.keys(process.env));
// forceReload: Next has already loaded (and cached) this folder's env files
loadEnvConfig(repoRoot, process.env.NODE_ENV !== "production", console, true);
for (const key of Object.keys(process.env)) {
  if (!alreadySet.has(key) && !key.startsWith("NEXT_PUBLIC_")) {
    delete process.env[key];
  }
}

const nextConfig: NextConfig = {
  outputFileTracingRoot: frontendRoot,
  turbopack: {
    root: frontendRoot,
  },
};

export default nextConfig;
