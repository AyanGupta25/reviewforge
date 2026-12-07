import { readFile } from "node:fs/promises";
// Buildless UI: validate required deployment assets and synthetic demo before deployment.
for (const file of [
  "index.html",
  "app.js",
  "session.mjs",
  "style.css",
  "demo.json",
]) {
  const text = await readFile(
    new URL("../public/" + file, import.meta.url),
    "utf8",
  );
  if (!text.trim()) throw new Error("Empty asset: " + file);
  if (file.endsWith(".json") && JSON.parse(text).demonstration !== true)
    throw new Error("Public demo must be explicitly synthetic.");
}
console.log("ReviewForge web assets validated. No runtime dependencies.");
