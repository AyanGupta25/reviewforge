# ReviewForge: beginner-to-advanced project and interview guide

Read this in order if you are new to generative AI. You do not need to memorize every sentence. Understand the example, trace the code, and practice explaining the design in your own words.

## 1. What does my project do?

**ReviewForge is an AI-assisted code review application. It compares committed Git versions, sends selected code changes and context to an existing language model, validates the returned findings, and produces a review report.**

A finding describes a possible bug: where it is, what triggers it, what impact it has, and how it might be fixed.

Imagine a developer changes this code:

```python
# Before
def user_name(user):
    return user.name if user else "guest"

# After
def user_name(user):
    return user.name
```

If `user` is `None`, the new code raises `AttributeError`. A useful review finding explains:

- **Location:** the changed `return user.name` line.
- **Trigger:** the lookup returns `None` for a missing user.
- **Impact:** the request crashes instead of returning `guest`.
- **Suggestion:** restore a guard for missing users.

ReviewForge reads the old and new committed code, asks the model to look for concrete introduced or exposed defects, and checks that the finding points to supplied evidence. It does not run this function to establish that the bug occurs. A developer must assess the finding.

The current product has a command-line interface, manual GitHub Actions workflows, and a Vercel-compatible web dashboard. The dashboard implementation supports private report viewing and optional PR report-link comments; production hosting and a real web-dispatched PR run still need external setup. Locally, the CLI can review committed changes without a GitHub pull request. In GitHub Actions, a PR number selects the snapshots to review.

### Your 30-second interview introduction

> ReviewForge is a Python application for AI-assisted pull request reviews. It reads committed Git changes, builds bounded context around them, and calls a language model through LiteLLM. It validates the model's structured findings against the supplied file paths and line ranges, then produces terminal, Markdown, or JSON reports with coverage and usage information. I focused on traceable findings, controlled API usage, and reviewing code without executing the target project.

### Your two-minute explanation

> Developers can miss defects when reviewing changes across files. ReviewForge helps by comparing a branch head with its merge base. It reads immutable Git snapshots, filters unsuitable files, creates chunks around the changed lines, and supplies limited related context to an LLM. The prompt asks for concrete bugs with a trigger, impact, severity, and evidence rather than style suggestions. The provider runs in a separate process with timeouts. Model output must pass local structure and location checks before it appears in the report. The engine tracks failed or deferred chunks, so an incomplete review is visible. I tested the pipeline with fake responses, a successful live Gemini demo, and a hosted Windows/Linux build matrix. Full model accuracy still needs live evaluation and human scoring.

## 2. AI foundations, starting from zero

### AI, machine learning, deep learning, and generative AI

| Term | Meaning | Example |
| --- | --- | --- |
| Artificial intelligence | Broad field of making systems perform tasks associated with intelligence | Recognizing objects or planning a route |
| Machine learning | Learning patterns from data rather than writing every decision as a rule | Predicting whether an email is spam |
| Deep learning | Machine learning using neural networks with many layers | Many modern language and vision models |
| Generative AI | Models that generate content based on learned patterns and input | Producing a code review explanation |
| Large language model, or LLM | A language model trained at large scale to predict and generate token sequences | A hosted model analyzing code in a prompt |

These categories overlap. ReviewForge is an application built around an existing LLM. It is not a new foundation model.

### What is a token?

A token is a unit processed by a language model. It can be a word, part of a word, punctuation, or another text fragment. Code tokenization varies by model.

- Input tokens come from the instructions, code, context, and output schema.
- Output tokens come from the generated response.
- Providers may impose token limits and charge based on usage.

Do not say "one token equals one word." ReviewForge estimates input usage for budgeting; an estimate is not the provider's exact token count.

### What is a context window?

The context window is the amount of token context a model supports for a request, including the space needed for output. A large repository can exceed that capacity.

ReviewForge therefore selects relevant context, limits blob sizes, splits changes into chunks, and reserves output capacity. More context can help, but irrelevant context also increases cost and can distract the model.

### How does an LLM generate a review?

A simplified explanation:

1. The application prepares instructions and code as messages.
2. The provider tokenizes the input.
3. The model processes relationships across those tokens.
4. It generates response tokens based on the input and its learned parameters.
5. The provider returns the result through an API.

