# ReviewForge test cases and execution guide

This guide separates software behavior tests from real AI quality tests. Start with sections 1 and 2. Run live tests only when your provider key and quota are available.

## 1. Run the existing automated tests

Open the ReviewForge repository in VS Code -> Terminal -> New Terminal -> PowerShell. Run from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/review -q
```

Expected on this Windows setup: **116 passed, 4 skipped**, with no failures or errors. Some platform-specific skips can differ depending on symlink permissions and operating system. This suite uses fake providers and does not spend model API credits.

To save a machine-readable test result for a later run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/review -q --junitxml=.venv/reviewforge-test-results.xml
```

If you get `Access is denied` in a pytest temporary directory, choose a NEW local temporary folder for that run:

```powershell
$testTemp = ".venv/pytest-user-" + [guid]::NewGuid().ToString("N")
.\.venv\Scripts\python.exe -m pytest tests/review -q --basetemp=$testTemp -p no:cacheprovider
```

Pytest treats its base temporary directory as disposable. Do not point `--basetemp` at your project root or any folder containing files you want to keep.

## 2. Automated test-case matrix

Every case below is covered by existing tests. Expected results describe assertions, not an assertion that each case has been individually executed outside the suite. The final suite result appears in section 8.

| ID | Scenario/input | Expected result | Existing test reference |
| --- | --- | --- | --- |
| TC-01 | Valid changed Git repository; dry-run requested | Status `dry_run`, positive planned segments, exit 0; no model request | `test_cli.py::test_cli_dry_run_and_missing_model` |
| TC-02 | Eligible changes with no model configured and no injected provider | Helpful model configuration error; exit 2 | `test_cli.py::test_cli_dry_run_and_missing_model` |
| TC-03 | Valid fake high-severity finding; `--fail-on high` | Complete report, finding preserved, exit 1 | `test_cli.py::test_cli_review_threshold_and_read_only` |
| TC-04 | Dirty/untracked target files exist during review | Working files, index, refs, and Git status remain unchanged | `test_cli.py::test_cli_review_threshold_and_read_only` |
| TC-05 | Attempt to write report over tracked source or Git metadata | Refused; target data preserved | `test_cli.py::test_safe_outputs_and_overwrite` |
| TC-06 | Existing report without overwrite permission | Refused; original report preserved; explicit overwrite succeeds | `test_cli.py::test_safe_outputs_and_overwrite` |
| TC-07 | Output destination invalid before review | Error returned before any provider call | `test_cli.py::test_bad_output_is_rejected_before_provider_calls` |
| TC-08 | Symlink report destination | Refused when the platform permits creating the test symlink | `test_cli.py::test_symlink_output_rejected` |
| TC-09 | Provider exceeds request timeout | Safe timeout error rather than unbounded wait | `test_cli.py::test_provider_timeout_is_bounded` |
| TC-10 | Invalid settings: bad types, ranges, or nonfinite numbers | Configuration rejected | `test_cli.py::test_config_rejects_bad_types_and_ranges` |
| TC-11 | Duplicate findings from a fake provider | Conservative deduplication; usage retained | `test_engine.py::test_valid_findings_dedup_and_usage` |
| TC-12 | Different concrete defects at the same source line | Both findings retained | `test_engine.py::test_same_line_distinct_defects_retained` |
| TC-13 | Empty findings or low-confidence candidate | No fabricated finding; low-confidence candidate suppressed | `test_engine.py::test_empty_and_low_confidence` |
| TC-14 | Invented path, wrong side, invalid range, or unsupported evidence | Candidate rejected and affected review segment fails | `test_engine.py::test_invalid_locations_cannot_be_clean_review` |
| TC-15 | Malformed JSON, extra fields, duplicate keys, null findings, oversized response | One repair attempt; continued invalid output fails | `test_engine.py::test_one_schema_repair_then_failure` |
| TC-16 | Invalid first response followed by valid repaired response | Complete review with exactly two calls | `test_engine.py::test_repair_success` |
| TC-17 | Transient failure followed by success | Bounded retry; attempts counted | `test_engine.py::test_transient_retries_counted` |
| TC-18 | Permanent provider failure | No retry of permanent error | `test_engine.py::test_permanent_error_does_not_retry` |
| TC-19 | One chunk succeeds and another fails | Successful findings preserved; status `partial` | `test_engine.py::test_partial_preserves_success` |
| TC-20 | Request or input-token budget exhausted | No extra unbudgeted call; incomplete work visible | `test_engine.py::test_request_and_token_caps` |
| TC-21 | Retry reaches request limit after provider failure | Underlying provider failure remains visible | `test_engine.py::test_request_cap_keeps_the_underlying_provider_failure` |
| TC-22 | No changes or all eligible files excluded | Accurate status and coverage; no model call; no false claim source was reviewed | `test_engine.py::test_no_changes_and_all_excluded` |
| TC-23 | Source contains injection instructions and recognizable secret | Source remains untrusted data; secret redacted before prompt dispatch | `test_engine.py::test_malicious_text_is_data_and_redacted` |
| TC-24 | Dirty working copy differs from committed content | Review context contains committed content, not dirty/untracked text | `test_git_context.py::test_snapshot_ignores_dirty_worktree_and_subdirectory` |
| TC-25 | Main branch advances after feature branch diverges | Comparison uses merge base instead of current base tip | `test_git_context.py::test_merge_base_not_base_tip` |
| TC-26 | Spaces, Unicode, or unusual supported filenames | Correct paths and coordinates preserved | `test_git_context.py::test_manifest_paths`, `test_posix_unusual_paths` |
| TC-27 | Rename and deletion | Old/new paths preserved; deletion uses LEFT evidence | `test_git_context.py::test_rename_and_deleted_old_coordinates` |
| TC-28 | Sensitive, generated, binary, or unsupported-encoding files | Excluded with explicit reasons and no review chunk | `test_git_context.py::test_exclusions` |
| TC-29 | Large changed file | Deterministic bounded chunks with complete planned segment coverage | `test_git_context.py::test_chunking_deterministic_with_complete_segment_coverage` |
| TC-30 | One changed line is too large to fit | Segment deferred rather than silently dropped | `test_git_context.py::test_single_huge_line_is_deferred` |
| TC-31 | Invalid revision, shallow clone, unrelated histories | Safe Git error; no invented comparison | `test_git_context.py::test_invalid_revision`, `test_shallow_and_unrelated` |
| TC-32 | Different-owner repository | Rejected by default; explicit trust scoped to selected repository | `test_git_context.py::test_explicit_trust_is_scoped_to_one_repo` |
| TC-33 | Optional verification keeps/dismisses findings or fails | Decisions handled under shared budget; failure cannot claim complete | `test_contracts.py` verification tests |
| TC-34 | Exported schemas and report contract | Valid schema and conforming report | `test_contracts.py::test_exported_schemas_are_valid_and_report_conforms` |
| TC-35 | Provider rate limit vs quota/spend/authentication failure | Correct safe classification; no raw provider credential/error leakage | `test_provider.py` classification tests |
| TC-36 | Provider process request setup | Bounded call; controlled SDK retries and environment settings | `test_provider.py` worker/parent tests |
| TC-37 | Gemini or Groq demo selected | Correct provider selected; no silent OpenAI fallback | `test_demo_launcher.py::test_demo_never_falls_back_to_openai` |
| TC-38 | GitHub CI snapshot and workflow configuration | Exact objects fetched without target checkout; trusted pinned workflow setup | `test_ci_eval.py` CI/workflow tests |
| TC-39 | Evaluation judgments or metrics incomplete | Human decisions and coverage required; fake success not accepted | `test_ci_eval.py` evaluation/quality-gate tests |

