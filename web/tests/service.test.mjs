import test from "node:test";
import assert from "node:assert/strict";
import { handle, sessionToken } from "../lib/service.mjs";

const env = {
  REVIEWFORGE_PUBLIC_URL: "https://reviews.example.com",
  REVIEWFORGE_WEB_PASSWORD: "a-long-test-workspace-password",
  REVIEWFORGE_SESSION_SECRET: "test-session-secret-that-is-long-enough",
  REVIEWFORGE_REPOSITORY: "owner/tool",
  REVIEWFORGE_REPORTS_REPOSITORY: "owner/private-reports",
  REVIEWFORGE_GITHUB_TOKEN: "never-expose-token",
};
function request(
  op,
  {
    body,
    cookie = sessionToken(env.REVIEWFORGE_SESSION_SECRET),
    origin = env.REVIEWFORGE_PUBLIC_URL,
    query = "",
  } = {},
) {
  return new Request(env.REVIEWFORGE_PUBLIC_URL + "/api?op=" + op + query, {
    method: body === undefined ? "GET" : "POST",
    headers: { Cookie: "rf_session=" + cookie, Origin: origin },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}
const run = (req, fetcher, config = env) =>
  handle(req, { env: config, fetcher });
const response = (data) => new Response(JSON.stringify(data));

test("anonymous users cannot list runs or read reports", async () => {
  for (const op of ["runs", "report"])
    assert.equal((await run(request(op, { cookie: "" }))).status, 401);
});
test("expired and tampered cookies are refused", async () => {
  for (const cookie of [
    sessionToken(env.REVIEWFORGE_SESSION_SECRET, Date.now() - 1000),
    "1234567890123.bad",
  ])
    assert.equal((await run(request("session", { cookie }))).status, 401);
});
test("login sets secure HttpOnly cookie; invalid password leaks nothing", async () => {
  const good = await run(
    request("login", {
      body: { password: env.REVIEWFORGE_WEB_PASSWORD },
      cookie: "",
    }),
  );
  assert.equal(good.status, 200);
  assert.match(
    good.headers.get("set-cookie"),
    /HttpOnly; SameSite=Strict;.*Secure/,
  );
  assert.equal(
    (await run(request("login", { body: { password: "bad" } }))).status,
    401,
  );
  assert.equal(
    (await good.text()).includes(env.REVIEWFORGE_WEB_PASSWORD),
    false,
  );
});
test("cross-origin login and review submission refused", async () => {
  for (const op of ["login", "start", "logout"])
    assert.equal(
      (await run(request(op, { body: {}, origin: "https://evil.example" })))
        .status,
      403,
    );
});
test("missing credentials fail closed while configuration stays private", async () => {
  const result = await run(request("session"), null, {});
  assert.equal(result.status, 503);
  const session = await (await run(request("session"))).json();
  assert.equal(session.repository, "owner/tool");
  assert.equal(
    JSON.stringify(session).includes(env.REVIEWFORGE_GITHUB_TOKEN),
    false,
  );
});
test("arbitrary hosts, repositories, and malformed PR numbers never reach GitHub", async () => {
  for (const url of [
    "https://evil.example/owner/tool/pull/1",
    "https://github.com/other/tool/pull/1",
    "https://github.com/owner/tool/pull/0",
    "https://github.com/owner/tool/pull/1?x=y",
  ]) {
    const result = await run(
      request("start", { body: { url, comment: false } }),
      () => {
        throw new Error("must not fetch");
      },
    );
    assert.equal(result.status, 400);
  }
});
test("submission dispatches trusted workflow with explicit comment choice and correlation ID", async () => {
  const calls = [];
  const result = await run(
    request("start", {
      body: { url: "https://github.com/owner/tool/pull/42", comment: true },
    }),
    async (url, options) => {
      calls.push([url, options]);
      if (url.endsWith("/dispatches"))
        return new Response(null, { status: 204 });
      return response(
        url.includes("/pulls/") ? { number: 42 } : { total_count: 0 },
      );
    },
  );
  assert.equal(result.status, 202);
  const data = await result.json();
  assert.match(data.request_id, /^[a-f0-9-]{36}$/);
  const payload = JSON.parse(calls.at(-1)[1].body);
  assert.equal(payload.ref, "main");
  assert.equal(payload.inputs.pr_number, "42");
  assert.equal(payload.inputs.post_comment, true);
  assert.equal(payload.inputs.request_id, data.request_id);
});
test("active review prevents another dispatch", async () => {
  let dispatched = false;
  const result = await run(
    request("start", {
      body: { url: "https://github.com/owner/tool/pull/1", comment: false },
    }),
    async (url) => {
      if (url.endsWith("/dispatches")) dispatched = true;
      return response(url.includes("/pulls/") ? {} : { total_count: 1 });
    },
  );
  assert.equal(result.status, 409);
  assert.equal(dispatched, false);
});
test("public report storage is refused before contents can be read", async () => {
  const paths = [];
  const result = await run(
    request("report", { query: "&id=123" }),
    async (url) => {
      paths.push(url);
      return response({ private: false });
    },
  );
  assert.equal(result.status, 503);
  assert.equal(paths.length, 1);
});
test("stored report must match workspace and run ID", async () => {
  for (const wrong of [false, true]) {
    const report = {
      id: "123",
      repository: wrong ? "other/repo" : "owner/tool",
      report: { status: "complete" },
    };
    const result = await run(
      request("report", { query: "&id=123" }),
      async (url) =>
        response(
          url.includes("/contents/")
            ? {
                encoding: "base64",
                size: 100,
                content: Buffer.from(JSON.stringify(report)).toString("base64"),
              }
            : { private: true },
        ),
    );
    assert.equal(result.status, wrong ? 502 : 200);
  }
});
test("report IDs reject traversal and nonnumeric values without network calls", async () => {
  assert.equal(
    (
      await run(request("report", { query: "&id=..%2Fsecret" }), () => {
        throw new Error("no network");
      })
    ).status,
    400,
  );
});
test("GitHub raw errors and credentials do not reach response", async () => {
  const result = await run(request("runs"), () => {
    throw new Error("Authorization: Bearer " + env.REVIEWFORGE_GITHUB_TOKEN);
  });
  assert.equal(result.status, 503);
  assert.equal(
    (await result.text()).includes(env.REVIEWFORGE_GITHUB_TOKEN),
    false,
  );
});

for (const [name, minimum] of [
  ["REVIEWFORGE_WEB_PASSWORD", 24],
  ["REVIEWFORGE_SESSION_SECRET", 32],
]) {
  test(`setup diagnostics identify ${name} without exposing secrets`, async () => {
    for (const value of ["", "x".repeat(minimum - 1)]) {
      const config = { ...env, [name]: value };
      const result = await run(request("session"), null, config);
      assert.equal(result.status, 503);
      const body = await result.text();
      assert.ok(body.includes(name));
      assert.ok(body.includes(value ? `at least ${minimum}` : "is missing"));
      for (const secret of [config.REVIEWFORGE_WEB_PASSWORD, config.REVIEWFORGE_SESSION_SECRET, config.REVIEWFORGE_GITHUB_TOKEN]) {
        if (secret) assert.equal(body.includes(secret), false);
      }
    }
    const config = { ...env, [name]: "x".repeat(minimum) };
    assert.equal((await run(request("session", { cookie: "" }), null, config)).status, 401);
  });
}
