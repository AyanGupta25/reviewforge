"""Publish a sanitized report privately, then optionally link it from a PR comment."""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from reviewforge.reporting import sanitize

MARKER = "<!-- reviewforge-report-link -->"
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")


def github(path, token, method="GET", body=None):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "ReviewForge-Publisher",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read(2_000_000))


def publish(report, env=None, api=github):
    env = os.environ if env is None else env
    repo = env.get("GITHUB_REPOSITORY", "")
    storage = env.get("REVIEWFORGE_REPORTS_REPOSITORY", "")
    run_id, pr = env.get("GITHUB_RUN_ID", ""), env.get("PR_NUMBER", "")
    base_url = env.get("REVIEWFORGE_WEB_URL", "").rstrip("/")
    parsed = urllib.parse.urlparse(base_url)
    if (
        not all(REPOSITORY.fullmatch(value) for value in (repo, storage))
        or repo.lower() == storage.lower()
        or not re.fullmatch(r"[1-9][0-9]{0,19}", run_id)
        or not re.fullmatch(r"[1-9][0-9]{0,8}", pr)
        or parsed.scheme != "https"
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or any(char in base_url for char in "\r\n []()<>")
    ):
        raise ValueError("Invalid report publication configuration")
    token = env.get("REVIEWFORGE_REPORTS_TOKEN", "")
    if not token:
        raise ValueError("Configure private report storage credentials")
    metadata = api("/repos/" + storage, token)
    if metadata.get("private") is not True:
        raise ValueError("Report storage must be private")
    if report.get("status") not in {"complete", "partial", "failed", "no_changes"}:
        raise ValueError("Invalid review status")
    head = report.get("revisions", {}).get("head", "")
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("Missing exact reviewed commit")
    envelope = {
        "id": run_id,
        "repository": repo,
        "pr": int(pr),
        "published_at": datetime.now(timezone.utc).isoformat(),
        "report": sanitize(report),
    }
    payload = json.dumps(envelope, ensure_ascii=True).encode()
    if len(payload) > 900_000:
        raise ValueError("Report exceeds private storage limit")
    path = f"/repos/{storage}/contents/reports/{run_id}.json"
    body = {
        "message": f"Store ReviewForge report for workflow {run_id}",
        "content": base64.b64encode(payload).decode(),
    }
    # Rerunning the same workflow updates its report rather than failing on an existing file.
    try:
        previous = api(path, token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
    else:
        body["sha"] = previous["sha"]
    api(path, token, "PUT", body)
    url = base_url + "/report?id=" + run_id
    print("Web report:", url, "(workspace sign-in required)")
    if env.get("POST_COMMENT", "false").lower() != "true":
        return url
    comment_token = env.get("GH_TOKEN", "")
    if not comment_token:
        raise ValueError("Configure PR comment credentials")
    count = len(report.get("findings", []))
    text = (
        f"{MARKER}\n### ReviewForge review\n\n"
        f"Status: **{report['status']}** · {count} potential finding(s).\n\n"
        f"[Open the full report]({url}) (workspace sign-in required).\n\n"
        f"Reviewed commit: `{head}`. Findings require human assessment.\n"
    )
    existing = None
    # Only update comments authored by this workflow's bot, never a user-spoofed marker.
    for page in range(1, 11):
        comments = api(
            f"/repos/{repo}/issues/{pr}/comments?per_page=100&page={page}", comment_token
        )
        for comment in comments:
            if comment.get("user", {}).get(
                "login"
            ) == "github-actions[bot]" and MARKER in comment.get("body", ""):
                existing = comment["id"]
                break
        if existing or len(comments) < 100:
            break
    if existing:
        api(f"/repos/{repo}/issues/comments/{existing}", comment_token, "PATCH", {"body": text})
    else:
        api(f"/repos/{repo}/issues/{pr}/comments", comment_token, "POST", {"body": text})
    print("PR report-link comment updated.")
    return url


def main():
    try:
        path = Path(os.environ["RUNNER_TEMP"]) / "reviewforge-reports" / "review.json"
        if not path.exists():
            print("No review JSON to publish; inspect the review step.")
            return 0
        publish(json.loads(path.read_text(encoding="utf-8")))
        return 0
    except Exception:
        # Never expose raw GitHub exceptions, authorization headers, or repository content.
        print(
            "Report publication failed. Check private storage, URL, and token permissions.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
