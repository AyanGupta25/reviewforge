# Architecture and implementation decisions

ReviewForge's core engine depends on a small provider interface and its own CLI. The internal module path is `reviewforge`; the public distribution and command are `reviewforge`.

```text
CLI -> trusted Config -> GitSource -> context Plan -> engine -> validated report
                                        |             |
                                  bounded chunks  provider process
                                                      |
                                               LiteLLM completion
```

`GitSource` resolves revisions to commit IDs, requires one merge base, reads a NUL-delimited raw Git change manifest, and loads bounded blobs by object ID. It disables optional Git locks, external diff/text conversion, lazy object fetching, and fsmonitor. No checkout, target subprocess, hook, repository dependency installation, or arbitrary URL fetching occurs during local review.

`GitSource.hunks` requests Git-native Myers diffs for immutable blob pairs, with external diff/text conversion disabled and explicit context/alignment options. Absent sides use straightforward added/deleted line indices. `diff_parser` parses LF-delimited hunks with independent old/new coordinates, including Unicode separators inside source lines and final-newline markers. Filenames come exclusively from the NUL-delimited manifest. Any future inline publisher must still verify against the hosting service's actual diff before posting.

`context` creates line windows around edits, adds at most two bounded related committed blocks, and recursively splits oversized hunks. Even a single line that cannot fit gets a deferred segment. Every accepted finding is validated against the specific chunk that received it. Renames preserve different old/new paths. Deleted files use LEFT locations. Deleted directories, binaries, symlinks, and submodules have explicit handling.

`Budget` counts input estimates and provider attempts across retries and repairs. The engine does not claim a failed chunk was reviewed. Only transient provider failures retry; authentication/unsupported-provider errors stop further requests. Schema failures get one repair without echoing the raw previous output. Invalid locations are rejected and fail the affected segment. Low-confidence findings are suppressed. Findings are sorted, conservatively deduplicated, capped, then rendered.

The provider adapter calls LiteLLM directly, without importing the legacy interactive coder, model onboarding paths, or analytics. This keeps request and deadline accounting within a single bounded review pipeline.

Each real request runs in an isolated Python subprocess using `-I`, a trusted package root, and a trusted working directory. LiteLLM dotenv auto-loading, remote cost-map updates, telemetry, and internal retries are disabled. GitHub job tokens are removed from its environment. Parent-side timeout can terminate a hung provider process. The model has no tool definitions. Native JSON Schema is negotiated before dispatch, with JSON object/prompting fallback only when capabilities do not support it and mode permits it. Local schema/grounding validation remains mandatory. Contracts are exported by `reviewforge schema`; `--verify-findings` adds a bounded second opinion under the same request budget.

Provider interface reference: [LiteLLM completion parameters](https://docs.litellm.ai/docs/completion/input) and [retry behavior](https://docs.litellm.ai/docs/completion/reliable_completions). The installed pinned dependency's source is also inspected for import-time behavior. Do not assume a future LiteLLM upgrade preserves these settings without rechecking.

Native output capability detection follows [LiteLLM structured output documentation](https://docs.litellm.ai/docs/completion/json_mode). Both schema and JSON-object support have offline provider-contract checks.

Trusted configuration is optional user JSON or an explicit path. The repository supplies no trusted prompt, commands, or executable configuration. Recognizable secrets are filtered before dispatch and output. Diagnostics do not print raw provider/Git errors. Report writes are explicit and atomic; tracked target files, metadata directories, and symlink destinations are refused.

The manual CI helper installs only default-branch tool code, looks up a PR using the GitHub API, fetches exact objects into a separate empty data repository, verifies the PR head, and calls the same CLI. It renders Markdown and terminal logs from the same JSON report without duplicate model calls. A separate optional publishing step stores a sanitized report in a private repository and creates or updates a bot-owned PR comment with its authenticated web URL. No target code is checked out or executed.

The Vercel web workspace is a buildless frontend plus a small Node API. Signed HttpOnly sessions protect workflow dispatch, history, and private report reads. The API only dispatches the configured trusted workflow and repository. Long-running Python reviews stay in GitHub Actions. See [web setup](../../web/README.md) for credentials, storage privacy, deployment, and verification limits.

## Development validation

```text
python -m pytest -q
python -m flake8 reviewforge tests/review scripts/reviewforge_ci.py scripts/evaluate_review.py
python -m black --check --line-length 100 reviewforge tests/review scripts/reviewforge_ci.py scripts/evaluate_review.py
python -m isort --check-only --profile black reviewforge tests/review scripts/reviewforge_ci.py scripts/evaluate_review.py
python -m build --wheel --no-isolation
python -m scripts.check_reviewforge_package --python PATH_TO_INSTALLED_ENVIRONMENT_PYTHON
python -m scripts.evaluate_review --output PATH_TO_NEW_RESULTS_DIRECTORY
```

Use the repository's established tools for release checks. New tests run with no provider credentials. Platform-specific tests skip only where filename/symlink support is absent. The distribution has an explicit version and can be built without Git metadata. The public package, module, and console entry point are all `reviewforge`.
