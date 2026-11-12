# ReviewForge implementation contract

## Product scope

Build and maintain a standalone Python CLI for read-only reviews of committed
Git changes. A review compares merge-base(base, head) to immutable head, proposes
concrete defects, validates their locations, and reports findings and coverage.
The package, import namespace, module command, and console command are ReviewForge.

## Repository layout

- `reviewforge/`: CLI, configuration, Git reads, diff parsing, context, budgets,
  provider isolation, prompts, contracts, validation, engine, and renderers.
- `scripts/`: demo launchers, installed-package check, evaluation, and manual CI.
- `tests/review/`: deterministic engineering tests; no paid requests by default.
- `tests/fixtures/review/`: independently labeled before/after evaluation cases.
- `docs/reviewforge/`: usage, configuration, architecture, evaluation, acceptance.
- `.github/workflows/`: trusted manual build and PR-review artifact workflows.

## Behavioral requirements

1. Require explicit base, default head to HEAD, resolve full commit IDs, and
   require one unambiguous merge base and complete history.
2. Read committed blobs, never dirty working-tree content. Preserve old/new
   coordinates, rename paths, and deletion evidence from Git-native hunks.
3. Handle unusual filenames through NUL-delimited manifests. Disable external
   diffs, text conversion, optional locks, fsmonitor, and lazy fetching.
4. Never check out, modify, stage, commit, import, or execute target code. No
   hooks, arbitrary URL retrieval, or target dependency installation.
5. Respect Git ownership checks by default. Explicit --trust-repo grants only
   command-scoped trust to the selected root. No global or wildcard trust.
6. Exclude credentials, generated/vendor data, binaries, unsupported encodings,
   symlinks, submodules, and oversized blobs with explicit coverage reasons.
   Redacted example environment templates are permitted by exact filename.
7. Supply bounded committed windows and related context. Split oversized hunks;
   disclose every deferred line segment rather than silently truncating it.
8. Enforce model context, input, output, request, file, timeout, and run limits.
   Retries, repairs, and optional verification consume the same budget.
9. Run real provider requests in a killable isolated process with no tools.
   Negotiate native JSON Schema, then JSON object/prompt mode when allowed.
   Local schema and evidence validation remains mandatory.
10. Require concrete trigger and impact for each finding. Validate relative
    paths, side, line ranges, changed-line overlap, and supplied evidence.
    Suppress low-confidence candidates, deduplicate, and sort deterministically.
11. Optional verification may keep/dismiss existing findings only. Incomplete
    verification withholds candidates and marks coverage incomplete.
12. Preserve sanitized underlying provider failure codes when retries exhaust
    the budget. Distinguish quota/spend/authentication/connection/rate errors.
13. Report complete, partial, failed, no_changes, and dry_run outcomes honestly.
    All-excluded results must prominently state that no content was reviewed.
14. Produce equivalent terminal, Markdown, and JSON reports; export versioned
    candidate/report/verifier contracts through `reviewforge schema`.
15. Write only explicit reports and tool-owned temporary data. Protect tracked
    files, Git metadata, symlinks, existing reports, stdout JSON, and credentials.

## CLI contract

```text
reviewforge review --repo PATH --base REV --head REV --dry-run
reviewforge review --repo PATH --base REV --model PROVIDER/MODEL --format markdown
reviewforge review --repo PATH --base REV --model PROVIDER/MODEL --verify-findings
reviewforge schema --kind report
```

Configuration precedence is CLI, explicitly chosen/user JSON, then defaults.
Never auto-load target-repository configuration. Credentials come from provider
environment variables. No paid model is selected silently.

Exit codes: 0 complete/no-change without selected threshold failure; 1 complete
with threshold findings; 2 operational/configuration failure; 3 partial; 130
interrupted. Partial and operational outcomes override severity thresholds.

## Validation gates

- Git fixtures cover divergent branches, missing history, ownership mismatch,
  worktrees, dirty files, additions/deletions/renames, and unusual paths.
- Fake-provider tests cover malformed JSON, fabricated locations, prompt
  injection, rate/quota failures, timeouts, retry budgets, and verification.
- Report and subprocess tests prove read-only behavior and safe output handling.
- Build and install the standalone wheel outside the checkout; verify the CLI,
  schema export, and offline engine without importing excluded legacy modules.
- Use at least 20 independently labeled changes for opt-in live evaluation.
  Human judgments are mandatory for semantic matching. Measure precision,
  recall, false positives, location validity, coverage, latency, and usage.
- Targets: precision >= 80%, recall >= 60%, false positives/clean case <= 0.25,
  accepted location validity 100%, and full eligible coverage. Fake results
  establish mechanics only and cannot validate model quality.

## Hosted integration

Manual workflows execute trusted default-branch tool code. Fetch PR objects into
a separate data repository, verify the exact head SHA, never execute PR files,
use minimal permissions, and upload JSON/Markdown artifacts even on failures.
Do not post comments, approve, merge, publish, deploy, or make paid requests
without authorization. Source and credentials must never enter logs or reports.

## Handoff

Keep the active tree focused on ReviewForge. Preserve applicable license and
third-party notices. Record tested behavior, limitations, exact commands, and
remaining external checks in the acceptance and implementation documents. No
placeholder functionality or claims that unreviewed code is safe.

Automatic fixes, inline comment publishing, dashboards, webhooks, other hosting
services, and deployment are optional future extensions, not required v1.
