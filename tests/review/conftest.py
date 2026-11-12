import os
import subprocess
from pathlib import Path

import pytest


class Repository:
    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Review test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        env = os.environ.copy()
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        return (
            subprocess.check_output(["git", "-C", str(self.path), *args], env=env).decode().strip()
        )

    def write(self, path, content):
        target = self.path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8", newline="")

    def commit(self, files):
        for path, content in files.items():
            if content is None:
                (self.path / path).unlink()
            else:
                self.write(path, content)
        self.git("add", "-A")
        self.git("commit", "--allow-empty", "-m", "fixture")
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "target")


@pytest.fixture
def changed(repo):
    base = repo.commit(
        {"src/users.py": "def user_name(user):\n    return user.name if user else 'guest'\n"}
    )
    head = repo.commit({"src/users.py": "def user_name(user):\n    return user.name\n"})
    return repo, base, head


def finding(path="src/users.py", side="RIGHT", line=2, **overrides):
    result = {
        "severity": "high",
        "category": "correctness",
        "title": "Missing users raise instead of falling back",
        "body": "The change removes the missing-user guard and accesses name unconditionally.",
        "trigger": "The lookup returns None for an unknown user.",
        "impact": "Unknown-user requests raise AttributeError instead of returning guest.",
        "path": path,
        "side": side,
        "start_line": line,
        "end_line": line,
        "confidence": "high",
        "suggestion": "Restore a guard before accessing name.",
        "evidence": [{"path": path, "side": side, "start_line": line, "end_line": line}],
    }
    result.update(overrides)
    return result
