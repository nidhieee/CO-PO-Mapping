// npm run dev — starts the backend (uvicorn), the extraction worker
// (python -m worker) and the frontend (next dev) together, prefixes their
// logs, and stops all three when any one exits or the terminal is
// interrupted/closed.
//
// It has nothing to do with Ollama: it never checks for, starts or stops it.
// The app runs without Ollama; start it yourself (ollama serve) only when you
// need extraction.

import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import readline from "node:readline";
import treeKill from "tree-kill";
import { BACKEND_DIR, ENV_FILE, FRONTEND_DIR, IS_WINDOWS, colour, loadDevEnv } from "./env.mjs";

const config = loadDevEnv();
const BACKEND_URL = `http://127.0.0.1:${config.BACKEND_PORT}`;
const FRONTEND_URL = `http://localhost:${config.FRONTEND_PORT}`;
const BACKEND_READY_TIMEOUT_MS = 60_000;

const info = (message) => console.log(`${colour.dim("[dev]")} ${message}`);

// ─── Preflight ──────────────────────────────────────────────────────────────

function checkPython() {
  const result = spawnSync(config.PYTHON, ["--version"], { encoding: "utf8" });
  if (result.error || result.status !== 0) {
    return `"${config.PYTHON}" is not available. Fix: install Python 3.13, or set PYTHON=<path to python> in .env`;
  }
  return null;
}

/** A port is busy if we cannot listen on it (checked on IPv4 loopback and on all interfaces). */
function canListen(port, host) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", (err) => resolve(err.code !== "EADDRINUSE" && err.code !== "EACCES"));
    server.once("listening", () => server.close(() => resolve(true)));
    server.listen({ port, host, exclusive: true });
  });
}

async function isPortFree(port) {
  return (await canListen(port, "127.0.0.1")) && (await canListen(port, undefined));
}

/** PID of the process listening on a TCP port, or null if it cannot be determined. */
function findPidOnPort(port) {
  if (IS_WINDOWS) {
    const result = spawnSync("netstat", ["-ano", "-p", "TCP"], { encoding: "utf8" });
    for (const line of (result.stdout || "").split(/\r?\n/)) {
      const parts = line.trim().split(/\s+/);
      // Proto  Local Address  Foreign Address  State  PID
      if (parts.length >= 5 && parts[3] === "LISTENING" && parts[1].endsWith(`:${port}`)) {
        return parts[4];
      }
    }
    return null;
  }
  const result = spawnSync("lsof", ["-ti", `tcp:${port}`, "-sTCP:LISTEN"], { encoding: "utf8" });
  return (result.stdout || "").split(/\s+/).filter(Boolean)[0] ?? null;
}

async function checkPort(name, port) {
  if (!/^\d+$/.test(port)) {
    return `${name}=${port} is not a valid port number. Fix: correct it in .env`;
  }
  if (await isPortFree(Number(port))) return null;
  const pid = findPidOnPort(port);
  const killCommand = IS_WINDOWS ? `taskkill /PID ${pid ?? "<pid>"} /T /F` : `kill -9 ${pid ?? "<pid>"}`;
  return `Port ${port} (${name}) is busy${pid ? ` — PID ${pid}` : ""}. Fix: ${killCommand}`;
}

async function preflight() {
  const problems = [
    checkPython(),
    existsSync(ENV_FILE)
      ? null
      : ".env is missing in the repo root. Fix: run npm run setup (or copy .env.example to .env), then fill it in",
    existsSync(path.join(FRONTEND_DIR, "node_modules"))
      ? null
      : "frontend/node_modules is missing. Fix: run npm run setup",
    await checkPort("BACKEND_PORT", config.BACKEND_PORT),
    await checkPort("FRONTEND_PORT", config.FRONTEND_PORT),
  ].filter(Boolean);

  if (problems.length > 0) {
    console.error(colour.red("✖ Cannot start the dev stack:"));
    for (const problem of problems) console.error(colour.red(`  • ${problem}`));
    process.exit(1);
  }
}

async function isReachable(url, timeoutMs) {
  try {
    await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
    return true;
  } catch {
    return false;
  }
}

// ─── Processes ──────────────────────────────────────────────────────────────

/** name -> { child, exited } */
const processes = new Map();
let shuttingDown = false;

