# ReviewForge web workspace

The dashboard runs on Vercel. GitHub Actions runs the Python reviewer. Reports are stored in a separate private GitHub repository and retrieved only after workspace sign-in.

## Local preview

Install Node.js 24. No npm packages are required.

From the main project folder:

```powershell
cd web
npm.cmd run dev
```

Open <http://localhost:3000> and click **View example report**. This synthetic demo works without credentials and makes no model calls. Ctrl+C stops the server.

For live operation, copy `.env.example` to `.env.local` and fill it privately. The dev command loads it. Never paste secrets into source, a PR, a screenshot, or a chat. Changing the environment requires restarting the local server.

```powershell
npm.cmd test
npm.cmd run build
```

## Deploy on Vercel

1. Push the reviewed changes to GitHub.
2. In Vercel, choose **Add New Project**, import the ReviewForge repository, and set **Root Directory** to `web`.
3. Use **Other** as the framework. The included `vercel.json` defines the build command, public output directory, API function, security headers, and report-route rewrite. Use Node 24.
4. Deploy once to get the production URL. Configure the environment variables below for Production. Redeploy after changing them.
5. Use one stable production origin. Preview deployments are demo-only unless their environment has its own matching public URL and secrets.

### Vercel environment variables

| Name | Value |
| --- | --- |
| `REVIEWFORGE_REPOSITORY` | `AyanGupta25/reviewforge` |
| `REVIEWFORGE_REF` | `main` |
| `REVIEWFORGE_REPORTS_REPOSITORY` | Your separate private reports repository, e.g. `AyanGupta25/reviewforge-reports` |
| `REVIEWFORGE_GITHUB_TOKEN` | Fine-grained GitHub token, limited to the tool and reports repositories; Actions read/write and Pull requests read for tool dispatch/validation, Contents read for report retrieval |
| `REVIEWFORGE_WEB_PASSWORD` | Random team access password, at least 24 characters |
| `REVIEWFORGE_SESSION_SECRET` | Separate random signing secret, at least 32 characters |
| `REVIEWFORGE_PUBLIC_URL` | Exact production origin, e.g. `https://your-project.vercel.app` |

Vercel must not expose these as frontend variables. No `NEXT_PUBLIC_` or similar public prefix is used. Rotate the session secret to invalidate existing sessions. Sessions expire after eight hours. Configure a Vercel Firewall rate-limit rule for POST requests to `/api` before sharing a live deployment widely; the app does not claim distributed brute-force protection.

This is a shared team-password workspace, not individual GitHub OAuth. Everyone with the password can see all workspace reports and start reviews using configured resources. Share it only with intended team members. Per-user repository authorization is a future extension.

### Private reports repository

Create a **private** repository named `reviewforge-reports` and initialize it with a README so it has a default branch. Keep it private. Reports contain code-review content and must not be stored in a public branch. Both publisher and server refuse public storage.

Create a separate fine-grained publishing token scoped only to this private repository, with **Contents read/write**. Save it as `REVIEWFORGE_REPORTS_TOKEN` in the tool repository's GitHub Actions secrets. It is available only to the publishing step, after inference. No model request receives that token.

Report JSON files are stored as `reports/<GitHub-run-ID>.json`, up to 900 KB. The URL is `/report?id=<GitHub-run-ID>`. The ID is a reference, not an access credential: sign-in is always required. Define a retention policy appropriate to your team; records remain until an authorized administrator removes them from storage. Git history retains earlier versions, so never store raw secrets.

### Tool repository settings

Keep the existing provider configuration:

- Secret `REVIEWFORGE_API_KEY`: your model key.
- Variable `REVIEWFORGE_API_KEY_ENV`: e.g. `GEMINI_API_KEY`.
- Variable `REVIEWFORGE_MODEL`: a provider/model string supported by your account.

Add:

- Secret `REVIEWFORGE_REPORTS_TOKEN`: private report publishing token described above.
- Variable `REVIEWFORGE_REPORTS_REPOSITORY`: `owner/private-reports-repository`.
- Variable `REVIEWFORGE_WEB_URL`: the exact HTTPS Vercel production origin.

The manual workflow now requests Pull requests write permission for the optional link comment, while Contents remains read-only. Repository/organization policies must allow this. Commenting defaults to false when run directly from Actions; the dashboard's checkbox controls it for web submissions. Only an existing `github-actions[bot]` comment bearing the ReviewForge marker can be updated. Other comments are not modified.

## End-to-end verification

1. Run Node and Python tests locally. Start the UI and inspect the synthetic report.
2. Deploy, configure private storage and secrets, then sign in to the production site.
3. Enter an existing PR URL from the configured tool repository. Choose whether to post the comment.
4. Start the review. The UI shows queued/running/completed workflow states and links to exact workflow logs.
5. Confirm the logs show the review findings and the private publication step succeeds.
6. Open the report from the dashboard and verify the reviewed commit, status, coverage, and errors. Download JSON/Markdown.
7. If selected, verify the PR comment links to that same run's report. Open it in a signed-out browser: the report must require sign-in.
8. Test an unauthorized API request, unrelated repository URL, and invalid session. All must be refused.

Do not mark these hosted steps complete until they have actually run. A local demo has no GitHub token and cannot post comments, and a green engineering build does not measure model accuracy.

## Architecture and limits

- Buildless HTML/CSS/JavaScript, zero npm runtime dependencies; Node built-ins handle signing and HTTP.
- Vercel API validates a fixed repository and dispatches only the trusted manual review workflow. It never executes shell commands or handles a model key.
- GitHub job concurrency prevents overlapping execution for the same PR. The API also refuses dispatch while a run is queued/running; simultaneous submissions can still queue before GitHub reflects them.
- Private GitHub Contents storage avoids ephemeral serverless filesystems. It is suitable for a small team, subject to GitHub API/storage limits; a database and job queue are appropriate at larger scale.
- Dashboard polls 30 recent workflow runs every 15 seconds only while visible. An older direct report URL still works after sign-in. Missing reports explain publication/setup failures rather than showing a false clean review.
- Workflow failure can mean a high-severity finding tripped the policy gate, publication failed, or setup failed. Read the actual report and logs to distinguish them.
- No automatic target code execution, patch application, merges, or inline diff comments.

Implementation plan: [WEB_IMPLEMENTATION_PLAN.md](../docs/reviewforge/WEB_IMPLEMENTATION_PLAN.md).

Official references: [Vercel Node runtime](https://vercel.com/docs/functions/runtimes/node-js), [GitHub comments](https://docs.github.com/en/rest/issues/comments), [GitHub contents](https://docs.github.com/en/rest/repos/contents).
