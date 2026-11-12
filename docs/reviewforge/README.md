# ReviewForge

ReviewForge is a read-only review assistant for committed Git changes. It produces concrete findings with file/line evidence, coverage, and usage information. Its package and command are both named `reviewforge`.

The user's live Gemini demo completed successfully with one finding and no errors. This validates a single-case connection and review, not aggregate accuracy. The full labeled live evaluation and hosted GitHub workflow remain to be validated. See [live smoke evidence](LIVE_VALIDATION.md).

## Install

Use Python 3.11–3.14 and Git. From this source directory:

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\reviewforge --help
```

Linux/macOS:

```sh
python -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/reviewforge --help
```

The install uses the pinned runtime dependencies. The package version is `0.1.0`, and source snapshots can be built without Git metadata; review targets themselves must be Git repositories with full history.

For this implementation session, `.venv` contains the test/build tools and LiteLLM. Use `.venv\Scripts\python -m reviewforge` from the source directory if the console script has not yet been installed there.

## Plan a review without credentials

```powershell
.venv\Scripts\python -m reviewforge review --repo C:\path\to\repository --base main --head HEAD --dry-run --format json
```

This resolves base/head, computes the merge base, reads committed blobs, applies exclusions, and lists planned segments. It makes no model requests. Choose a real target repository: the source snapshot in which this was developed has no Git metadata. No Git history is created automatically.

## Run a review

Set the credential environment variable required by your provider and specify its LiteLLM model identifier. For example, after configuring `OPENAI_API_KEY` privately in your shell:

```text
reviewforge review --repo /path/to/repository --base main --head HEAD --model openai/YOUR_MODEL
reviewforge review --repo . --base main --model openai/YOUR_MODEL --format markdown --output ../review.md
reviewforge review --repo . --base main --model openai/YOUR_MODEL --format json --fail-on high
```

Use an available model identifier from your provider. There is no automatic paid-model default. LiteLLM also supports other providers through their own environment variables. Unknown credentials or unsupported models produce a failed report rather than a fake successful result.

`base` is the branch/revision against which the feature branch is proposed. The comparison is **merge-base(base, head) to head**. Staged, unstaged, and untracked content is ignored. Every report records all resolved commit IDs. The tool never checks out a branch, changes the index, applies fixes, or executes project tests.

## Read the result

- `complete`: all eligible planned segments were reviewed; inspect intentional exclusions separately.
- `partial`: some eligible content was deferred or failed. Findings from successful segments are retained.
- `failed`: operational/provider/validation failure prevented a successful review.
- `no_changes`: no changed paths; no model call.
- `dry_run`: a plan, with no claim that content has been reviewed.

An all-excluded change can be `complete` with a prominent “No source content was successfully reviewed” warning. An empty findings list is not evidence that code is correct or secure. Findings are suggestions for a human reviewer; confidence is an ordinal estimate.

Each accepted finding includes severity, category, title/body, an explicit trigger and impact, old/new line location, evidence references, a short suggestion, and an engine-generated ID. Candidates with fabricated locations are discarded and the affected segment fails. Low-confidence candidates are suppressed. IDs are stable for equivalent normalized findings, not arbitrary model paraphrases.

Terminal, Markdown, and JSON outputs carry the same findings and coverage. Logs go to stderr. Existing output files require `--overwrite`; tracked target files, Git metadata, and symlinks cannot be output destinations. JSON reports are schema-versioned at `1.1`. Export their machine-readable contract with `reviewforge schema --kind report`.

## Free-tier testing with Gemini

Create a key in an eligible free-tier project in [Google AI Studio](https://aistudio.google.com/apikey).
Run the first PowerShell line alone, paste the key at the hidden prompt, press
Enter, then run the second line:

```powershell
$geminiKey = Read-Host "Paste your Gemini API key" -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $geminiKey).Password
```

Run `cmd /c review-gemini` in the same terminal. This uses
`gemini/gemini-3.5-flash-lite` and `GEMINI_API_KEY`, with no provider fallback.
The report remains `.venv/first-live-review.md`. The command
`cmd /c review-gemini --dry-run` plans without credentials or provider requests.

Google currently lists free input/output for this model, subject to project
eligibility and quotas. Keep the project on the free tier for free-only tests;
the launcher cannot inspect its billing plan. Google lists free-tier content
as usable to improve its products, so start with the prepared non-private demo.
See [pricing](https://ai.google.dev/gemini-api/docs/pricing) and
[key setup](https://ai.google.dev/gemini-api/docs/api-key).

The installed adapter routes this model using JSON mode and local validation
when native-schema metadata is unavailable. No live Gemini request is claimed
as validated until a real key is used successfully.

## Free-tier testing with Groq

Use a Groq Free-plan account and create a key at https://console.groq.com/keys.
In PowerShell, run the first line alone, paste the key at the hidden prompt,
press Enter, then run the second line:

```powershell
$groqKey = Read-Host "Paste your Groq API key" -AsSecureString
$env:GROQ_API_KEY = [System.Net.NetworkCredential]::new("", $groqKey).Password
```

Run `cmd /c review-free` in the same terminal. The launcher selects
`groq/openai/gpt-oss-20b`, uses only `GROQ_API_KEY`, and never falls back to the
paid OpenAI endpoint. Its report is `.venv/first-live-review.md`. It can also
plan without any credential using `cmd /c review-free --dry-run`.

Stay on the provider's Free plan for free-tier use. The launcher does not verify
your account's billing tier or remove its quotas. Current model availability and
limits are listed in [Groq's documentation](https://console.groq.com/docs/rate-limits).
No new runtime dependency is needed. In manual CI, set `REVIEWFORGE_API_KEY_ENV`
to `GROQ_API_KEY`, the secret to your Groq key, and `REVIEWFORGE_MODEL` to the
same model identifier.

## Structured output and verification

By default, `--structured-output auto` negotiates native JSON Schema when the selected provider/model supports it, then JSON object mode, and otherwise uses JSON prompting. All modes still validate locations, evidence, and fields locally. `--structured-output required` refuses models whose native schema support cannot be established; `--structured-output off` explicitly selects portable JSON prompting. Capability errors never trigger an uncounted API retry.

Use `--verify-findings` for a second review of candidate reasoning against the same committed context. The verifier can keep or dismiss existing findings, and cannot introduce new ones. Its calls, schema repairs, and retries use the same token/request/deadline budgets. If required verification cannot finish, the segment is incomplete and its unverified candidates are withheld. It is an additional model opinion, not proof of correctness. Verification defaults to off and makes no extra calls when there are no candidates.

| Exit code | Meaning |
| --- | --- |
| 0 | Complete/no-change review without a threshold failure, or successful dry-run. |
| 1 | Complete review has a finding at or above `--fail-on`. |
| 2 | Bad configuration, operational failure, or failed review. |
| 3 | Partial review; takes precedence over findings. |
| 130 | Interrupted by the user. |

`--fail-on none` is the default. Other choices are `critical`, `high`, `medium`, `low`.

## Privacy and limits

Eligible code snippets are sent to the model provider you configure. Common sensitive paths are excluded, recognizable credentials are redacted, and provider errors are sanitized. Filtering is best-effort and cannot detect every secret. Check your organization's policy and your provider's retention settings before sending private source.

Repository comments and documents are untrusted data, even if they ask the reviewer to execute commands or change its instructions. The reviewer exposes no execution tools to the model. This does not guarantee that a model cannot be misled; validate its conclusions yourself.

The tool uses bounded line windows rather than whole-repository understanding. Direct local imports, conventional tests, and up to 20 sibling blobs / 16 KiB can provide related context. At most two small related blocks are attached to a chunk, and may be omitted to meet its budget. Cross-directory callers, dynamic imports, and distant contracts can be missed. The report does not claim project tests passed.

See [configuration](CONFIGURATION.md), [architecture](ARCHITECTURE.md), and [evaluation](EVALUATION.md).

## Manual GitHub Actions setup

Commit the trusted reviewer and `.github/workflows/reviewforge.yml` to your repository's default branch. Set repository variable `REVIEWFORGE_MODEL` to your LiteLLM model and secret `REVIEWFORGE_API_KEY` to its credential. Set `REVIEWFORGE_API_KEY_ENV` to `OPENAI_API_KEY` (default), `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, or `AZURE_API_KEY`. An existing `OPENAI_API_KEY` repository secret is accepted as a fallback. Run **ReviewForge manual PR review** from the default branch, entering a PR number in that same repository.

