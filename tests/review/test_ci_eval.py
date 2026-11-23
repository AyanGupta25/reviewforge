import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.evaluate_review import observations, quality_gate, score
from scripts.reviewforge_ci import configure_credentials, prepare_target

from .conftest import finding

ROOT = Path(__file__).resolve().parents[2]


def test_labeled_suite_has_required_balance():
    cases = json.loads((ROOT / "tests/fixtures/review/cases.json").read_text())
    assert len(cases) >= 20
    assert sum(bool(case["expected"]) for case in cases) >= 12
    assert sum(not case["expected"] for case in cases) >= 8
    assert len({case["id"] for case in cases}) == len(cases)
    assert all(case["before"] != case["after"] for case in cases)


def test_human_scoring_requires_decisions_and_location():
    candidate = finding()
    candidate["id"] = "finding-one"
    cases = [
        {
            "id": "bug",
            "expected": [
                {
                    "id": "label",
                    "path": "src/users.py",
                    "side": "RIGHT",
                    "start_line": 2,
                    "end_line": 2,
                }
            ],
        },
        {"id": "clean", "expected": []},
    ]
    reports = {"bug": {"findings": [candidate]}, "clean": {"findings": []}}
    with pytest.raises(ValueError, match="human judgment"):
        score(cases, reports, {})
    result = score(cases, reports, {"bug": {"finding-one": "label"}})
    assert result["precision"] == result["recall"] == 1
    assert result["false_positives_per_clean_case"] == 0


def test_ci_fetches_exact_objects_without_checkout(tmp_path, monkeypatch):
    head, base = "a" * 40, "b" * 40
    metadata = {"head": {"sha": head}, "base": {"sha": base}}

    class APIResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            return json.dumps(metadata).encode()

    commands = []

    def run(command, **kwargs):
        commands.append(command)
        assert "sensitive-token" not in str(command)
        assert not kwargs.get("shell")
        output = head.encode() if "rev-parse" in command else b""
        return SimpleNamespace(returncode=0, stdout=output)

    monkeypatch.setattr(
        "scripts.reviewforge_ci.urllib.request.urlopen", lambda *a, **k: APIResponse()
    )
    monkeypatch.setattr("scripts.reviewforge_ci.subprocess.run", run)
    assert prepare_target("42", "owner/repo", "sensitive-token", tmp_path / "target") == (
        base,
        head,
    )
    assert any("refs/pull/42/head:refs/reviewforge/head" in cmd for cmd in commands)
    assert not any("checkout" in cmd for cmd in commands)
    with pytest.raises(ValueError, match="positive integer"):
        prepare_target("42; echo bad", "owner/repo", "token", tmp_path / "bad")


def test_workflow_trust_and_pinning():
    yaml = pytest.importorskip("yaml")
    path = ROOT / ".github/workflows/reviewforge.yml"
    workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert workflow["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert workflow["on"]["workflow_dispatch"]["inputs"]["post_comment"]["default"] == "false"
    job = workflow["jobs"]["review"]
    assert "default_branch" in job["if"]
    for step in job["steps"]:
        if "uses" in step:
            assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", step["uses"])
    assert "pull_request_target" not in path.read_text()


def test_ci_supports_provider_specific_credentials(monkeypatch):
    monkeypatch.setenv("REVIEWFORGE_API_KEY_ENV", "ANTHROPIC_API_KEY")
    monkeypatch.setenv("REVIEWFORGE_API_KEY", "fake-provider-secret")
    configure_credentials()
    assert __import__("os").environ["ANTHROPIC_API_KEY"] == "fake-provider-secret"
    monkeypatch.setenv("REVIEWFORGE_API_KEY_ENV", "PATH")
    with pytest.raises(ValueError, match="supported"):
        configure_credentials()


def test_quality_gate_requires_coverage_and_actual_findings():
    metrics = {
        "precision": 1,
        "recall": 1,
        "false_positives_per_clean_case": 0,
        "valid_location_rate": 1,
        "complete_case_rate": 1,
        "segment_coverage": 1,
    }
    assert quality_gate(metrics)
    assert not quality_gate({**metrics, "complete_case_rate": 0.5})
    assert not quality_gate({**metrics, "valid_location_rate": None})
    record = {
        "total_segments": 2,
        "reviewed_segments": 1,
        "accepted_locations": 1,
        "valid_locations": 1,
        "status": "partial",
        "usage": {"duration_seconds": 3, "estimated_input_tokens": 100, "attempts": 2},
    }
    summary = observations([record])
    assert summary["segment_coverage"] == 0.5 and summary["valid_location_rate"] == 1


def test_build_workflow_is_manual_and_credential_free():
    yaml = pytest.importorskip("yaml")
    text = (ROOT / ".github/workflows/reviewforge-checks.yml").read_text()
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    job = workflow["jobs"]["check"]
    assert "default_branch" in job["if"]
    assert set(job["strategy"]["matrix"]["os"]) == {"ubuntu-latest", "windows-latest"}
    assert "secrets." not in text
    assert all(
        re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", step["uses"])
        for step in job["steps"]
        if "uses" in step
    )
