import test from "node:test";
import assert from "node:assert/strict";
import { restoreSession } from "../public/session.mjs";
import { handle } from "../lib/service.mjs";

function callbacks(overrides = {}) {
  const state = { authenticated: false, errors: [] };
  return {
    state,
    options: {
      readSession: async () => ({ repository: "owner/repo" }),
      loadReviews: async () => {},
      onAuthenticated() {
        state.authenticated = true;
      },
      onUnauthenticated() {
        state.authenticated = false;
      },
      onError(error) {
        state.errors.push(error.message);
      },
      ...overrides,
    },
  };
}
for (const status of [undefined, 403, 500, 502, 503]) {
  test(`history failure (${status ?? "network"}) does not sign out a valid session`, async () => {
    const error = Object.assign(new Error("History unavailable"), { status });
    const { state, options } = callbacks({
      loadReviews: async () => {
        throw error;
      },
    });
    assert.equal(await restoreSession(options), true);
    assert.equal(state.authenticated, true);
    assert.deepEqual(state.errors, ["History unavailable"]);
  });
}
test("an expired history session signs out", async () => {
  const { state, options } = callbacks({
    loadReviews: async () => {
      throw Object.assign(new Error("expired"), { status: 401 });
    },
  });
  assert.equal(await restoreSession(options), false);
  assert.equal(state.authenticated, false);
});
test("invalid initial session never loads private history", async () => {
  let loaded = false;
  const { state, options } = callbacks({
    readSession: async () => {
      throw Object.assign(new Error("expired"), { status: 401 });
    },
    loadReviews: async () => {
      loaded = true;
    },
  });
  assert.equal(await restoreSession(options), false);
  assert.equal(state.authenticated, false);
  assert.equal(loaded, false);
});
test("login cookie survives missing GitHub configuration and preserves the setup error", async () => {
  const env = {
    REVIEWFORGE_PUBLIC_URL: "https://reviews.example.com",
    REVIEWFORGE_WEB_PASSWORD: "a-long-test-workspace-password",
    REVIEWFORGE_SESSION_SECRET: "a-session-secret-with-at-least-32-characters",
    REVIEWFORGE_REPOSITORY: "owner/repo",
  };
  const login = await handle(
    new Request(env.REVIEWFORGE_PUBLIC_URL + "/api?op=login", {
      method: "POST",
      headers: { Origin: env.REVIEWFORGE_PUBLIC_URL },
      body: JSON.stringify({ password: env.REVIEWFORGE_WEB_PASSWORD }),
    }),
    { env },
  );
  assert.equal(login.status, 200);
  const cookie = login.headers.get("set-cookie").split(";")[0];
  async function api(op) {
    const response = await handle(
      new Request(env.REVIEWFORGE_PUBLIC_URL + "/api?op=" + op, {
        headers: { Cookie: cookie },
      }),
      { env },
    );
    const data = await response.json();
    if (!response.ok)
      throw Object.assign(new Error(data.error), { status: response.status });
    return data;
  }
  const { state, options } = callbacks({
    readSession: () => api("session"),
    loadReviews: () => api("runs"),
  });
  assert.equal(await restoreSession(options), true);
  assert.equal(state.authenticated, true);
  assert.match(state.errors[0], /REVIEWFORGE_GITHUB_TOKEN/);
  assert.equal((await api("session")).repository, "owner/repo");
});