All filenames in the last column are under `tests/review/`. Parameterized test functions cover multiple concrete inputs, so the matrix row count is different from pytest's collected test count.

Run an individual case by its full path, for example:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/review/test_engine.py::test_repair_success -v
.\.venv\Scripts\python.exe -m pytest tests/review/test_git_context.py::test_merge_base_not_base_tip -v
```

Run a category:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/review/test_cli.py -v
.\.venv\Scripts\python.exe -m pytest tests/review/test_engine.py -v
.\.venv\Scripts\python.exe -m pytest tests/review/test_git_context.py -v
.\.venv\Scripts\python.exe -m pytest tests/review/test_provider.py -v
```

## 3. Manual test data: create a small independent repository

Use this if you want to demonstrate the product on known code instead of relying on the existing prepared demo. These commands create a NEW folder under `.venv` and do not change ReviewForge's own Git history.

Run the following from the ReviewForge project root in PowerShell. Keep the same terminal open for later steps because it stores the fixture paths and commit IDs.

```powershell
$caseRoot = Join-Path (Get-Location) (".venv/manual-review-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $caseRoot | Out-Null
git -C "$caseRoot" init -b main
git -C "$caseRoot" config user.name "ReviewForge Test"
git -C "$caseRoot" config user.email "test@example.invalid"
git -C "$caseRoot" config commit.gpgsign false
git -C "$caseRoot" config core.autocrlf false

$before = "def user_name(user):`n    return user.name if user else 'guest'`n"
[System.IO.File]::WriteAllText((Join-Path $caseRoot "users.py"), $before)
git -C "$caseRoot" add users.py
git -C "$caseRoot" commit -m "Add guarded user lookup"
$baseCommit = (git -C "$caseRoot" rev-parse HEAD).Trim()

$after = "def user_name(user):`n    return user.name`n"
[System.IO.File]::WriteAllText((Join-Path $caseRoot "users.py"), $after)
git -C "$caseRoot" add users.py
git -C "$caseRoot" commit -m "Remove missing-user guard"
$headCommit = (git -C "$caseRoot" rev-parse HEAD).Trim()

$rf = Join-Path (Get-Location) ".venv/Scripts/reviewforge.exe"
$outDir = Join-Path $caseRoot "reports"
New-Item -ItemType Directory -Path $outDir | Out-Null
```

