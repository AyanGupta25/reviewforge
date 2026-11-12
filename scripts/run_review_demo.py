"""Run the prepared demo with a credential-free Git preflight before any API call."""

import argparse
import json
import os
import shutil
from pathlib import Path

from reviewforge.cli import main as review_main
from reviewforge.git_source import GitError, GitSource
from reviewforge.security import safe_text

HINTS = {
    "provider_credit_balance_exhausted": "No prepaid API credits remain in this organization.",
    "provider_organization_usage_limit_exceeded": "Check the approved organization usage limit.",
    "provider_organization_spend_limit_exceeded": "Check the organization spend limit.",
    "provider_project_spend_limit_exceeded": "Check the selected project's enforced spend limit.",
    "provider_api_key_spend_limit_exceeded": "Check the API key's configured spend limit.",
    "provider_insufficient_quota": "Check API billing, available credits, and project quota.",
    "provider_rate_limited": "Wait briefly and check the project's API rate limits.",
    "provider_authentication_failed": (
        "The provider rejected the key; check the key set in this terminal."
    ),
    "provider_permission_denied": "Check the key's project permissions and access to this model.",
    "provider_model_not_found": ("Check whether this API project can access the selected model."),
    "provider_connection_failed": "Check internet access, proxy settings, and certificate trust.",
    "provider_timeout": "The provider request timed out; check connectivity and service status.",
    "provider_invalid_json_schema": "The provider rejected the structured-output schema.",
    "invalid_model_output": "The model response did not satisfy the required review format.",
}

PROVIDERS = {
    "openai": ("OPENAI_API_KEY", "openai/gpt-4.1-mini"),
    "groq": ("GROQ_API_KEY", "groq/openai/gpt-oss-20b"),
    "gemini": ("GEMINI_API_KEY", "gemini/gemini-3.5-flash-lite"),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--provider", choices=tuple(PROVIDERS), default="openai")
    args = parser.parse_args(argv)
    key_variable, model = PROVIDERS[args.provider]
    root = Path(__file__).resolve().parents[1]
    repo = root / ".venv" / "local-review-demo"
    output = root / ".venv" / "first-live-review.md"
    print("Git executable:", shutil.which("git") or "NOT FOUND", flush=True)
    print("Demo folder:", repo, flush=True)
    step = "opening demo repository"
    try:
        # This launcher addresses only the known, locally prepared demo repository.
        source = GitSource(repo, trust_repo=True)
        print("Repository root verified.", flush=True)
        step = "resolving the demo's HEAD commit"
        head = source.resolve("HEAD")
        print("Head commit:", head, flush=True)
        step = "resolving the demo's parent commit"
        base = source.resolve("HEAD~1")
        print("Base commit:", base, flush=True)
    except GitError as exc:
        print(f"Preflight failed while {step}: {exc}", flush=True)
        print("No provider request was made. Share these diagnostic lines; keep your key private.")
        return 2
    command = ["review", "--repo", str(repo), "--base", base, "--head", head, "--trust-repo"]
    if args.dry_run:
        return review_main(command + ["--dry-run"])
    if not os.environ.get(key_variable):
        print(f"{key_variable} is not set. Use the terminal where you entered that provider's key.")
        return 2
    print(f"Git preflight passed. Selected provider: {args.provider}; model: {model}.", flush=True)
    if args.provider == "groq":
        print(
            "Use a Groq Free-plan account for free-tier testing. No OpenAI API is used.", flush=True
        )
    elif args.provider == "gemini":
        print(
            "Use an eligible Gemini Free-tier project for free testing. No OpenAI API is used.",
            flush=True,
        )
    else:
        print("Starting a real OpenAI review; this uses API credits.", flush=True)
    machine_report = output.with_suffix(".json")
    previous = machine_report.stat().st_mtime_ns if machine_report.exists() else None
    code = review_main(
        command
        + [
            "--model",
            model,
            "--max-requests",
            "2",
            "--format",
            "json",
            "--output",
            str(machine_report),
            "--overwrite",
        ]
    )
    if machine_report.exists() and machine_report.stat().st_mtime_ns != previous:
        from reviewforge.reporting import render, write_output

        report = json.loads(machine_report.read_text(encoding="utf-8"))
        write_output(output, render(report, "markdown"), overwrite=True)
        print("Review status:", report["status"], flush=True)
        for error in report.get("errors", []):
            print("Provider error:", safe_text(error), flush=True)
            if error in HINTS:
                print(HINTS[error], flush=True)
        print("Report:", output, flush=True)
    if code:
        print("Review incomplete. Share the error or report Errors section, without your key.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
