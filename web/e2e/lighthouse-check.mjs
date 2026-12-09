/** Lighthouse budget check — every category must score ≥ 95. */
import { spawn } from "node:child_process";
import fs from "node:fs";

const URL = process.env.LIGHTHOUSE_URL || "http://localhost:5173/";
const MIN = Number(process.env.LIGHTHOUSE_MIN_SCORE || 95);

const child = spawn(
  "npx",
  ["lighthouse", URL, "--output=json", "--output-path=/tmp/lh-report.json", "--chrome-flags=--headless=new --no-sandbox", "--quiet"],
  { stdio: "inherit" },
);

child.on("exit", (code) => {
  if (code !== 0) {
    console.error("lighthouse run failed");
    process.exit(code ?? 1);
  }
  const report = JSON.parse(fs.readFileSync("/tmp/lh-report.json", "utf8"));
  const cats = ["performance", "accessibility", "best-practices", "seo"];
  let failed = false;
  for (const cat of cats) {
    const score = Math.round((report.categories[cat]?.score ?? 0) * 100);
    console.log(`${cat}: ${score}`);
    if (score < MIN) failed = true;
  }
  if (failed) {
    console.error(`lighthouse budget not met (min ${MIN})`);
    process.exit(1);
  }
  console.log("lighthouse budget met");
});
