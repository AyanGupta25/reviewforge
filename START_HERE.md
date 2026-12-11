# ReviewForge: start here

ReviewForge reads committed Git changes, asks an existing AI model for potential defects, validates the response and evidence locations, and produces a report. It does not train a model, execute the target code, or automatically fix findings.

## What to open for an interview

1. [Interview guide](docs/reviewforge/INTERVIEW_GUIDE.md): basics, architecture, questions, and answers.
2. [Test cases](docs/reviewforge/TEST_CASES.md): reproducible inputs and expected results.
3. [Architecture](docs/reviewforge/ARCHITECTURE.md): the pipeline and implementation decisions.

Open `ReviewForge.code-workspace` in VS Code. Run commands below from the main project folder, `reviewforge`.

## Check the review plan without an API key

```powershell
cmd /c review-gemini --dry-run
```

This reads the prepared committed change and prints a review plan in the terminal. It makes no model request.

## Show the real prepared code change

The local prepared Git demo is in `.venv/local-review-demo`. It is not uploaded to GitHub.

```powershell
git -C .venv/local-review-demo diff "HEAD~1" HEAD
```

Explain that removing the guard makes `name(None)` raise `AttributeError` rather than return `guest`.

Run the real review in a terminal where `GEMINI_API_KEY` is configured privately:

```powershell
cmd /c review-gemini
```

Open `.venv/first-live-review.md` and use **Ctrl+Shift+V** for Markdown preview. Confirm its status, eligible coverage, findings, and errors. A previous saved report is useful as a clearly identified backup; do not present it as a fresh request.

## Run automated tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/review -q
```

These automated tests use controlled responses and do not consume model API credits. Passing them is different from measuring real model accuracy. Full labeled live evaluation and a confirmed hosted live PR review remain separate checks.

## Main project folders

| Folder/file | Why it is kept |
| --- | --- |
| `reviewforge/` | Python review engine and CLI |
| `scripts/` | Demo launcher, GitHub integration, evaluation, and packaging checks |
| `tests/` | Automated behavior tests and labeled evaluation fixtures |
| `docs/reviewforge/` | Interview guide, test cases, architecture, configuration, evaluation, and current status |
| `.github/workflows/` | Hosted build checks and manual PR review |
| `requirements*`, `pyproject.toml`, `pytest.ini`, lint settings | Installation, packaging, and reproducible development checks |
| `review-*.cmd` | Simple Windows launch commands |
| `LICENSE.txt`, `UPSTREAM_NOTICES.md` | Required license and attribution |

## Archived material

Historical plans, duplicate setup documentation, old release/contribution notes, legacy source/workflows, and generated build output are preserved under ignored `.local-archive/`. They are not needed for the demonstration and are not part of the active project. The virtual environment and local review reports are also untracked.

Keep the license and notices intact. Keep API keys out of Git and screenshots. The active product is the Python terminal reviewer and its manual GitHub Actions integration.