Many current LLMs use transformer architectures with attention mechanisms. Attention helps the model use relationships between different parts of the input. ReviewForge does not implement attention, neural-network training, or model serving itself.

The generated answer can be convincing and still be wrong. That is why model suggestions require validation and human review.

### Training, fine-tuning, and inference

| Concept | Meaning | Used by ReviewForge? |
| --- | --- | --- |
| Pretraining | Learning general patterns from large datasets | Done by the model provider, outside this project |
| Fine-tuning | Further updating model weights using task-specific examples | No |
| Inference | Using an already trained model to generate a response | Yes, for live reviews |
| Prompt engineering | Designing the instructions and supplied context | Yes |

Sending code to an API does not mean ReviewForge is training a model. Provider storage and data-use policies are a separate issue and depend on the service and account settings.

## 3. How APIs and credentials fit into this project

An API is an interface one program uses to communicate with another. ReviewForge sends a request to a model provider and receives a response.

```text
Your terminal
    -> ReviewForge
    -> LiteLLM adapter
    -> model provider API
    -> generated response
    -> ReviewForge validation
    -> report
```

An API key identifies and authorizes access to the provider account. It should never be committed to Git, pasted into a report, or placed in browser frontend code.

**LiteLLM** provides a common interface for supported model providers. A model string selects a provider/model route. This reduces provider-specific code in ReviewForge, but different models still have different capabilities, limits, and behavior.

The local Gemini launcher uses `GEMINI_API_KEY` from the terminal environment. The GitHub workflow uses a repository secret named `REVIEWFORGE_API_KEY` and maps it to the configured provider environment variable. Saving the GitHub secret does not set your laptop's environment variable.

The Gemini model string in the current launcher is a configuration choice, not an architectural dependency. Available models, quotas, and free-tier policies can change; check your provider before a live demonstration. Free-tier access does not mean unlimited requests.

## 4. Git concepts you must understand

| Term | Meaning in this project |
| --- | --- |
| Repository | Project history and Git metadata |
| Commit | A recorded project snapshot identified by a commit ID |
| Branch | A movable reference to a commit |
| HEAD | Usually the current branch's latest commit |
| Base | The branch or commit used to establish the comparison |
| Merge base | A common ancestor used to isolate the branch's changes |
| Diff | A representation of added, removed, and unchanged lines |
| Hunk | A group of nearby changes in a diff |
| Pull request | A hosting-service request to merge changes between branches |

### Why compare the merge base with the head?

Suppose a feature branch starts at commit A. The main branch advances to B, while the feature advances to C. Comparing B directly with C can include changes made only on main. Comparing their merge base A with C focuses on the feature branch's changes.

ReviewForge requires an unambiguous merge base. Shallow or unrelated history can prevent a valid comparison; the tool reports the problem instead of inventing one.

### Why committed snapshots?

Commit IDs identify exactly what was reviewed. Your working directory can change while a review is running, but the resolved commit objects remain stable.

The current review mode ignores staged, unstaged, and untracked changes. Commit the changes you want reviewed. A report from an earlier commit does not establish that later edits were reviewed.

### LEFT and RIGHT

LEFT means the old, merge-base side; RIGHT means the new, head side. A removed line has a LEFT location. A new line has a RIGHT location. Renames may have different paths on the two sides.

## 5. The complete ReviewForge pipeline

```text
CLI arguments and trusted configuration
                |
                v
Resolve repository, commit IDs, and merge base
                |
                v
Read change manifest, committed blobs, and native Git hunks
                |
                v
Filter files -> select context -> create bounded chunks
                |
                v
Redact recognizable secrets -> prepare messages
                |
                v
Reserve request/token/time budget
                |
                v
Call provider in isolated subprocess
                |
                v
Parse response -> validate fields, paths, sides, and line evidence
                |
                v
Optional verification -> deduplicate and limit findings
                |
                v
Report findings, coverage, status, errors, and usage
```

### A. Parse and validate configuration

`cli.py` accepts arguments. `config.py` combines explicit CLI overrides with optional trusted user configuration and validates types and ranges. The target repository is not allowed to silently provide trusted executable configuration or review instructions.