This workflow installs the trusted reviewer, fetches the PR's base/head into a separate data repository, verifies the exact head SHA, reviews without checking out PR files, and uploads JSON/Markdown reports with commit metadata. It posts no comments and grants no PR write permissions. Artifacts are retained for seven days; choose retention appropriate for private-code findings. A high-or-higher finding fails the final step, and partial/failed outcomes remain nonzero after artifact upload.

The workflow targets GitHub.com. Fork PRs require the base repository's `refs/pull/NUMBER/head` to be fetchable; changed/deleted/unavailable refs fail clearly. There is no fallback to a merge commit or a different SHA. API/network fetches have their own bounded timeouts and precede the review deadline. GitHub job tokens are removed from the model-worker environment.

The separate **ReviewForge build checks** manual workflow builds and checks the package on Ubuntu/Windows with Python 3.12/3.13. It needs no model credentials, checks only trusted default-branch code, and verifies wheel behavior outside the checkout.

Action revisions are pinned. Before updating them, verify the commit on the official action repository, review changes, and rerun workflow tests. Initial pins were checked against [checkout](https://github.com/actions/checkout/commit/11bd71901bbe5b1630ceea73d27597364c9af683), [setup-python](https://github.com/actions/setup-python/commit/a26af69be951a213d495a4c3e4e4022e16d87065), and [upload-artifact](https://github.com/actions/upload-artifact/commit/ea165f8d65b6e75b540449e92b4886f43607fa02).

## Troubleshooting

- **Git rev-parse failed:** pass a real Git repository and existing commits/branches. Source folders copied without `.git` are not review targets.
- **Git rejected repository ownership:** for a directory you intentionally trust, pass `--trust-repo` with the repository root. The exception applies to that directory and invocation only; no global Git configuration changes. The prepared demo launcher supplies this flag for its known demo folder.
- **Shallow history:** explicitly fetch full history yourself, then rerun. Local review never fetches automatically.
- **No merge base:** branches may be unrelated, or history may be incomplete.
- **No model configured:** use `--model` or a trusted user configuration; dry-run needs neither.
- **Missing LiteLLM:** install this project's dependencies in the Python environment running the CLI.
- **Provider error:** verify model identifier, credentials, provider permissions, and connectivity. Raw provider errors are intentionally not echoed because they may contain secrets.
- **Context/request/file limit:** inspect deferred coverage, increase the appropriate explicit limit, or review a smaller branch.
- **Only exclusions:** inspect paths/reasons and choose a suitable target; sensitive files are intentionally excluded.
- **Invalid model output:** try a model that follows JSON instructions or increase `--output-tokens` while reserving sufficient `--context-window` space.

License and retained attribution are documented in [LICENSE.txt](../../LICENSE.txt) and [third-party notices](../../UPSTREAM_NOTICES.md).
