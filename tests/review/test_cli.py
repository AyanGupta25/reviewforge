import json
import os
import subprocess
import sys

import pytest

from reviewforge.cli import main
from reviewforge.config import Config, load_config
from reviewforge.git_source import GitSource
from reviewforge.provider import FakeProvider, LiteLLMProvider, ProviderError
from reviewforge.reporting import exit_code, render, write_output

from .conftest import finding


def argv(changed):
    repo, base, head = changed
    return ["review", "--repo", str(repo.path), "--base", base, "--head", head]


def test_cli_dry_run_and_missing_model(changed, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert main(argv(changed) + ["--dry-run", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "dry_run" and report["planned_segments"] > 0
    assert main(argv(changed)) == 2
    assert "--model" in capsys.readouterr().err


def test_cli_review_threshold_and_read_only(changed, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    repo, _, _ = changed
    repo.write("src/users.py", "DIRTY\n")
    repo.write("untracked.py", "UNTRACKED\n")
    before = {
        str(path.relative_to(repo.path)): path.read_bytes()
        for path in repo.path.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(repo.path).parts
    }
    status = repo.git("status", "--porcelain=v1", "-z")
    index = (repo.path / ".git" / "index").read_bytes()
    refs = repo.git("show-ref")
    provider = FakeProvider([json.dumps({"findings": [finding()]})])
    assert main(argv(changed) + ["--format", "json", "--fail-on", "high"], provider) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["findings"] and report["status"] == "complete"
    assert status == repo.git("status", "--porcelain=v1", "-z")
    assert index == (repo.path / ".git" / "index").read_bytes()
    assert refs == repo.git("show-ref")
    assert all((repo.path / path).read_bytes() == content for path, content in before.items())


def test_subprocess_dry_run(changed, tmp_path):
    env = os.environ.copy()
    env["XDG_CONFIG_HOME"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-m", "reviewforge", *argv(changed), "--dry-run", "--format", "json"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0 and json.loads(result.stdout)["status"] == "dry_run"
    assert not result.stderr


@pytest.mark.parametrize(
    "status,threshold,severity,expected",
    [
        ("complete", "none", "critical", 0),
        ("complete", "high", "medium", 0),
        ("complete", "high", "critical", 1),
        ("partial", "low", "critical", 3),
        ("failed", "none", "low", 2),
        ("no_changes", "high", None, 0),
    ],
)
def test_exit_policy(status, threshold, severity, expected):
    report = {"status": status, "findings": [{"severity": severity}] if severity else []}
    assert exit_code(report, threshold) == expected


def test_safe_outputs_and_overwrite(changed, tmp_path):
    repo, _, _ = changed
    source = GitSource(repo.path)
    with pytest.raises(ValueError, match="tracked"):
        write_output(repo.path / "src/users.py", "bad", source, overwrite=True)
    with pytest.raises(ValueError, match="metadata"):
        write_output(repo.path / ".git" / "config", "bad", source, overwrite=True)
    target = tmp_path / "report.json"
    write_output(target, "first", source)
    with pytest.raises(ValueError, match="exists"):
        write_output(target, "second", source)
    write_output(target, "second", source, overwrite=True)
    assert target.read_text() == "second"
    assert not list(tmp_path.glob(".reviewforge-*"))


def test_bad_output_is_rejected_before_provider_calls(changed, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    repo, _, _ = changed
    provider = FakeProvider(['{"findings":[]}'])
    assert main(argv(changed) + ["--output", str(repo.path / "src/users.py")], provider) == 2
    assert not provider.calls


def test_symlink_output_rejected(tmp_path):
    target = tmp_path / "real"
    target.write_text("keep")
    link = tmp_path / "link"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation not permitted")
    with pytest.raises(ValueError, match="symlinks"):
        write_output(link, "bad", overwrite=True)


def test_rendering_sanitizes_model_and_metadata():
    report = {
        "status": "complete",
        "warnings": ["<script>evil</script>\x1b[31m"],
        "revisions": {},
        "findings": [],
    }
    markdown = render(report, "markdown")
    assert "<script>" not in markdown and "\x1b" not in markdown
    assert "&lt;script&gt;" in markdown
    assert "\x1b" not in render(report, "json")


def test_usage_counts_remain_visible_without_exposing_credentials():
    report = {
        "status": "partial",
        "findings": [],
        "revisions": {},
        "usage": {
            "model": "fake",
            "attempts": 2,
            "estimated_input_tokens": 8500,
            "actual_input_tokens": None,
            "actual_output_tokens": None,
        },
    }
    rendered = render(report, "markdown")
    assert "Estimated input count: 8500" in rendered
    assert "Attempts: 2" in rendered


def test_trusted_config_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    config = tmp_path / "reviewforge" / "config.json"
    config.parent.mkdir()
    config.write_text(json.dumps({"model": "configured", "max_files": 2}))
    assert load_config({"model": "explicit"}).model == "explicit"
    assert load_config({}).max_files == 2
    config.write_text('{"execute":"bad"}')
    with pytest.raises(ValueError):
        load_config({})


@pytest.mark.parametrize(
    "settings",
    [
        {"max_files": True},
        {"timeout": float("nan")},
        {"max_requests": -1},
        {"exclude": "bad"},
        {"max_findings": 1.2},
        {"context_window": 1},
    ],
)
def test_config_rejects_bad_types_and_ranges(settings):
    with pytest.raises(ValueError):
        Config(**settings).validate()


def test_provider_timeout_is_bounded(monkeypatch):
    def timeout(*args, **kwargs):
        assert kwargs["timeout"] == 0.1
        assert args[0][1] == "-I"
        raise subprocess.TimeoutExpired(args[0], 0.1)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(ProviderError, match="provider_timeout"):
        LiteLLMProvider().complete([], Config(model="fake"), 0.1)


def test_no_editor_or_shell_path_used(changed, monkeypatch):
    original = subprocess.run
    commands = []

    def record(command, *args, **kwargs):
        commands.append(command)
        assert not kwargs.get("shell")
        assert command[0] == "git"
        return original(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", record)
    assert main(argv(changed), FakeProvider(['{"findings":[]}'])) == 0
    assert commands
    assert all(
        not any(token in {"checkout", "commit", "reset", "clean", "fetch"} for token in command[1:])
        for command in commands
    )
