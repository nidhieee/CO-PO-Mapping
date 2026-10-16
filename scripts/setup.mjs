// npm run setup — one-time install on a new machine:
//   <PYTHON> -m pip install -r backend/requirements.txt
//   npm install            (in frontend/)
//   .env                   (created from .env.example if it does not exist)
//   TEMPLATE_SIGNING_KEY   (generated into .env if it is missing or empty)

import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { appendFileSync, copyFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { ENV_EXAMPLE_FILE, ENV_FILE, FRONTEND_DIR, IS_WINDOWS, ROOT, colour, loadDevEnv } from "./env.mjs";

const { PYTHON } = loadDevEnv();

function run(label, command, args, cwd) {
  console.log(colour.bold(`\n▶ ${label}`));
  console.log(colour.dim(`  ${command} ${args.join(" ")}  (in ${cwd})`));
  // npm is npm.cmd on Windows, which needs a shell to run
  const result = spawnSync(command, args, {
    cwd,
    stdio: "inherit",
    shell: IS_WINDOWS && command === "npm",
  });
  if (result.error) {
    console.error(colour.red(`✖ Could not run "${command}": ${result.error.message}`));
    process.exit(1);
  }
  if (result.status !== 0) {
    console.error(colour.red(`✖ ${label} failed (exit code ${result.status}).`));
    process.exit(result.status ?? 1);
  }
}

run("Backend dependencies", PYTHON, ["-m", "pip", "install", "-r", "backend/requirements.txt"], ROOT);
run("Frontend dependencies", "npm", ["install"], FRONTEND_DIR);

// Never overwrites an existing .env
let createdEnv = false;
if (!existsSync(ENV_FILE)) {
  copyFileSync(ENV_EXAMPLE_FILE, ENV_FILE);
  createdEnv = true;
}

console.log(colour.green("\n✔ Setup complete."));
if (createdEnv) {
  console.log(colour.yellow("  Created .env from .env.example — it only has placeholders."));
  console.log("  Next: open .env in the repo root and fill it in (DATABASE_URL and the Supabase values at least), then run: npm run dev");
} else {
  console.log("  .env already exists — left as it is. Compare it with .env.example if a setting is missing.");
  console.log("  Next: npm run dev");
}
console.log("  (start Ollama with `ollama serve` only when you need extraction)");