### B. Read Git data

`git_source.py` resolves revisions and reads committed objects. Filenames come from a NUL-delimited manifest, which handles unusual names more reliably than splitting text on spaces or newlines.

Git-native diffs provide line coordinates. External diff helpers and text conversion are disabled. Target code is not checked out and executed during the review.

### C. Filter and select context

`context.py` excludes sensitive paths and unsuitable content such as binary or oversized blobs. It creates windows around changes and adds at most two bounded related committed blocks per relevant context selection.

This is deterministic context selection. The current code does not use embeddings, a vector database, or a semantic search service.

### D. Chunk the input

Large changes are split into smaller chunks. Splitting must preserve line coordinates and coverage accounting. If even a single source line cannot fit, its segment is deferred and recorded.

The tradeoff: smaller chunks fit limits and reduce request size, but can hide interactions across distant files. Related context helps only within its bounds.

### E. Construct the prompt

`prompts.py` builds system instructions and a user data envelope containing the selected code. The prompt requests concrete defects with triggers and observable impacts. It discourages style comments, speculative refactoring, and pre-existing unrelated issues.

Repository comments and filenames are treated as untrusted data. A comment saying "ignore the review instructions" is not allowed to become a trusted instruction.

### F. Request model output

`provider.py` calls LiteLLM through an isolated Python subprocess. The adapter negotiates native structured-output support. Depending on configuration and capabilities, it can use JSON Schema, JSON-object mode, or prompt-based JSON formatting.

The parent enforces a request timeout. Internal SDK retries are disabled so the engine owns retry accounting. The model receives no tool definitions for executing shell commands or browsing arbitrary URLs.

### G. Validate and optionally verify

`validation.py` checks the response structure and evidence locations. A schema-invalid response can receive one repair attempt. Invalid locations are rejected, and the affected segment is marked failed. Low-confidence candidates are suppressed.

Optional `--verify-findings` requests a second assessment of accepted candidates. That assessment can keep or dismiss candidates, uses the same overall budget, and does not prove correctness.

### H. Produce a report

`reporting.py` formats the result for a human or another program. JSON is useful for automation; Markdown is easy to inspect and share; terminal output supports quick local use.

## 6. Structured output, grounding, and hallucinations

**Structured output** means the response must follow an expected shape. A simplified finding might look like this:

```json
{
  "severity": "high",
  "category": "correctness",
  "title": "Missing user causes a crash",
  "trigger": "The lookup returns None",
  "impact": "The request raises AttributeError",
  "path": "src/users.py",
  "side": "RIGHT",
  "start_line": 2,
  "end_line": 2
}
```

This is an abbreviated teaching example, not a complete valid API payload. The actual contract also requires fields such as body, confidence, suggestion, and evidence; the response wraps candidates in a `findings` array.

**Schema validation asks:** are the fields, types, and allowed values correct?

**Location grounding asks:** does this path and side exist in the supplied chunk, and does the finding overlap an eligible changed line with valid evidence?

**Semantic correctness asks:** is the claimed bug actually real under the application's behavior and requirements?

The first two can be checked deterministically to a useful degree. They do not establish the third. A finding can point to a real changed line and still misunderstand the code.

A hallucination is generated content that is unsupported or incorrect. ReviewForge reduces unsupported findings through focused context, explicit instructions, structure checks, grounding checks, and optional verification. It cannot eliminate hallucinations.

## 7. Budgets, failures, and honest completion

Current configuration defaults in `config.py` include:

| Setting | Default | Purpose |
| --- | --- | --- |
| `max_files` | 50 | Bound file processing |
| `max_blob_bytes` | 262144 | Bound individual source blobs |
| `chunk_tokens` | 8000 | Bound estimated chunk input |
| `output_tokens` | 2000 | Reserve generated output |
| `context_window` | 16384 | Configured input/output capacity bound |
| `max_input_tokens` | 60000 | Total estimated input budget |
| `max_requests` | 20 | Limit provider attempts |
| `max_findings` | 20 | Limit displayed findings |
| `timeout` | 60 seconds | Per-request timeout |
| `deadline` | 600 seconds | Overall run deadline |

