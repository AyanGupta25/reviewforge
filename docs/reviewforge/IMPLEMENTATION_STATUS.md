# Implementation status

## Active product

ReviewForge is a Python terminal application for read-only committed-code reviews. It provides structured findings, evidence-location checks, bounded model requests, optional verification, and terminal/Markdown/JSON reports with explicit coverage.

Manual GitHub Actions workflows support engineering checks and PR reviews with downloadable report artifacts. The PR workflow uses read-only GitHub permissions and does not publish a website or post PR comments.

## Validation

After removal of the web-only code, the local terminal suite passed: **116 passed, 4 skipped** in 96.92 seconds. The demo dry-run and source distribution check also passed; no model request was made. The core previously passed a hosted Windows/Ubuntu build matrix. The prepared Gemini demo previously completed a real single-case review. A full live model-accuracy evaluation and a confirmed hosted live PR review remain separate validation tasks.

## Interview demonstration

Start with [START_HERE.md](../../START_HERE.md). Show the committed code change, run `cmd /c review-gemini`, and explain the generated finding, coverage, and usage. Use `cmd /c review-gemini --dry-run` to demonstrate planning without an API request.

The website and its publishing integration were removed from the active GitHub project at the user's request. A recoverable local copy is kept in ignored `.local-archive/web-interface-removed-20261211/`. No remote Git history was rewritten, and existing hosting resources are separate from the source cleanup.

See [architecture](ARCHITECTURE.md), [configuration](CONFIGURATION.md), [test cases](TEST_CASES.md), and [evaluation](EVALUATION.md).
