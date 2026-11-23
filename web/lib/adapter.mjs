import { handle } from "./service.mjs";

export async function serveAPI(req, res) {
  const chunks = [];
  let size = 0;
  if (req.body !== undefined) {
    const data =
      typeof req.body === "string" ? req.body : JSON.stringify(req.body);
    chunks.push(Buffer.from(data));
    size = Buffer.byteLength(data);
  } else {
    for await (const chunk of req) {
      size += chunk.length;
      if (size > 4096) break;
      chunks.push(chunk);
    }
  }
  if (size > 4096) {
    res.writeHead(413);
    res.end("Request too large");
    return;
  }
  const origin = process.env.REVIEWFORGE_PUBLIC_URL || "http://localhost:3000";
  const request = new Request(new URL(req.url, origin), {
    method: req.method,
    headers: req.headers,
    ...(["GET", "HEAD"].includes(req.method)
      ? {}
      : { body: Buffer.concat(chunks) }),
  });
  const response = await handle(request);
  res.writeHead(response.status, Object.fromEntries(response.headers));
  res.end(await response.text());
}