function start(name, paintPrefix, command, args, options) {
  const child = spawn(command, args, { ...options, stdio: ["ignore", "pipe", "pipe"] });
  const entry = { child, exited: false };
  processes.set(name, entry);

  const prefix = paintPrefix(`[${name}]`);
  for (const stream of [child.stdout, child.stderr]) {
    readline.createInterface({ input: stream }).on("line", (line) => console.log(`${prefix} ${line}`));
  }

  child.once("error", (err) => {
    entry.exited = true;
    shutdown(`${name} could not be started (${err.message})`, 1);
  });
  child.once("exit", (code, signal) => {
    entry.exited = true;
    shutdown(`${name} exited (${signal ?? `code ${code}`})`, code === 0 ? 0 : 1);
  });
}

function killTree(name, entry) {
  return new Promise((resolve) => {
    if (entry.exited || entry.child.pid === undefined) return resolve(`${name}: already stopped`);
    // tree-kill runs `taskkill /PID <pid> /T /F` on Windows and signals the
    // whole process group elsewhere, so reloader/worker children die too.
    treeKill(entry.child.pid, "SIGKILL", (err) => {
      resolve(err && !entry.exited ? `${name}: could not be stopped (${err.message})` : `${name}: stopped`);
    });
  });
}

async function shutdown(reason, exitCode) {
  if (shuttingDown) return;
  shuttingDown = true;
  console.log("");
  info(`${reason} — stopping the dev stack...`);
  const results = await Promise.all([...processes].map(([name, entry]) => killTree(name, entry)));
  for (const result of results) info(result);
  process.exit(exitCode);
}

function onSignal(signal) {
  if (shuttingDown) {
    // Second Ctrl+C: don't wait for the process trees to die
    info(`${signal} again — forcing exit.`);
    process.exit(1);
  }
  shutdown(`Received ${signal}`, 0);
}

// SIGHUP = terminal window closed; SIGBREAK = Ctrl+Break on Windows
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"]) {
  process.on(signal, () => onSignal(signal));
}

async function waitForBackend() {
  const deadline = Date.now() + BACKEND_READY_TIMEOUT_MS;
  while (Date.now() < deadline && !shuttingDown) {
    if (await isReachable(`${BACKEND_URL}/docs`, 2000)) return true;
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  return false;
}

// ─── Main ───────────────────────────────────────────────────────────────────

await preflight();

if (config.FRONTEND_PORT !== "3000") {
  console.warn(
    colour.yellow(
      `⚠ FRONTEND_PORT=${config.FRONTEND_PORT}: the backend only allows browser requests from port 3000 (CORS in backend/main.py).`
    )
  );
}

info(
  `Starting backend on ${BACKEND_URL}, the extraction worker and frontend on ${FRONTEND_URL} (Ctrl+C stops all three)`
);

// UTF-8 for Python's own I/O, so text such as "−" or "≤" in a document can never
// crash the backend or the worker on a Windows console (cp1252) — QF-6
const pythonEnv = { ...process.env, PYTHONUNBUFFERED: "1", PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8" };

start(
  "backend",
  colour.cyan,
  config.PYTHON,
  ["-m", "uvicorn", "main:app", "--reload", "--port", config.BACKEND_PORT],
  { cwd: BACKEND_DIR, env: pythonEnv }
);

// Runs the queued Course Policy / Question Paper extractions, one at a time
start("worker", colour.blue, config.PYTHON, ["-m", "worker"], {
  cwd: BACKEND_DIR,
  env: pythonEnv,
});

const frontendEnv = { ...process.env, PORT: config.FRONTEND_PORT };
if (config.BACKEND_PORT !== "8000") {
  // Keep the frontend pointed at the backend when it runs on a non-default port
  frontendEnv.NEXT_PUBLIC_API_BASE_URL = BACKEND_URL;
}
// npm is npm.cmd on Windows, which needs a shell to run
start("frontend", colour.magenta, "npm", ["run", "dev"], {
  cwd: FRONTEND_DIR,
  env: frontendEnv,
  shell: IS_WINDOWS,
});

if (await waitForBackend()) {
  console.log("");
  info(colour.green("✔ Dev stack is up"));
} else if (!shuttingDown) {
  console.log("");
  info(
    colour.yellow(
      `⚠ Backend did not answer on ${BACKEND_URL}/docs within 60 s — check the [backend] lines above.`
    )
  );
}
if (!shuttingDown) {
  info(`  Frontend: ${colour.bold(FRONTEND_URL)}`);
  info(`  Backend:  ${colour.bold(BACKEND_URL)}  (API docs: ${BACKEND_URL}/docs)`);
}
