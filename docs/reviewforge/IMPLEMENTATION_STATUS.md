# Implementation status

## Implemented

- Standalone Python CLI and read-only committed snapshot review engine.
- Structured findings, local evidence checks, bounded requests, optional verification, and coverage-aware JSON/Markdown/terminal reports.
- Evaluation fixtures and human-scoring harness.
- Manual GitHub build and PR-review workflows.
- Vercel-compatible dashboard and Node API: shared-workspace sessions, PR submission, progress/history, report filtering, and downloads.
- Private report publisher and optional bot-owned PR link-comment update, separate from inference credentials.
- Local launch using `cmd /c review-web`; explicitly synthetic demo works without credentials.

## Verified evidence

- The earlier uploaded core passed the four-job hosted Windows/Ubuntu build matrix on commit `1300851`.
- The prepared Gemini demo previously completed successfully. This is a single-case smoke check, not an accuracy benchmark.
- Current local Python suite: 125 passed, 4 skipped. Node API tests: 12 passed. Wheel build and web asset checks passed.
- Web API and publisher tests use mocked GitHub calls; they do not prove external deployment or actual comment publication.

## External setup and validation remaining

- Import `web` into Vercel and configure the production URL and server environment.
- Configure a separate private reports repository and narrowly scoped publishing/read credentials.
- Execute a real hosted web-dispatched PR review and confirm authenticated report viewing and the requested PR comment.
- Run and human-score the full live model evaluation suite.

No claim is made that a live website or new PR comment has already been published. Commit timestamps remain accurate. Required Apache license and attribution are retained. The superseded transformation plan and old status snapshot were preserved in ignored `.local-archive/historical-plans/`.

See [web setup](../../web/README.md), [architecture](ARCHITECTURE.md), and [evaluation](EVALUATION.md).

## Interview workspace cleanup (11 December 2026)

The local main folder is now named reviewforge. START_HERE.md links to the retained interview guide, test cases, architecture, and web setup. Superseded setup/results/planning documents, old contribution/release notes, legacy source/workflows, and generated build output are preserved in ignored .local-archive/interview-cleanup-20261211/. Required notices, working code, tests, and build configuration remain active.

After relocation: 125 Python tests passed, 4 skipped; all 12 Node API tests passed; demo dry-run and local web asset requests passed. The source distribution built and was checked to exclude archives, the virtual environment, and Git metadata. No model request was made for these checks.