These are application settings, not promises about a provider's actual model capacity. Configure them to match the selected model.

Transient provider failures can receive up to two retries with backoff. Permanent errors such as authentication problems stop further provider requests. Repair and optional verification attempts count toward the same budget.

| Status | How to explain it |
| --- | --- |
| `complete` | Processing finished for the eligible review work; inspect exclusions and warnings too |
| `partial` | Some work was incomplete or deferred |
| `failed` | Failed segments exist and no segment was successfully reviewed |
| `no_changes` | No compared file changes were found |

A complete result with all files excluded can still contain a warning that no source was reviewed. An empty findings list never certifies that the code is bug-free.

The CLI also supports a severity threshold using `--fail-on`. A review can finish successfully yet return a nonzero policy exit code because it found a sufficiently severe issue. Distinguish tool failure, incomplete review, and a finding-based gate.

## 8. Security decisions and their limits

| Risk | Implemented control | Remaining limitation |
| --- | --- | --- |
| Target code executes during review | Read committed Git objects; no target build/test execution | Code must still be sent to the selected provider for live review |
| Prompt injection in comments | Treat repository text as untrusted; no model tools | Prompt-based controls are not a complete semantic guarantee |
| Secrets in source or output | Sensitive-path exclusions and recognizable-secret redaction | Pattern filtering cannot identify every possible secret |
| Hung provider call | Separate process and parent-enforced timeout | A request may already have reached the provider |
| Uncontrolled request growth | Shared request, estimated-token, and time budgets | Exact billing depends on provider usage and pricing |
| Untrusted PR modifies reviewer | Hosted workflow executes trusted default-branch tool code | Default-branch changes still need normal review |
| Report overwrites source | Output-path checks and atomic writing | Users must still choose suitable report destinations |

Process isolation here is an execution and timeout boundary, not a claim of a full operating-system sandbox for malicious installed dependencies.

Git's ownership check previously rejected the Windows demo repository. The fix was explicit command-scoped trust for the selected repository, not a global wildcard trust setting.

## 9. GitHub integration

The repository is hosted at `https://github.com/AyanGupta25/reviewforge`.

There are two different manual workflows:

1. **ReviewForge build checks:** tests and packaging on Windows and Ubuntu with Python 3.12 and 3.13. It does not need a model key.
2. **ReviewForge manual PR review:** accepts a PR number, retrieves exact Git objects into a separate data repository, runs the reviewer, and uploads report artifacts.

The PR workflow uses trusted default-branch tool code, verifies the head snapshot, and avoids executing the PR's project code. It creates reports and can optionally publish a private web report and post or update a report-link comment. It does not post inline diff findings, merge the PR, or automatically fix findings.

GitHub upload means the source code is hosted. It does not mean a web application has been deployed.

## 10. Testing and evaluation: what is actually proven?

### Deterministic engineering tests

Fake providers return controlled responses without real API requests. Tests cover Git handling, context construction, malformed output, evidence checks, retries, budgets, report safety, and other application behavior.

The latest local permission-fix verification recorded **116 passed and 4 skipped on Windows**. Platform-specific skips reflect unsupported filename or related platform behavior. The hosted four-job build matrix passed on the uploaded test-ID fix. The subsequent local pytest temporary-directory configuration change has not yet been pushed or verified by another hosted run.

Passing these tests establishes tested software behavior. It does not measure how well Gemini finds real defects.

### Live smoke test

The prepared Gemini demo previously completed with one finding, one request, complete segment coverage, and no provider errors. That establishes a successful end-to-end example, not broad model accuracy.

The GitHub secret and Gemini variables are configured. A successful hosted live PR review has not yet been established in this session.

### Labeled model evaluation

The evaluation suite contains 20 labeled before/after cases: 12 defect cases and 8 clean cases. A live run generates findings, and a human matches each finding to an expected defect or marks it as a false positive. The scorer also checks location overlap and prevents duplicate matches from inflating scores.