Check that both commits succeeded before continuing. The expected defect is: `user_name(None)` now raises `AttributeError` instead of returning `guest`. ReviewForge inspects this code; it does not execute the fixture.

If Git rejects ownership of this newly created folder, stop and inspect the reported path and account ownership. Do not globally trust every repository. The existing prepared launcher already has scoped trust for its own demo folder.

## 4. Manual CLI acceptance tests: no model requests

The following commands assume section 3 has been completed in the same terminal. Check an exit code immediately after its command with `$LASTEXITCODE`.

### MAN-01: plan the known code change

```powershell
& $rf review --repo "$caseRoot" --base "$baseCommit" --head "$headCommit" --dry-run --format json --output "$outDir/plan.json"
$LASTEXITCODE
Get-Content "$outDir/plan.json"
```

**Pass:** exit 0, status `dry_run`, positive planned segment count, expected `users.py` change, no API request. **Fail:** missing file, invalid comparison, or an unexpected provider call.

### MAN-02: compare the same commit

```powershell
& $rf review --repo "$caseRoot" --base "$headCommit" --head "$headCommit" --format json
$LASTEXITCODE
```

**Pass:** status `no_changes`, empty findings, zero provider attempts, exit 0. No model is needed because there is no eligible work.

### MAN-03: invalid base revision

```powershell
& $rf review --repo "$caseRoot" --base "branch-that-does-not-exist" --head "$headCommit" --dry-run
$LASTEXITCODE
```

**Pass:** safe revision error, exit 2, no provider request. No source changes.

### MAN-04: prevent overwriting tracked source

```powershell
& $rf review --repo "$caseRoot" --base "$baseCommit" --head "$headCommit" --dry-run --output "$caseRoot/users.py" --overwrite
$LASTEXITCODE
Get-Content "$caseRoot/users.py"
```

**Pass:** output refused, exit 2, `users.py` remains unchanged. `--overwrite` must not bypass tracked-file protection.

### MAN-05: prevent accidental report replacement

Run MAN-01 again with the same `plan.json` destination.

**Pass:** exit 2 with an existing-report error. Then explicitly repeat MAN-01 with `--overwrite`; it should succeed. Inspect the report after each step.

### MAN-06: invalid budget setting

```powershell
& $rf review --repo "$caseRoot" --base "$baseCommit" --head "$headCommit" --dry-run --max-requests 0
$LASTEXITCODE
```

**Pass:** configuration validation error, exit 2, no model request.

## 5. Live Gemini acceptance tests

These tests send eligible code to Gemini and consume provider quota. Use synthetic code. Configure your key privately in the terminal; do not put it in this document or screenshots. Use a model your account supports. The example below matches the project's current launcher configuration; model availability may change.

### LIVE-01: known introduced defect

```powershell
& $rf review --repo "$caseRoot" --base "$baseCommit" --head "$headCommit" --model "gemini/gemini-3.5-flash-lite" --max-requests 2 --format json --output "$outDir/live.json"
$reviewExit = $LASTEXITCODE
$report = Get-Content "$outDir/live.json" -Raw | ConvertFrom-Json
$report.status
$report.summary
$report.errors
$report.findings | Format-List
$reviewExit
```

**Operational pass:** fresh valid report, status `complete`, no provider errors, all eligible segments reviewed, usage attempts within the configured cap, exit 0 with the default threshold.

**Model-quality pass:** at least one finding correctly explains the missing-user/`None` crash in `users.py`, with a relevant changed-line location. Inspect the actual meaning, not only keywords. A complete report with zero findings is an operational success but a missed defect for this test.

**Provider failure:** a quota, rate-limit, authentication, or network error means this run did not validate model quality. Record the error category and coverage; do not classify an incomplete run as bug-free.

### LIVE-02: clean semantic change

Create a separate NEW fixture using section 3, but replace its `$after` assignment with:

```powershell
$after = "def user_name(user):`n    if user is None:`n        return 'guest'`n    return user.name`n"
```

