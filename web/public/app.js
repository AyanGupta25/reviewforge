import { restoreSession } from "/session.mjs";

const $ = (id) => document.getElementById(id);
let signedIn = false,
  runs = [],
  current = null,
  pending = null;
const node = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const badge = (value) =>
  node(
    "span",
    String(value).replaceAll("_", " "),
    "badge " +
      ([
        "complete",
        "success",
        "partial",
        "queued",
        "in_progress",
        "failed",
        "failure",
        "high",
        "critical",
        "medium",
        "low",
      ].includes(value)
        ? value
        : ""),
  );
function notice(text = "", error = false) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
  $("notice").className = "notice" + (error ? " error" : "");
}
async function api(op, body, query = "") {
  const response = await fetch("/api?op=" + op + query, {
    method: body === undefined ? "GET" : "POST",
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || "Request failed.");
    error.status = response.status;
    throw error;
  }
  return data;
}
function link(text, url) {
  const a = node("a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
function showLogin() {
  $("login-error").textContent = "";
  $("login-dialog").showModal();
}
async function session() {
  return restoreSession({
    readSession: () => api("session"),
    loadReviews: refresh,
    onAuthenticated(data) {
      signedIn = true;
      $("repo-hint").textContent = data.repository;
      $("pr-url").placeholder = `https://github.com/${data.repository}/pull/42`;
      $("auth-button").textContent = "Sign out";
      $("access-state").textContent = "Signed in";
    },
    onUnauthenticated(error) {
      signedIn = false;
      $("auth-button").textContent = "Sign in";
      $("access-state").textContent = "Preview mode";
      if (error.status !== 401) notice(error.message, true);
    },
    onError(error) {
      notice(error.message, true);
    },
  });
}
async function refresh() {
  if (!signedIn) {
    notice(
      "Sign in to see live reviews. The example report works without credentials.",
    );
    return;
  }
  const data = await api("runs");
  runs = data.runs;
  $("stat-total").textContent = runs.length;
  $("stat-complete").textContent = runs.filter(
    (r) => r.status === "completed",
  ).length;
  $("stat-active").textContent = runs.filter((r) =>
    ["queued", "in_progress", "waiting", "requested"].includes(r.status),
  ).length;
  $("runs").replaceChildren();
  $("empty-state").hidden = runs.length > 0;
  for (const run of runs) {
    const row = node("tr"),
      title = node("td");
    title.append(
      link((run.title || "Review workflow").replace(/\s*·.*$/, ""), run.url),
    );
    const state = node("td");
    state.append(
      badge(
        run.status === "completed" ? run.conclusion || "completed" : run.status,
      ),
    );
    const time = node("td", new Date(run.created_at).toLocaleString());
    const action = node("td"),
      button = node("button", "Open report", "subtle");
    button.onclick = () => openReport(run.id);
    action.append(button);
    row.append(title, state, time, action);
    $("runs").append(row);
  }
  if (pending) {
    const run = runs.find((r) => r.title?.includes(pending.request_id));
    $("pending").hidden = false;
    $("pending").textContent = run
      ? `PR #${pending.pr}: workflow ${run.status}${run.conclusion ? " (" + run.conclusion + ")" : ""}.`
      : `PR #${pending.pr}: dispatch accepted. Waiting for GitHub to allocate a runner…`;
    if (run?.status === "completed") {
      pending = null;
      localStorage.removeItem("rf_pending");
      await openReport(run.id);
    }
  }
}
async function openReport(id) {
  if (!signedIn) {
    showLogin();
    return;
  }
  try {
    const envelope = await api(
      "report",
      undefined,
      "&id=" + encodeURIComponent(id),
    );
    current = envelope;
    history.replaceState(null, "", "/report?id=" + encodeURIComponent(id));
    showReport();
    notice("");
  } catch (error) {
    notice(
      error.message === "Not found."
        ? "The report is not available yet. The workflow may still be running, or publication needs configuration. Check the workflow logs, then refresh."
        : error.message,
      true,
    );
  }
}
function showReport() {
  const report = current.report;
  $("report-section").hidden = false;
  $("report-label").textContent = current.demonstration
    ? "SYNTHETIC DEMO · NO API REQUEST"
    : "SAVED REVIEW REPORT";
  $("report-title").textContent = current.pr
    ? "Pull request #" + current.pr
    : "Missing-user guard review";
  $("report-banner").textContent =
    (current.demonstration
      ? "This example uses a fake-provider report to demonstrate the interface. It is not evidence of live model accuracy.\n"
      : "") +
    report.summary +
    "\n" +
    [...(report.errors || []), ...(report.warnings || [])].join("\n");
  $("report-summary").replaceChildren(
    badge(report.status),
    node("span", `${report.findings?.length || 0} findings`),
    node(
      "span",
      "Reviewed commit: " + (report.revisions?.head || "unknown").slice(0, 12),
    ),
  );
  $("finding-count").textContent = report.findings?.length || 0;
  $("severity").value = "all";
  drawFindings();
  $("coverage").replaceChildren();
  for (const file of report.coverage?.files || []) {
    const item = node("div", undefined, "coverage-item");
    item.append(
      node("strong", file.path),
      node("small", file.status + (file.reason ? ": " + file.reason : "")),
    );
    const done = file.segments.filter((s) => s.status === "reviewed").length;
    item.append(
      node("small", `${done}/${file.segments.length} segments reviewed`),
    );
    $("coverage").append(item);
  }
  $("run-details").replaceChildren();
  for (const [label, value] of [
    ["Model", report.usage?.model],
    ["Requests", report.usage?.attempts],
    [
      "Duration",
      report.usage?.duration_seconds == null
        ? undefined
        : report.usage.duration_seconds + " seconds",
    ],
    ["Head commit", report.revisions?.head],
    ["Merge base", report.revisions?.merge_base],
    ["Verification", report.verification?.enabled ? "Enabled" : "Disabled"],
  ]) {
    $("run-details").append(
      node("dt", label),
      node("dd", value ?? "Not available"),
    );
  }
  $("copy-link").disabled = Boolean(current.demonstration);
  $("report-section").scrollIntoView({ behavior: "auto", block: "start" });
}
function drawFindings() {
  $("findings").replaceChildren();
  const filter = $("severity").value;
  const findings = (current.report.findings || []).filter(
    (f) => filter === "all" || f.severity === filter,
  );
  if (!findings.length) {
    const empty = node("div", undefined, "panel empty-state");
    empty.append(
      node("h3", "No findings to display"),
      node(
        "p",
        filter === "all"
          ? "Check review coverage before interpreting an empty report. It does not certify correctness."
          : "No findings match this severity.",
      ),
    );
    $("findings").append(empty);
  }
  for (const f of findings) {
    const card = node("article", undefined, "panel finding");
    card.append(
      badge(f.severity),
      node("span", f.category, "category"),
      node("h3", f.title),
      node(
        "div",
        `${f.path}:${f.start_line}–${f.end_line} · ${f.side}`,
        "location",
      ),
      node("p", f.body),
    );
    for (const [title, text] of [
      ["Trigger", f.trigger],
      ["Impact", f.impact],
      ["Suggested correction", f.suggestion],
    ])
      card.append(node("h4", title), node("p", text));
    card.append(node("h4", "Evidence"));
    for (const evidence of f.evidence || [])
      card.append(
        node(
          "p",
          `${evidence.path}:${evidence.start_line}–${evidence.end_line} (${evidence.side})`,
        ),
      );
    $("findings").append(card);
  }
}
async function demo() {
  try {
    const report = await (await fetch("/demo.json")).json();
    current = { report, demonstration: true };
    history.replaceState(null, "", "/?demo=1");
    showReport();
  } catch {
    notice("Could not load the example report.", true);
  }
}
function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = node("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function markdownText(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replace(/[\\`*_{}\[\]()#+.!|]/g, "\\$&")
    .replace(/[\r\n]/g, " ");
}
function markdown(report) {
  const text = markdownText;
  return [
    "# ReviewForge",
    "",
    text(report.summary),
    "",
    ...(report.findings || []).flatMap((f) => [
      `## [${text(f.severity)}] ${text(f.title)}`,
      text(`${f.path}:${f.start_line}-${f.end_line} (${f.side})`),
      "",
      text(f.body),
      "",
      "Trigger: " + text(f.trigger),
      "Impact: " + text(f.impact),
      "Suggestion: " + text(f.suggestion),
      "",
    ]),
    "## Coverage",
    ...(report.coverage?.files || []).map((f) =>
      text(`${f.path}: ${f.status} ${f.reason || ""}`),
    ),
    "",
    ...(report.warnings || []).map(text),
    ...(report.errors || []).map(text),
    "",
    "Reviewed revisions: " + text(JSON.stringify(report.revisions)),
  ].join("\n");
}
$("review-form").onsubmit = async (event) => {
  event.preventDefault();
  if (!signedIn) {
    showLogin();
    return;
  }
  $("start-button").disabled = true;
  try {
    pending = await api("start", {
      url: $("pr-url").value.trim(),
      comment: $("post-comment").checked,
    });
    localStorage.setItem("rf_pending", JSON.stringify(pending));
    notice(pending.message);
    await refresh();
  } catch (error) {
    notice(error.message, true);
  } finally {
    $("start-button").disabled = false;
  }
};
$("login-form").onsubmit = async (event) => {
  event.preventDefault();
  try {
    await api("login", { password: $("password").value });
    notice("");
    const active = await session();
    if (!active)
      throw new Error(
        "Sign-in could not be saved. Allow cookies for this site and try again.",
      );
    $("password").value = "";
    $("login-dialog").close();
    const id = new URL(location.href).searchParams.get("id");
    if (id) await openReport(id);
  } catch (error) {
    $("login-error").textContent = error.message;
  }
};
$("cancel-login").onclick = () => $("login-dialog").close();
$("auth-button").onclick = async () => {
  if (!signedIn) {
    showLogin();
    return;
  }
  try {
    await api("logout", {});
    location.assign("/");
  } catch (error) {
    notice(error.message, true);
  }
};
for (const id of ["open-demo", "empty-demo", "nav-demo"]) $(id).onclick = demo;
$("nav-reviews").onclick = () => location.assign("/");
$("refresh").onclick = () =>
  refresh().catch((error) => notice(error.message, true));
$("severity").onchange = drawFindings;
$("copy-link").onclick = async () => {
  try {
    await navigator.clipboard.writeText(location.href);
    notice("Report link copied. Recipients must sign in to this workspace.");
  } catch {
    notice("Copy this page URL from the address bar.");
  }
};
$("download-json").onclick = () =>
  download(
    "reviewforge-report.json",
    JSON.stringify(current.report, null, 2),
    "application/json",
  );
$("download-md").onclick = () =>
  download("reviewforge-report.md", markdown(current.report), "text/markdown");
try {
  pending = JSON.parse(localStorage.getItem("rf_pending") || "null");
} catch {
  localStorage.removeItem("rf_pending");
}
await session();
const params = new URL(location.href).searchParams;
if (params.has("demo")) await demo();
else if (params.has("id")) {
  if (signedIn) await openReport(params.get("id"));
  else showLogin();
}
setInterval(() => {
  if (signedIn && !document.hidden)
    refresh().catch((error) => notice(error.message, true));
}, 15000);
