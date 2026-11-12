# Evaluation

The suite in `tests/fixtures/review/cases.json` has 20 labeled before/after changes: 12 with introduced defects and 8 intentionally clean. It includes Python, JavaScript, TypeScript, removed guards, a removed commit, multi-file contracts, and misleading comments. Labels were authored independently of model output. The small suite is useful for iteration, not a representative benchmark of every project.

## Offline mechanics

```text
python -m scripts.evaluate_review --output evaluation-offline
```

The harness creates temporary Git repositories, commits fixture data without executing it, builds snapshot plans, uses explicit fake empty responses, and saves JSON/Markdown reports and settings. It refuses an existing result directory. Offline mode verifies pipeline mechanics only; it deliberately does not report fake precision/recall or claim that the model found the labeled bugs.

## Live review and human judgments

After configuring provider credentials, explicitly opt into requests:

```text
python -m scripts.evaluate_review --live --model openai/YOUR_MODEL --output evaluation-live
```

This makes billable/provider requests for all cases; per-review budgets apply to each case, not a single shared 20-case budget. Inspect `evaluation.json` for per-case coverage/status, token usage, timing, and settings. Reports contain prompt/tool/model versions. Model responses remain nondeterministic even with identical inputs.

Copy `judgments.template.json` to `judgments.json`. For every finding, replace `UNJUDGED` with the matching expected defect ID or JSON null for a false positive. A human must read the finding and decide whether it describes the labeled defect. The scorer additionally checks file, side, and line overlap, and permits each label to match at most one finding.

```text
python -m scripts.evaluate_review --score --output evaluation-live --judgments judgments.json
```

Scoring never calls a model and refuses offline-mechanics runs. It requires a decision for every finding, counts unmatched labels as missed defects, and reports precision, recall, false positives per clean case, valid-location rate, complete-case rate, segment coverage, latency, estimated tokens, and provider attempts. It persists `metrics.json` and updates the evaluation's quality flag. Exit code 0 requires every quality target and full eligible coverage; exit 1 means targets were missed. Null precision/location rate for zero findings means undefined, not perfect. The scorer's strict side/location matching can undercount a semantically correct deletion issue anchored to a nearby added line; amend acceptable labels deliberately rather than modifying judgments to inflate scores.

Initial development targets: precision >= 0.80, defect recall >= 0.60, false positives per clean case <= 0.25, and 100% valid accepted locations. These targets require a live run and human scoring. They have not been measured in this implementation session. Semantic correctness cannot be inferred from the deterministic validator or the fake provider.

The files under `examples/` include a synthetic, explicitly fake-provider report demonstrating the report shape. They are not evidence of a model's review quality.
