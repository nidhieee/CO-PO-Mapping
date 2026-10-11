// Shared helpers for scripts/dev.mjs and scripts/setup.mjs.

import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const BACKEND_DIR = path.join(ROOT, "backend");
export const FRONTEND_DIR = path.join(ROOT, "frontend");
export const IS_WINDOWS = process.platform === "win32";

const DEFAULTS = {
  PYTHON: IS_WINDOWS ? "python" : "python3",
  BACKEND_PORT: "8000",
  FRONTEND_PORT: "3000",
  OLLAMA_URL: "http://127.0.0.1:11434",
};

/** Reads the optional root .env.dev (KEY=VALUE lines, # comments) over the defaults. */
export function loadDevEnv() {
  const config = { ...DEFAULTS };
  const file = path.join(ROOT, ".env.dev");
  if (!existsSync(file)) return config;

  for (const rawLine of readFileSync(file, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq === -1) continue;
    const key = line.slice(0, eq).trim();
    const value = line.slice(eq + 1).trim().replace(/^(["'])(.*)\1$/, "$2");
    if (key in DEFAULTS && value) config[key] = value;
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
