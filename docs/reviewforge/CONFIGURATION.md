# Configuration and report fields

`--trust-repo` is an explicit invocation-only option, not an automatically loaded
configuration setting. Use it only for a repository root you intentionally trust.
It passes that exact directory to Git's protected command-scoped `safe.directory`
setting, without changing global configuration or trusting other directories.

CLI values override a trusted JSON configuration file, which overrides built-in defaults. `--config PATH` selects an explicit file. Otherwise the optional user file is `$XDG_CONFIG_HOME/reviewforge/config.json` or `~/.config/reviewforge/config.json`. Target-repository configuration is never auto-loaded. Unknown keys, invalid types, nonfinite numbers, and nonpositive limits fail validation. Configuration files are data only and cannot define executable commands.

Example:

```json
{
  "model": "openai/YOUR_MODEL",
  "exclude": ["migrations/*", "generated/*"],
  "max_files": 25,
  "max_requests": 12,
  "fail_on": "high"
}
```

All settings below are also CLI options using hyphens instead of underscores. Repeated `--exclude` replaces the configured list; it adds to the mandatory built-in exclusions. The explicit file replaces user-file discovery. There is no repository-provided prompt or command configuration.

| Setting | Default | Meaning |
| --- | --- | --- |
| `model` | empty | Explicit LiteLLM model; required when a live request is needed. |
| `exclude` | empty list | Case-sensitive repository-relative globs, matched with `fnmatch`. |
| `max_files` | 50 | Maximum eligible changed files scheduled for review. |
| `max_blob_bytes` | 262144 | Maximum UTF-8 committed blob size. Larger files are excluded. |
| `max_input_tokens` | 60000 | Sum of conservative estimated inputs for all attempts. |
| `chunk_tokens` | 8000 | Input budget per request, including prompts; minimum 2048. |
| `output_tokens` | 2000 | Reserved model output limit; minimum 128. |
| `context_window` | 16384 | Conservative configured model context ceiling. Must cover chunk + output. |
| `max_requests` | 20 | All provider attempts, retries, and repairs combined. |
| `max_findings` | 20 | Maximum final findings displayed, after sorting/deduplication. |
| `timeout` | 60 | Seconds per provider process, including import/startup. |
| `deadline` | 600 | Seconds from snapshot planning through review completion, checked between bounded operations. |
| `fail_on` | `none` | CI threshold: none/critical/high/medium/low. |
| `structured_output` | `auto` | Native schema negotiation: auto/required/off. |
| `verify_findings` | false | Second bounded pass to keep/dismiss candidate findings. CLI uses `--verify-findings` or `--no-verify-findings`. |

Each provider process is killed at its timeout or remaining review deadline. Git reads separately have 30-second timeouts, so an individual Git read during planning may cross the deadline before its next check. This is a bounded timeout, not a hard real-time scheduler. Concurrency is one. Provider retries are limited to two for transient failures; invalid structured output gets one schema repair. All attempts consume the same run limits.

The tokenizer-free estimator uses UTF-8 bytes of escaped JSON plus 64 tokens. It deliberately overestimates many real inputs and never downloads tokenizer assets. The chunk setting caps message text; native schema overhead is additionally reserved against total input and the model context window, even when auto negotiation ultimately falls back. Actual usage is reported separately when available. Model context metadata from LiteLLM's bundled local map is checked when present; otherwise your configured ceiling is authoritative. Set it below the actual model limit when in doubt. Monetary cost is not calculated.

## Exclusions and coverage

Default exclusions cover `.env*`, common credentials/key filenames, `.aws`, `.ssh`, `.git`, private-key extensions, vendor/generated directories, lockfiles, source maps, and minified assets. Only the explicit template names `.env.example`, `.env.sample`, and `.env.template` are eligible, with redaction retained. There is no sensitive-file bypass switch. Exclusions also apply to related context. Binary files, invalid UTF-8, symlinks, submodules, and metadata-only changes receive explicit reasons.

Configured exclusions and unsupported file types are deliberate exclusions and do not alone make the review partial. File limits, request/input limits, unsplittable lines, deadlines, or failed eligible segments produce partial or failed outcomes. Files are not silently truncated. Related context may be omitted within its budget, so complete means eligible diff coverage, not whole-program knowledge.

## Severity rubric

| Severity | Criteria |
| --- | --- |
| critical | Credible widespread compromise, irreversible data loss, or total outage. |
| high | A common supported operation fails, or a concrete serious security flaw is introduced. |
| medium | A supported edge case causes incorrect behavior with meaningful impact. |
| low | A narrow concrete defect with limited impact, never a style preference. |

Categories are correctness, security, performance, compatibility, and data_integrity. Confidence is high/medium/low. Low-confidence candidates are suppressed by default; these model estimates are not calibrated probabilities.

## JSON report 1.1

Export JSON Schema with `reviewforge schema --kind report`. `candidate` and `verification` contracts are also available. Version 1.1 adds verification counts and the provider output modes used, while preserving the original report fields.

- `schema_version`, `tool_version`, `prompt_version`, `run_id`: provenance/version metadata.
- `status`, `summary`: engine-derived outcome and counts, never a model merge verdict.
- `revisions`: requested base/head, immutable resolved base/head, and merge_base.
- `findings`: accepted objects with ID, severity/category, title/body, trigger/impact, suggestion/confidence, path, side, start/end lines, and evidence references. LEFT refers to the merge-base snapshot and old filename; RIGHT to the head and new filename.
- `coverage.files`: changed paths, old paths, Git change status, outcome, reason, and every planned/deferred segment ID/outcome/reason. A file is reviewed only when all its segments are reviewed.
- `coverage.context_only_files`: additional committed files supplied as context; these are not claimed as reviewed changes.
- `usage`: model identifier, attempt count, conservative input estimate, actual input/output tokens when known, elapsed seconds, and output modes (`json_schema`, `json_object`, or `prompt_json`). Unknown actual counts, including failed provider attempts, are null.
- `verification`: whether enabled, the number of fully assessed candidates, and the number dismissed. Failed/incomplete verification does not produce accepted findings.
- `rejected_candidates`, `suppressed_candidates`, `omitted_findings`: validation, low-confidence, and final display-cap counts respectively.
- `warnings`, `errors`: sanitized diagnostics. Detailed coverage reasons remain available even when no raw provider error is exposed.

Primary locations must overlap a changed line and fit entirely inside a supplied block. Evidence references must also fit supplied committed context. Validation checks grounding and schema, not semantic correctness. JSON strings retain safe escaped paths; Markdown and terminal rendering additionally neutralize active formatting/control sequences. Secret redaction can alter displayed text and paths when they contain recognizable secret values.