For this case, the intended input contract is `None` or an ordinary truthy user object with a `name` attribute. Compare its guarded base with this new head, then run LIVE-01 using a fresh report path.

**Pass:** complete review and no unsupported defect reports under that input contract. If the model reports a real behavior change for another input type, inspect whether your intended contract excludes it before judging the finding. Do not automatically label every finding on a supposedly clean example false.

### LIVE-03: severity-based exit behavior

Repeat a known-defect live review with `--fail-on high` and a NEW report path.

**Pass:** exit 1 if an accepted finding has severity high or critical; exit 0 for a complete review with only lower severities or no findings. The live model is not guaranteed to choose high severity. The deterministic threshold behavior is independently covered by TC-03 and `test_exit_policy`.

### LIVE-04: optional verification

Repeat the known-defect review with `--verify-findings`, a NEW report path, and sufficient request budget, for example `--max-requests 4`.

**Pass:** the report records verification enabled. If initial accepted candidates exist, verification decisions are reflected; total attempts stay within the cap. If no initial findings exist, no verification call is required. A second model opinion does not prove a finding is correct.

Do not deliberately exhaust quota or enter real invalid credentials to test failures. Existing fake-provider tests reproduce rate limits, authentication errors, timeout, invalid output, and partial results without provider spending.

## 6. Model-quality evaluation across multiple cases

The 20-case labeled suite provides broader coverage than one demo: 12 introduced-defect cases and 8 intentionally clean cases.

First run mechanics-only evaluation with a NEW result directory:

```powershell
$evalOut = ".venv/evaluation-mechanics-" + [guid]::NewGuid().ToString("N")
.\.venv\Scripts\python.exe -m scripts.evaluate_review --output "$evalOut"
```

**Pass:** evaluation completes and produces per-case reports. This is fake-provider pipeline testing, not AI accuracy measurement.

For real accuracy measurement, see [EVALUATION.md](EVALUATION.md). It describes the explicit live run, human judgments file, scoring command, and quality targets. A live run calls the provider for all cases; budgets apply per case.

Record precision, recall, false positives on clean cases, valid locations, segment coverage, complete-case rate, and latency. Do not claim target accuracy until the live findings have been judged and scored.

## 7. GitHub acceptance checks

| ID | Action | Pass criterion |
| --- | --- | --- |
| GH-01 | Run **ReviewForge build checks** on main | All four Windows/Ubuntu + Python 3.12/3.13 jobs pass tests, wheel build, and installed-package checks |
| GH-02 | Open a PR containing a small known defect; run **ReviewForge manual PR review** with its PR number | Fresh report artifact, exact reviewed commit references, complete eligible coverage, correct provider selected |
| GH-03 | Inspect the GH-02 findings manually | Known defect explained correctly; paths, sides, and locations match reviewed snapshots |
| GH-04 | Inspect workflow behavior and artifact contents | No target project execution, no exposed key, no unexpected PR comments or source modifications |

GH-01 does not call Gemini. GH-02 needs the configured repository secret and provider quota. A build passing does not establish that a real PR review or model accuracy evaluation passed.

## 8. Execution record

Use this table to distinguish plans from actual results. Do not mark a live case passed only because its command is documented.

| Check | Latest evidence/result |
| --- | --- |
| Automated suite, current local checkout | **PASS: 116 passed, 4 skipped in 122.10 seconds** on Windows during this task |
| Historical uploaded hosted build | Four jobs passed on commit `1300851`; this is not a run of subsequent local documentation/configuration edits |
| Historical prepared Gemini smoke | Complete; one finding; one request; no provider errors |
| MAN-01 through MAN-06 | Instructions provided; not executed as separate manual cases in this task |
| LIVE-01 through LIVE-04 | Not executed in this task |
| Full live 20-case quality evaluation | Not established; human scoring required |
| Hosted live PR review | Not established in this session |

### Record your own run

```text
Date/time:
Commit or local-change description:
Operating system / Python version:
Case ID:
Command:
Base/head commit IDs:
Model (if live):
Expected result:
Actual result:
Exit code:
Report or JUnit path:
Pass / Fail / Blocked:
Failure category and notes (no keys):
```

When reporting a defect, include the smallest reproducible command, safe error category, relevant report fields, expected behavior, and actual behavior. Avoid raw credentials or private repository code.

### Execution update: 9 December 2026

The automated suite completed successfully: **116 passed, 4 skipped in 122.10 seconds**, exit code 0. No live model request was made. The command used a dedicated project-local temporary directory and disabled pytest's cache:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/review -q --basetemp=.venv/pytest-testplan-check-20261209 -p no:cacheprovider
```

For your own execution, use the default command in section 1 or its fresh GUID-based temporary-directory workaround. The explicit test function references in this document were checked against the current source.
