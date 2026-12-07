import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { serveAPI } from "./lib/adapter.mjs";
const assets = {
  "/": "index.html",
  "/report": "index.html",
  "/index.html": "index.html",
  "/app.js": "app.js",
  "/session.mjs": "session.mjs",
  "/style.css": "style.css",
  "/demo.json": "demo.json",
};
const types = {
  html: "text/html",
  js: "text/javascript",
  mjs: "text/javascript",
  css: "text/css",
  json: "application/json",
};
createServer(async (req, res) => {
  try {
    const path = new URL(req.url, "http://localhost").pathname;
    if (path === "/api") return await serveAPI(req, res);
    const asset = assets[path];
    if (!asset) {
      res.writeHead(404);
      res.end("Not found");
      return;
    }
    const body = await readFile(new URL("public/" + asset, import.meta.url));
    res.writeHead(200, {
      "Content-Type": types[asset.split(".").pop()],
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy":
        "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'",
    });
    res.end(body);
  } catch {
    res.writeHead(500);
    res.end("Local server error");
  }
}).listen(3000, "127.0.0.1", () =>
  console.log("ReviewForge: http://localhost:3000 (Ctrl+C to stop)"),
);
