# Web interface implementation plan

## User flow

1. Open the Vercel dashboard and sign in with the team's access password.
2. Enter a PR URL belonging to the configured ReviewForge repository.
3. Choose whether to post a report-link comment, then start a review.
4. A Vercel Node function dispatches the trusted manual GitHub workflow.
5. GitHub Actions runs the existing Python reviewer and prints the report to its logs.
6. A separate publishing step stores the sanitized report in a dedicated **private** reports repository.
7. The dashboard polls workflow progress, displays the report, and offers JSON/Markdown downloads.
8. If requested, the workflow creates or updates a bot-owned PR comment with the authenticated report URL.

## Architecture

- `web/public`: responsive, accessible dashboard and report reader; no frontend secrets or third-party scripts.
- `web/api/index.mjs`: Vercel serverless API for session authentication, workflow dispatch/status, and authorized report retrieval.
- `web/lib`: shared server request handling and GitHub client; never served as static files.
- `web/dev.mjs`: local preview using the same API and static assets.
- `scripts/publish_web_report.py`: private report persistence and optional idempotent GitHub comment.
- GitHub Actions remains the long-running worker. Vercel requests do not run Python inference or depend on background work surviving a serverless invocation.

## Privacy and execution boundaries

- The site requires an HttpOnly signed session for live jobs, lists, and reports. A clearly marked synthetic demo is available without keys.
- Start-review requests require an exact same-origin request, configured repository, valid PR number, and configured secrets. Users cannot select arbitrary workflows, commands, provider models, or Git remotes.
- Report storage must be a separate private repository; authenticated frontend access does not make a public Git branch private.
- GitHub and model credentials remain in Vercel/GitHub secret stores. The model worker does not receive the publishing token.
- Render untrusted report strings as text, never HTML. Bind report IDs to workflow run IDs and retain reviewed commit references.
- Use one protected team workspace, not multi-tenant OAuth. Team password access grants visibility to all reports in this workspace; per-user repository ACLs are future work.

## Implementation order

1. Server authentication and GitHub API contracts with tests.
2. Report storage/comment publisher and workflow integration with mocked-network tests.
3. Dashboard: PR form, progress, history, finding filters, coverage, downloads, and demo mode.
4. Vercel configuration, local launch command, environment examples, and deployment instructions.
5. Full Python suite, Node tests, local HTTP/browser checks, and build/package checks.
6. Archive only unrelated or redundant local files. Preserve source, tests, useful docs, license/notices, and truthful history. No blanket revert or history rewrite.

## Acceptance

- Local interface starts with a single command and can display a synthetic report without credentials.
- Unauthorized reads, cross-origin mutations, malformed PR URLs, and private-storage misconfiguration are rejected.
- Dispatch and report retrieval work through mocked GitHub APIs; real hosted validation is recorded separately.
- Terminal logs, web view, downloads, and PR summary reuse the same review JSON; no additional model request for rendering.
- Empty, partial, failed, stale, and completed states are visibly distinct.
- Deployment prerequisites and remaining external setup are explicit; do not claim a public URL or successful live posting before verifying them.

## References consulted

- [Vercel Node functions](https://vercel.com/docs/functions/runtimes/node-js)
- [GitHub PR and issue comments](https://docs.github.com/en/rest/issues/comments)
- [GitHub repository contents](https://docs.github.com/en/rest/repos/contents)

The interface uses an original code-review dashboard layout rather than copying a third-party design file. Commit timestamps remain accurate; no activity is backdated to suggest a longer development history.

## Local validation record

- Python regression suite: **125 passed, 4 skipped** in 94.78 seconds.
- Node server tests: **12 passed** (authentication, CSRF/origin checks, dispatch, privacy, and error handling).
- Web asset validation, Python formatting/lint checks, and wheel build passed.
- Local HTTP checks: dashboard, JavaScript, stylesheet, and synthetic demo returned 200; unconfigured live API returned 503 without exposing secrets.
- Native Edge browser inspection: dashboard and demo report rendered; selecting Low severity showed the expected empty state for the High-only synthetic report.
- Public Vercel deployment, private storage setup, and actual GitHub PR comment remain external validation steps.
