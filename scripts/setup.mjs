// npm run setup — one-time install on a new machine:
//   <PYTHON> -m pip install -r backend/requirements.txt
//   npm install            (in frontend/)

import { spawnSync } from "node:child_process";
import { FRONTEND_DIR, IS_WINDOWS, ROOT, colour, loadDevEnv } from "./env.mjs";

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

console.log(colour.green("\n✔ Setup complete."));
console.log("  Next: create backend/.env (see backend/.env.example), then run: npm run dev  (start Ollama with `ollama serve` only when you need extraction)");
