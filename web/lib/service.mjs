import {
  createHmac,
  randomUUID,
  timingSafeEqual,
  createHash,
} from "node:crypto";

const workflow = "reviewforge.yml";
const number = /^[1-9][0-9]{0,19}$/;
const repository = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const hash = (value) => createHash("sha256").update(value).digest();
const equal = (a, b) => timingSafeEqual(hash(a), hash(b));
const json = (data, status = 200, headers = {}) =>
  new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      ...headers,
    },
  });

export function sessionToken(secret, expiry = Date.now() + 8 * 3600_000) {
  const value = String(expiry);
  return value + "." + createHmac("sha256", secret).update(value).digest("hex");
}

function authenticated(request, env) {
  const token =
    (request.headers.get("cookie") || "")
      .split(";")
      .map((s) => s.trim())
      .find((s) => s.startsWith("rf_session="))
      ?.slice(11) || "";
  const [expires] = token.split(".");
  return (
    /^\d{13}$/.test(expires) &&
    Number(expires) > Date.now() &&
    equal(token, sessionToken(env.REVIEWFORGE_SESSION_SECRET, Number(expires)))
  );
}

export async function handle(
  request,
  { env = process.env, fetcher = fetch } = {},
) {
  const url = new URL(request.url);
  const op = url.searchParams.get("op") || "session";
  const publicURL = env.REVIEWFORGE_PUBLIC_URL || "http://localhost:3000";
  let origin;
  try {
    origin = new URL(publicURL).origin;
  } catch {
    return json({ error: "Invalid server URL configuration." }, 503);
  }
  if (request.method !== "GET" && request.headers.get("origin") !== origin)
    return json({ error: "Request origin refused." }, 403);
  const setupIssues = [];
  for (const [name, minimum] of [
    ["REVIEWFORGE_WEB_PASSWORD", 24],
    ["REVIEWFORGE_SESSION_SECRET", 32],
  ]) {
    if (!env[name]) setupIssues.push(`${name} is missing`);
    else if (env[name].length < minimum)
      setupIssues.push(`${name} needs at least ${minimum} characters`);
  }
  if (setupIssues.length)
    return json(
      {
        error: `Vercel setup required: ${setupIssues.join("; ")}. Save these variables for Production and redeploy.`,
      },
      503,
    );
  const cookie = (value) =>
    `rf_session=${value}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${value ? 28800 : 0}${origin.startsWith("https:") ? "; Secure" : ""}`;
  try {
    if (op === "login" && request.method === "POST") {
      const raw = await request.text();
      if (raw.length > 2048) return json({ error: "Request too large." }, 413);
      const { password } = JSON.parse(raw);
      if (
        typeof password !== "string" ||
        !equal(password, env.REVIEWFORGE_WEB_PASSWORD)
      )
        return json({ error: "Incorrect workspace password." }, 401);
      return json({ ok: true }, 200, {
        "Set-Cookie": cookie(sessionToken(env.REVIEWFORGE_SESSION_SECRET)),
      });
    }
    if (!authenticated(request, env))
      return json({ error: "Sign in to your workspace." }, 401);
    if (op === "logout" && request.method === "POST")
      return json({ ok: true }, 200, { "Set-Cookie": cookie("") });
    if (op === "session" && request.method === "GET")
      return json({
        repository: env.REVIEWFORGE_REPOSITORY || "",
        publicURL: origin,
      });
    if (
      !repository.test(env.REVIEWFORGE_REPOSITORY || "") ||
      !env.REVIEWFORGE_GITHUB_TOKEN
    )
      return json(
        {
          error:
            "Configure REVIEWFORGE_GITHUB_TOKEN and REVIEWFORGE_REPOSITORY in Vercel Production, then redeploy.",
        },
        503,
      );

    async function github(path, options = {}) {
      const response = await fetcher("https://api.github.com" + path, {
        ...options,
        signal: AbortSignal.timeout(15_000),
        redirect: "error",
        headers: {
          Authorization: "Bearer " + env.REVIEWFORGE_GITHUB_TOKEN,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "Content-Type": "application/json",
          "User-Agent": "ReviewForge-Web",
        },
      });
      if (!response.ok) {
        const error = new Error(
          response.status === 404
            ? "Not found."
            : "GitHub request failed. Check server permissions and API limits.",
        );
        error.status = response.status === 404 ? 404 : 502;
        throw error;
      }
      return response.status === 204 ? null : response.json();
    }
    const root = "/repos/" + env.REVIEWFORGE_REPOSITORY;
    if (op === "start" && request.method === "POST") {
      const raw = await request.text();
      if (raw.length > 2048) return json({ error: "Request too large." }, 413);
      const input = JSON.parse(raw);
      const match =
        /^https:\/\/github\.com\/([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+)\/pull\/([1-9][0-9]{0,8})\/?$/.exec(
          input.url || "",
        );
      if (
        !match ||
        match[1].toLowerCase() !== env.REVIEWFORGE_REPOSITORY.toLowerCase() ||
        typeof input.comment !== "boolean"
      )
        return json(
          {
            error:
              "Enter a pull request URL from " +
              env.REVIEWFORGE_REPOSITORY +
              ".",
          },
          400,
        );
      // Refuse a bad PR before allocating a workflow run.
      await github(root + "/pulls/" + match[2]);
      const active = await github(
        root +
          `/actions/workflows/${workflow}/runs?status=in_progress&per_page=1`,
      );
      const queued = await github(
        root + `/actions/workflows/${workflow}/runs?status=queued&per_page=1`,
      );
      if (active.total_count || queued.total_count)
        return json(
          {
            error:
              "A review is already queued or running. Wait for it to finish.",
          },
          409,
        );
      const id = randomUUID();
      await github(root + `/actions/workflows/${workflow}/dispatches`, {
        method: "POST",
        body: JSON.stringify({
          ref: env.REVIEWFORGE_REF || "main",
          inputs: {
            pr_number: match[2],
            request_id: id,
            post_comment: input.comment,
          },
        }),
      });
      return json(
        {
          request_id: id,
          pr: Number(match[2]),
          message: "Review queued in GitHub Actions.",
        },
        202,
      );
    }
    if (op === "runs" && request.method === "GET") {
      const data = await github(
        root +
          `/actions/workflows/${workflow}/runs?event=workflow_dispatch&per_page=30`,
      );
      return json({
        runs: data.workflow_runs.map((run) => ({
          id: String(run.id),
          title: run.display_title,
          status: run.status,
          conclusion: run.conclusion,
          created_at: run.created_at,
          url: `https://github.com/${env.REVIEWFORGE_REPOSITORY}/actions/runs/${run.id}`,
        })),
      });
    }
    if (op === "report" && request.method === "GET") {
      const id = url.searchParams.get("id") || "";
      if (!number.test(id)) return json({ error: "Invalid report ID." }, 400);
      const storage = env.REVIEWFORGE_REPORTS_REPOSITORY || "";
      if (
        !repository.test(storage) ||
        storage.toLowerCase() === env.REVIEWFORGE_REPOSITORY.toLowerCase()
      )
        return json(
          { error: "Configure a separate private reports repository." },
          503,
        );
      const metadata = await github("/repos/" + storage);
      if (metadata.private !== true)
        return json({ error: "Report storage must be private." }, 503);
      const file = await github(
        `/repos/${storage}/contents/reports/${id}.json`,
      );
      if (file.encoding !== "base64" || file.size > 900_000)
        return json({ error: "Invalid stored report." }, 502);
      const envelope = JSON.parse(
        Buffer.from(file.content, "base64").toString("utf8"),
      );
      if (
        envelope.repository !== env.REVIEWFORGE_REPOSITORY ||
        String(envelope.id) !== id ||
        !envelope.report
      )
        return json(
          { error: "Report does not belong to this workspace." },
          502,
        );
      return json(envelope);
    }
    return json({ error: "Unknown operation or method." }, 404);
  } catch (error) {
    if (error instanceof SyntaxError)
      return json({ error: "Invalid request data." }, 400);
    return json(
      {
        error: error.status
          ? error.message
          : "Service unavailable. Check configuration or retry shortly.",
      },
      error.status || 503,
    );
  }
}