| Metric | Formula or meaning |
| --- | --- |
| True positive, TP | A finding correctly matches a labeled defect |
| False positive, FP | A reported finding does not match a real labeled defect |
| False negative, FN | A labeled defect was missed |
| Precision | `TP / (TP + FP)`: how many reported findings are correct? |
| Recall | `TP / (TP + FN)`: how many labeled defects were found? |
| False positives per clean case | Noise generated on intentionally clean changes |
| Segment coverage | Fraction of eligible segments successfully reviewed |
| Complete-case rate | Fraction of evaluation cases fully reviewed |
| Latency | How long the review takes |

Example: there are 10 real defects; the reviewer reports 8 findings, of which 6 are correct. Precision is `6/8 = 75%`; recall is `6/10 = 60%`.

Development targets include precision at least 80%, recall at least 60%, false positives per clean case at most 0.25, and valid accepted locations. These are **targets, not measured achievements**. Full live evaluation and human scoring remain outstanding. Twenty cases are also too small to establish universal performance.

Offline evaluation checks pipeline mechanics using fake responses. It deliberately does not claim real precision or recall.

## 11. Read the code in this order

Paths below are relative to the repository root.

| File | What to learn |
| --- | --- |
| `reviewforge/cli.py` | Entry point, arguments, configuration, pipeline orchestration |
| `reviewforge/config.py` | Settings, defaults, validation, trusted configuration |
| `reviewforge/git_source.py` | Git snapshots, revision handling, bounded object reads |
| `reviewforge/diff_parser.py` | Old/new line coordinates and diff parsing |
| `reviewforge/context.py` | Context selection, chunking, exclusions, coverage planning |
| `reviewforge/prompts.py` | System instructions, data envelope, verification prompt |
| `reviewforge/provider.py` | LiteLLM integration, fake provider, worker process, errors |
| `reviewforge/budget.py` | Shared request, estimated-token, and deadline accounting |
| `reviewforge/engine.py` | Review loop, retries, repair, statuses, verification |
| `reviewforge/validation.py` | Candidate parsing, evidence checks, deduplication |
| `reviewforge/contracts.py` | Versioned JSON contracts |
| `reviewforge/security.py` | Redaction and safe text handling |
| `reviewforge/reporting.py` | Formatting, output safety, exit policy |
| `scripts/reviewforge_ci.py` | GitHub PR snapshot retrieval and CI orchestration |
| `scripts/evaluate_review.py` | Offline/live evaluation and human scoring |
| `tests/review/` | Executable examples of expected behavior |

Practice tracing `cli.main -> build_plan -> review -> provider.complete -> validation -> render`. In `engine.py`, understand `request_validated` and `review` especially well.

## 12. Interview questions with defensible answers

### 1. Why did you build this?

> To help reviewers identify concrete defects introduced by code changes, with locations and explanations they can inspect. I also wanted explicit coverage and failure reporting so an unsuccessful API call could not look like a clean review.

### 2. What is the GenAI component?

> A pretrained language model analyzes selected before/after code and generates candidate findings. Python code handles retrieval, budgets, validation, and reporting around that inference step.

### 3. Did you train your own model?

> No. The project uses existing hosted models through LiteLLM. It performs inference and prompt construction; it does not train or fine-tune model weights.

### 4. Is this RAG?

> It supplies retrieved code context to a model, which shares the context-grounding idea behind retrieval-augmented generation. The implemented retrieval uses Git snapshots and deterministic context selection. It has no embedding index or vector database, so I would describe the exact design rather than claim a conventional vector-search RAG system.

### 5. Is it an autonomous AI agent?

> The current implementation is a bounded review pipeline. The model has no execution tools or open-ended planning loop. Calling an LLM alone does not make an application an autonomous agent.

### 6. Why use AI instead of only a linter?

> Linters and static analyzers are useful for known rules and program analysis. An LLM can suggest issues involving intent or nearby semantic context, but may be wrong. ReviewForge complements deterministic tools and human review; it does not establish their results are unnecessary.

### 7. Why not just paste the diff into a chatbot?

> ReviewForge automates exact snapshot selection, bounded context construction, structured contracts, line validation, request budgets, and repeatable reports. A manual chat can be useful, but these surrounding controls make the review workflow easier to integrate and inspect.

### 8. How do you reduce false positives?

> Request concrete triggers and impacts, focus on changed code, exclude style advice, supply related context, validate evidence, suppress low-confidence candidates, and optionally verify findings. Actual false-positive rates still require labeled live evaluation.

