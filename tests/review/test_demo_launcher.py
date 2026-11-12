import subprocess

import pytest

from scripts import run_review_demo

from .conftest import Repository


def test_demo_launcher_handles_different_owner_without_global_trust(tmp_path, monkeypatch, capsys):
    (tmp_path / ".venv").mkdir()
    repo = Repository(tmp_path / ".venv" / "local-review-demo")
    repo.commit({"a.py": "before\n"})
    repo.commit({"a.py": "after\n"})
    monkeypatch.setattr(
        run_review_demo, "__file__", str(tmp_path / "scripts" / "run_review_demo.py")
    )
    original = subprocess.run
    commands = []

    def different_owner(command, **kwargs):
        if command[0] == "git":
            kwargs["env"]["GIT_TEST_ASSUME_DIFFERENT_OWNER"] = "1"
            commands.append(command)
        return original(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", different_owner)
    assert run_review_demo.main(["--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "Repository root verified" in output and "dry_run" in output
    assert commands and all("safe.directory=" + repo.path.as_posix() in cmd for cmd in commands)
    assert all("safe.directory=*" not in cmd and "--global" not in cmd for cmd in commands)


@pytest.mark.parametrize(
    "provider,key_variable,model",
    [
        ("groq", "GROQ_API_KEY", "groq/openai/gpt-oss-20b"),
        ("gemini", "GEMINI_API_KEY", "gemini/gemini-3.5-flash-lite"),
    ],
)
def test_demo_never_falls_back_to_openai(
    tmp_path, monkeypatch, capsys, provider, key_variable, model
):
    (tmp_path / ".venv").mkdir()
    repo = Repository(tmp_path / ".venv" / "local-review-demo")
    repo.commit({"a.py": "before\n"})
    repo.commit({"a.py": "after\n"})
    monkeypatch.setattr(
        run_review_demo, "__file__", str(tmp_path / "scripts" / "run_review_demo.py")
    )
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai-key")
    monkeypatch.delenv(key_variable, raising=False)
    calls = []
    monkeypatch.setattr(run_review_demo, "review_main", lambda args: calls.append(args) or 2)
    assert run_review_demo.main(["--provider", provider]) == 2
    assert not calls and key_variable + " is not set" in capsys.readouterr().out
    monkeypatch.setenv(key_variable, "fake-provider-key")
    assert run_review_demo.main(["--provider", provider]) == 2
    assert len(calls) == 1
    assert calls[0][calls[0].index("--model") + 1] == model
    assert "openai/gpt-4.1-mini" not in calls[0]
