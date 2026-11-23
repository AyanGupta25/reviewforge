import base64
import json
import urllib.error

import pytest

from scripts.publish_web_report import MARKER, publish


@pytest.fixture
def publication():
    report = {
        "status": "complete",
        "findings": [],
        "revisions": {"head": "a" * 40},
    }
    env = {
        "GITHUB_REPOSITORY": "owner/tool",
        "GITHUB_RUN_ID": "123",
        "PR_NUMBER": "42",
        "REVIEWFORGE_REPORTS_REPOSITORY": "owner/private-reports",
        "REVIEWFORGE_REPORTS_TOKEN": "storage-token",
        "GH_TOKEN": "comment-token",
        "REVIEWFORGE_WEB_URL": "https://reviews.example.com",
        "POST_COMMENT": "true",
    }
    return report, env


def mock_api(calls, private=True, comments=None):
    def api(path, token, method="GET", body=None):
        calls.append((path, token, method, body))
        if path == "/repos/owner/private-reports":
            return {"private": private}
        if method == "GET" and "/contents/" in path:
            raise urllib.error.HTTPError("https://api.github.com", 404, "missing", {}, None)
        if method == "GET" and "/comments?" in path:
            return comments or []
        return {"ok": True}

    return api


def test_private_publication_and_comment_reuse_one_report(publication):
    report, env = publication
    calls = []
    assert publish(report, env, mock_api(calls)) == "https://reviews.example.com/report?id=123"
    saved = next(call for call in calls if call[2] == "PUT")
    envelope = json.loads(base64.b64decode(saved[3]["content"]))
    assert envelope["report"] == report and envelope["pr"] == 42
    comment = calls[-1]
    assert comment[2] == "POST" and "report?id=123" in comment[3]["body"]
    assert "a" * 40 in comment[3]["body"]


def test_public_storage_never_receives_report(publication):
    report, env = publication
    calls = []
    with pytest.raises(ValueError, match="private"):
        publish(report, env, mock_api(calls, private=False))
    assert len(calls) == 1


def test_comment_is_opt_in(publication):
    report, env = publication
    env["POST_COMMENT"] = "false"
    calls = []
    publish(report, env, mock_api(calls))
    assert all("/issues/" not in call[0] for call in calls)


def test_only_bot_owned_comment_can_be_updated(publication):
    report, env = publication
    comments = [
        {"id": 8, "body": MARKER, "user": {"login": "someone"}},
        {"id": 9, "body": MARKER, "user": {"login": "github-actions[bot]"}},
    ]
    calls = []
    publish(report, env, mock_api(calls, comments=comments))
    assert calls[-1][0].endswith("/comments/9") and calls[-1][2] == "PATCH"


@pytest.mark.parametrize(
    "url",
    [
        "http://reviews.example.com",
        "https://user:pass@example.com",
        "https://example.com/x",
        "https://example.com/?token=x",
    ],
)
def test_invalid_publication_urls_refused_before_network(publication, url):
    report, env = publication
    env["REVIEWFORGE_WEB_URL"] = url
    calls = []
    with pytest.raises(ValueError):
        publish(report, env, mock_api(calls))
    assert not calls


def test_existing_report_updated_on_rerun(publication):
    report, env = publication
    env["POST_COMMENT"] = "false"
    calls = []
    original = mock_api(calls)

    def api(path, token, method="GET", body=None):
        if method == "GET" and "/contents/" in path:
            return {"sha": "existing-object"}
        return original(path, token, method, body)

    publish(report, env, api)
    assert next(call for call in calls if call[2] == "PUT")[3]["sha"] == "existing-object"