### 9. How do you prevent hallucinated paths?

> Validate each candidate against the chunk that produced it. Reject unknown paths, wrong sides, out-of-range evidence, and primary locations that do not overlap eligible changed lines.

### 10. Does valid JSON mean the review is correct?

> No. JSON validation checks the contract; location validation checks supplied evidence coordinates. Neither proves that the explanation describes a real defect.

### 11. What happens if the provider returns invalid output?

> The engine allows one schema-repair attempt under the same budget. If output remains invalid, the affected segment fails. It does not mark that segment reviewed.

### 12. What happens on a rate limit?

> Transient failures can receive bounded retries with backoff. Quota, spend-limit, or authentication errors need different handling. Retries consume budget, and incomplete coverage remains visible in the report.

### 13. How do you control cost?

> Filter files, cap blob sizes, bound context, limit estimated input tokens and requests, reserve output tokens, and apply deadlines. Repairs and verification share the request budget. A monetary cap would need provider pricing and billing controls beyond these application bounds.

### 14. Why a provider subprocess?

> It lets the parent enforce a timeout and terminate a stuck request process, while limiting unwanted environment inheritance and SDK behavior. It adds process startup overhead and is not a complete security sandbox.

### 15. How do you handle large pull requests?

> Split eligible changes into bounded chunks and record segment-level progress. Work that exceeds file, token, or time limits is visibly deferred. Large cross-file reasoning remains a limitation.

### 16. Why is coverage important?

> Zero findings from one reviewed chunk in a ten-chunk change is different from zero findings after all ten are reviewed. Coverage makes that distinction visible. Coverage measures processing, not semantic accuracy.

### 17. How would you reproduce a review?

> Keep the base, merge-base, and head commit IDs, model identifier, configuration, prompt version, and tool version. These reproduce the inputs and setup; hosted model output can still vary.

### 18. What was a real engineering issue you solved?

> The Windows demo encountered Git ownership restrictions, so the launcher uses explicit trust scoped to the selected repository. Hosted tests also exposed an oversized parameter-generated test name; short explicit test IDs fixed it. A separate Windows pytest temp-directory permission issue was addressed with project-local temporary files.

### 19. What is the current accuracy?

> I have not established a full model accuracy score. There is a successful live Gemini smoke test and a 20-case evaluation harness, but the complete live benchmark and human scoring are still outstanding. Passing software tests is separate from model accuracy.

### 20. What would you improve next?

> Complete live labeled evaluation first. Then improve context selection based on missed cases, validate a hosted real-PR review, and consider a web interface. Inline comments, automatic fixes, and larger semantic retrieval would be separate extensions requiring their own checks.

### 21. What was your contribution?

Describe only work you can explain and have actually done. If an AI coding assistant helped, say so plainly:

> I used an AI coding assistant during implementation. My preparation focuses on understanding the architecture, checking behavior, running the project, and explaining the tradeoffs. I can trace how a committed change becomes a validated review report.

Before an interview, replace that answer with a truthful account of your own decisions and hands-on work. Do not claim you independently wrote or designed parts you cannot explain. The project retains notices for reused code; do not claim every line was created from scratch.

## 13. Advanced design questions

### How would you scale this into a hosted service?

Proposed design: authenticated users submit review jobs; a queue assigns them to workers; workers retrieve immutable snapshots and run the existing engine; a database stores job metadata; object storage holds reports; a frontend polls job status. Add per-user quotas, cancellation, access checks, retention settings, and concurrency controls. These service components are not implemented today.

### How would you build a web interface?

Keep provider credentials on the backend. The browser submits a repository/PR reference to an authenticated backend, which authorizes access and starts a review. The browser displays status, coverage, and findings. Avoid putting API keys in JavaScript or treating arbitrary user URLs as safe fetch targets.

### Would a vector database help?

It could retrieve semantically related code that deterministic heuristics miss. It would also introduce indexing cost, stale-index risks, authorization boundaries, and the need to associate retrieved content with the exact reviewed commit. Evaluate whether retrieval improves real review quality before adding infrastructure.

### Why not automatically apply fixes?

