# ReviewForge

AI-assisted pull request reviews from your terminal. Review committed Git changes
without editing your code or executing your project.

For an interview or first demonstration, start with [START_HERE.md](START_HERE.md).

## Features

- Review merge-base-to-head snapshots with immutable commit references.
- Get concrete findings with severity, trigger, impact, and validated line evidence.
- Read terminal, Markdown, or JSON reports with explicit review coverage.
- Use provider-native structured output and optional finding verification.
- Control input sizes, request counts, retries, and deadlines.
- Run manual GitHub workflows for build checks and PR review artifacts.

## Install

Requires Python 3.11 or newer (below 3.15) and Git. From this source folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\reviewforge --help
```

## Review a branch

```text
reviewforge review --repo PATH_TO_REPOSITORY --base main --head HEAD --dry-run
reviewforge review --repo PATH_TO_REPOSITORY --base main --model openai/gpt-4.1-mini --format markdown
```

Configure provider credentials through environment variables. A live review sends
eligible code to the configured provider and uses its API credits. Staged,
unstaged, and untracked edits are outside committed review mode.

For an intentionally trusted repository with a different owner, specify
`--trust-repo` and pass its root as `--repo`. The exception is scoped to that
directory and invocation, and does not alter global Git settings.

## Prepared local demo

If the prepared demo exists in this checkout, use:

```text
cmd /c review-demo --dry-run
cmd /c review-demo
```

The first command needs no credentials. The second uses `OPENAI_API_KEY` from the
same terminal and creates `.venv/first-live-review.md`. The launcher trusts only
its known demo folder so repositories created by a different Windows account can
be inspected without disabling ownership checks for other repositories.

## Free-tier API testing

Gemini is supported: create a key in [Google AI Studio](https://aistudio.google.com/apikey),
set `GEMINI_API_KEY` in your terminal, and run `cmd /c review-gemini`. This selects
`gemini/gemini-3.5-flash-lite` without falling back to another provider. Use an
eligible free-tier project and check its quotas. Google lists free-tier content
as usable to improve its products; use the prepared non-private demo initially.
See [Google's pricing](https://ai.google.dev/gemini-api/docs/pricing).

For hosted testing without buying OpenAI credits, use a Groq Free-plan account.
Create a key in [Groq Console](https://console.groq.com/keys), set `GROQ_API_KEY`
in your terminal, then run:

```text
cmd /c review-free
```

This selects Groq's GPT-OSS 20B model and never falls back to OpenAI. Free-tier
access is subject to your account's model availability and request/token limits;
the application cannot change your provider account's billing plan. Confirm that
your account is on the Free plan. See [Groq limits](https://console.groq.com/docs/rate-limits).

## Documentation

- [Configuration and reports](docs/reviewforge/CONFIGURATION.md)
- [Architecture](docs/reviewforge/ARCHITECTURE.md)
- [Evaluation](docs/reviewforge/EVALUATION.md)
- [Interview guide](docs/reviewforge/INTERVIEW_GUIDE.md)
- [Test cases](docs/reviewforge/TEST_CASES.md)
- [Current implementation status](docs/reviewforge/IMPLEMENTATION_STATUS.md)

The terminal reviewer has passed automated tests and hosted build checks. The
prepared Gemini demo completed a real review. Full model accuracy evaluation
and a confirmed hosted live PR review remain separate validation tasks. An empty
findings list does not certify correctness or security.

## Author

Created and maintained by **Ayan Gupta** ([AyanGupta25/reviewforge](https://github.com/AyanGupta25/reviewforge)).

## License

Distributed under [Apache-2.0](LICENSE.txt). Required attribution for reused code
is retained in [third-party notices](UPSTREAM_NOTICES.md).
