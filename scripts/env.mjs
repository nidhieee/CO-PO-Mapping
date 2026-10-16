// Shared helpers for scripts/dev.mjs and scripts/setup.mjs.

import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const BACKEND_DIR = path.join(ROOT, "backend");
export const FRONTEND_DIR = path.join(ROOT, "frontend");
export const IS_WINDOWS = process.platform === "win32";

/** The one env file for the backend, the frontend and these scripts. */
export const ENV_FILE = path.join(ROOT, ".env");
export const ENV_EXAMPLE_FILE = path.join(ROOT, ".env.example");

const DEFAULTS = {
  PYTHON: IS_WINDOWS ? "python" : "python3",
  BACKEND_PORT: "8000",
  FRONTEND_PORT: "3000",
};

/**
 * The dev scripts' own settings (PYTHON, BACKEND_PORT, FRONTEND_PORT): the
 * defaults, overridden by the root .env, overridden by real environment
 * variables. Every other key in .env is ignored here — the backend and the
 * frontend read the file themselves.
 */
export function loadDevEnv() {
  const config = { ...DEFAULTS };
  if (existsSync(ENV_FILE)) {
    for (const rawLine of readFileSync(ENV_FILE, "utf8").split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#")) continue;
      const eq = line.indexOf("=");
      if (eq === -1) continue;
      const key = line.slice(0, eq).trim();
      const value = line.slice(eq + 1).trim().replace(/^(["'])(.*)\1$/, "$2");
      if (key in DEFAULTS && value) config[key] = value;
    }
  }
  for (const key of Object.keys(DEFAULTS)) {
    if (process.env[key]) config[key] = process.env[key];
  }
  return config;
}

const useColour = process.stdout.isTTY && !process.env.NO_COLOR;
const paint = (code) => (text) => (useColour ? `\x1b[${code}m${text}\x1b[0m` : text);

export const colour = {
  red: paint(31),
  green: paint(32),
  yellow: paint(33),
  blue: paint(34),
  magenta: paint(35),
  cyan: paint(36),
  dim: paint(2),
  bold: paint(1),
};