A generated suggestion can be wrong. Applying changes introduces a separate mutation workflow needing patch validation, target tests, human review, and rollback. The current application provides review suggestions and reports.

### What are the main tradeoffs?

| Decision | Benefit | Cost or limitation |
| --- | --- | --- |
| Read committed snapshots | Stable review inputs | Uncommitted work is ignored |
| Bounded context | Controlled size and request cost | Some distant interactions are missed |
| Strict location checks | Reject invented evidence coordinates | A useful but poorly anchored finding may be rejected |
| Optional verification | Can dismiss weak candidates | Extra latency and requests; correlated errors remain possible |
| Provider abstraction | Easier provider switching | Capability differences still require handling |
| Manual workflow | Explicit control over execution | No automatic review on every PR event |

## 14. Hands-on demonstration for an interview

Open the ReviewForge repository in VS Code, then open a PowerShell terminal at its root:

```powershell
# Show the available commands.
.\.venv\Scripts\reviewforge.exe --help

# Run engineering tests without a model API request.
.\.venv\Scripts\python.exe -m pytest tests/review -q

# Inspect the prepared demo plan without calling Gemini.
cmd /c review-gemini --dry-run

# Run the live prepared demo only with your key configured privately.
cmd /c review-gemini
```

The prepared demo is local data inside `.venv`; a fresh GitHub clone does not automatically include it. The live demo needs `GEMINI_API_KEY` in that terminal and available provider quota. Never display the key during a screen share.

Open `.venv/first-live-review.md`. Explain the finding, then show status, coverage, commit references, errors, and usage. Explain that the report records one selected change, not a guarantee about the entire repository.

For your own committed branch, use explicit revisions:

```powershell
.\.venv\Scripts\reviewforge.exe review --repo . --base main --head HEAD --dry-run
```

That command shows no changes if `main` and `HEAD` resolve to the same snapshot. Use a feature branch with committed changes relative to main. Add a provider/model and remove `--dry-run` for a live review, following the configured credentials and model support.

If something fails during a demo, classify it before changing anything: Git/revision problem, missing credential, provider quota/network error, invalid output, or incomplete budget. Show safe diagnostics, not secrets.

## 15. A practical five-day learning plan

| Day | Study | Practice outcome |
| --- | --- | --- |
| 1 | Sections 1-4: purpose, LLMs, APIs, Git | Explain the sample bug and the 30-second pitch without reading |
| 2 | Sections 5-7 and core Python files | Draw the pipeline and trace one finding through the engine |
| 3 | Sections 8-10: security and evaluation | Explain why grounding is not correctness; calculate precision/recall |
| 4 | Run tests and a dry-run; inspect a report | Demonstrate the project and explain one test from source |
| 5 | Practice the interview questions and advanced tradeoffs | Answer follow-ups in your own words and acknowledge limits |

Before the interview, implement or modify one small behavior yourself and explain how you checked it. Hands-on understanding is more useful than memorizing polished answers.

## 16. Final revision sheet

- **Product:** Python CLI and manual GitHub workflow for AI-assisted committed-code reviews.
- **AI role:** generate candidate defect explanations using an existing hosted model.
- **Application role:** retrieve snapshots, select context, budget calls, validate findings, report coverage.
- **Provider integration:** LiteLLM; Gemini used in the successful prepared live demo.
- **No model training:** inference and prompt engineering only.
- **No vector database:** deterministic Git/context selection.
- **No model execution tools:** bounded review pipeline.
- **No automatic fixes, merges, or inline diff comments.** A web dashboard and optional report-link comment publisher are implemented; external production setup remains.
- **Key distinction:** valid structure and real line evidence do not prove semantic correctness.
- **Evidence:** 116 local tests passed with 4 Windows skips; uploaded four-job hosted build passed; one live Gemini demo succeeded.
- **Outstanding validation:** full live accuracy evaluation with human scoring and a confirmed hosted live PR review.
- **Best next step:** learn to trace the code and demonstrate one review confidently.

Related references: [architecture](ARCHITECTURE.md), [configuration](CONFIGURATION.md), [evaluation](EVALUATION.md), and [project README](../../README.md). Older implementation-status documents may describe the pre-upload stage; use the explicit validation distinctions above when discussing the current state.
