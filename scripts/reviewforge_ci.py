"""Trusted manual CI entry point. Never check out or execute the PR's tree."""

import base64
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from reviewforge.cli import main as review_main
from reviewforge.reporting import render, write_output

KEY_VARIABLES = {
    "GROQ_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "AZURE_API_KEY",
}


def configure_credentials():
    name = os.environ.get("REVIEWFORGE_API_KEY_ENV") or "OPENAI_API_KEY"
    if name not in KEY_VARIABLES:
        raise ValueError("Choose a supported provider credential variable")
    value = os.environ.get("REVIEWFORGE_API_KEY") or os.environ.get(name)
    if not value:
        raise ValueError("Configure a model provider secret")
    os.environ[name] = value


def prepare_target(number, repository, token, target):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", number):
        raise ValueError("PR number must be a positive integer")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Invalid repository name")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}/pulls/{number}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        metadata = json.loads(response.read(1048576))
    base, head = metadata["base"]["sha"], metadata["head"]["sha"]
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base, head)):
        raise ValueError("GitHub returned invalid commit IDs")
    target.mkdir()
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    authorization = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
        GIT_CONFIG_VALUE_0="AUTHORIZATION: basic " + authorization,
    )

    def git(*args):
        process = subprocess.run(
            ["git", "-C", str(target), *args],
            env=env,
            capture_output=True,
            timeout=180,
            check=False,
        )
        if process.returncode:
            raise ValueError("PR fetch failed; exact refs must be available with full history")
        return process.stdout.decode().strip()

    git("init", "-b", "review-data")
    url = f"https://github.com/{repository}.git"
    git("fetch", "--no-tags", "--no-recurse-submodules", url, base)
    git(
        "fetch",
        "--no-tags",
        "--no-recurse-submodules",
        url,
        f"refs/pull/{number}/head:refs/reviewforge/head",
    )
    if git("rev-parse", "refs/reviewforge/head") != head:
        raise ValueError("PR changed while fetching; rerun review for the new head")
    return base, head


def main():
    output = Path(os.environ["RUNNER_TEMP"]) / "reviewforge-reports"
    output.mkdir(exist_ok=True)
    try:
        token = os.environ.get("GH_TOKEN", "")
        model = os.environ.get("REVIEWFORGE_MODEL", "")
        if not token or not model:
            raise ValueError("Configure GH_TOKEN and REVIEWFORGE_MODEL")
        configure_credentials()
        target = Path(os.environ["RUNNER_TEMP"]) / "reviewforge-target"
        base, head = prepare_target(
            os.environ["PR_NUMBER"], os.environ["GITHUB_REPOSITORY"], token, target
        )
        code = review_main(
            [
                "review",
                "--repo",
                str(target),
                "--base",
                base,
                "--head",
                head,
                "--model",
                model,
                "--format",
                "json",
                "--output",
                str(output / "review.json"),
                "--fail-on",
                "high",
            ]
        )
        report_path = output / "review.json"
        if report_path.exists():
            report = json.loads(report_path.read_text(encoding="utf-8"))
            write_output(output / "review.md", render(report, "markdown"))
            # Render the same report to logs without another model request.
            print(render(report, "terminal"), flush=True)
    except Exception:
        # SDK/GitHub exceptions may embed authorization headers or PR-controlled data.
        print(
            "CI review setup failed; check credentials, PR refs, and full history.", file=sys.stderr
        )
        code = 2
    (output / "exit-code.txt").write_text(str(code), encoding="ascii")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
