# Acceptance and remaining checks

## Implemented behavior

- Standalone ReviewForge package, CLI, schema export, and explicit version.
- Immutable merge-base/head Git review, native hunks, and committed-only context.
- Explicit per-directory ownership trust, read-only target behavior, and safe
  outputs; no global Git changes or execution of reviewed source.
- Resource budgets, isolated provider calls, native structured output, schema
  repair, retries, optional verification, grounding, and deduplication.
- Provider-specific credentials and sanitized quota/rate/network/authentication
  diagnostics that remain visible when a request budget is exhausted.
- Terminal/Markdown/JSON reports with complete/partial/failed/no-change coverage.
- Twenty labeled evaluation cases and explicit human scoring/quality gates.
- Manual build matrix and exact-SHA PR review artifact workflows.
- Gemini, Groq, and OpenAI demo launchers; free-tier access remains subject to
  provider eligibility and quotas.

## Observed live result

The user's Gemini demo report records status complete, one finding, one reviewed
segment out of one, one provider attempt, and no errors. See LIVE_VALIDATION.md.
This does not establish aggregate precision, recall, or cross-project quality.

## Standalone engineering checks

```text
python -m pytest -q
python -m flake8 reviewforge scripts tests/review
python -m black --check --line-length 100 reviewforge scripts tests/review
python -m isort --check-only --profile black reviewforge scripts tests/review
python -m build --wheel --no-isolation
python -m scripts.check_reviewforge_package --python PATH_TO_INSTALLED_PYTHON
```

Latest standalone results:

- **116 passed, 4 platform-specific skips** with the default test command.
- Wheel built with only the `reviewforge` package; no excluded legacy modules.
- License/notices are present in the wheel.
- Installed-wheel checks pass outside the source tree.
- CLI schema export, Gemini dry-run, and isolated provider import/context guard pass.
- Formatting/lint checks and dependency consistency checks pass.
- The 20-case offline evaluation completed; fake responses establish no accuracy claim.

Historical pre-migration counts are not represented as results for this package.

## Remaining external validation

| Check | Status |
| --- | --- |
| Live precision >= 80%, recall >= 60%, false positives/clean case <= 0.25, valid accepted locations 100%, complete eligible coverage | Requires the full live evaluation and human judgments. |
| Main GitHub repository upload | Not performed; destination not supplied. |
| Hosted build matrix and real PR review workflow | Implemented, not yet executed against an account. |

No findings does not certify correctness/security. Filtering is best-effort and
the optional verifier is another model opinion. These limits remain applicable.
