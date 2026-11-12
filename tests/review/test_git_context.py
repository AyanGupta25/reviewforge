import os
import subprocess

import pytest

from reviewforge.budget import estimate_tokens
from reviewforge.config import Config
from reviewforge.context import build_plan
from reviewforge.diff_parser import diff_hunks, parse_hunks
from reviewforge.git_source import GitError, GitSource
from reviewforge.prompts import messages_for


def test_explicit_trust_is_scoped_to_one_repo(changed, monkeypatch):
    repo, base, head = changed
    original = subprocess.run
    calls = []

    def simulate_different_owner(command, **kwargs):
        kwargs["env"]["GIT_TEST_ASSUME_DIFFERENT_OWNER"] = "1"
        calls.append(command)
        return original(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", simulate_different_owner)
    with pytest.raises(GitError, match="ownership"):
        GitSource(repo.path)
    plan = build_plan(GitSource(repo.path, trust_repo=True), base, head, Config())
    assert plan.chunks
    trusted_calls = calls[1:]
    expected = "safe.directory=" + repo.path.resolve().as_posix()
    assert all(expected in command for command in trusted_calls)
    assert all("safe.directory=*" not in command and "--global" not in command for command in calls)


def test_snapshot_ignores_dirty_worktree_and_subdirectory(changed):
    repo, base, head = changed
    repo.write("src/users.py", "DIRTY_SECRET_NOT_CONTEXT")
    repo.write("untracked.py", "UNTRACKED_NOT_CONTEXT")
    plan = build_plan(GitSource(repo.path / "src"), base, head, Config())
    envelope = str([chunk.envelope() for chunk in plan.chunks])
    assert "return user.name" in envelope
    assert "DIRTY_SECRET_NOT_CONTEXT" not in envelope
    assert "UNTRACKED_NOT_CONTEXT" not in envelope
    assert plan.revisions["head"] == head


def test_merge_base_not_base_tip(repo):
    branch = repo.commit({"shared.py": "old\n"})
    repo.git("checkout", "-b", "feature")
    head = repo.commit({"feature.py": "new\n"})
    repo.git("checkout", "main")
    base = repo.commit({"shared.py": "base moved\n"})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert plan.revisions["merge_base"] == branch
    assert [file.path for file in plan.files] == ["feature.py"]


@pytest.mark.parametrize("path", ["space name.py", "\u96ea.py", "--option.py", "a;echo.py"])
def test_manifest_paths(repo, path):
    base = repo.commit({path: "before\n"})
    head = repo.commit({path: "after\n"})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert plan.files[0].path == path
    assert plan.chunks[0].blocks[1].path == path


@pytest.mark.skipif(os.name == "nt", reason="Windows prohibits tabs/newlines in filenames")
@pytest.mark.parametrize("path", ["tab\tname.py", "line\nbreak.py", "back\\slash.py"])
def test_posix_unusual_paths(repo, path):
    base = repo.commit({path: "before\n"})
    head = repo.commit({path: "after\n"})
    assert build_plan(GitSource(repo.path), base, head, Config()).files[0].path == path


def test_rename_and_deleted_old_coordinates(repo):
    base = repo.commit({"old.py": "a\nb\nc\nd\ne\nf\n", "deleted.py": "gone\n"})
    repo.git("mv", "old.py", "new.py")
    head = repo.commit({"new.py": "a\nb\nchanged\nd\ne\nf\n", "deleted.py": None})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    rename = next(file for file in plan.files if file.path == "new.py")
    assert rename.old_path == "old.py" and rename.change.startswith("R")
    deleted = next(chunk for chunk in plan.chunks if chunk.path == "deleted.py")
    assert deleted.changed == {"LEFT": {1}, "RIGHT": set()}
    assert deleted.blocks[0].revision == base


@pytest.mark.parametrize(
    "path,content,reason",
    [
        (".env", "PASSWORD=do-not-send", "sensitive_file"),
        ("keys/id_rsa", "private", "sensitive_file"),
        (".aws/config", "private", "sensitive_file"),
        ("package-lock.json", "{}", "generated_or_lockfile"),
        ("vendor/lib.py", "generated", "metadata_or_generated_directory"),
        ("image.dat", b"binary\0blob", "binary"),
        ("latin.txt", b"\xff\xfe", "unsupported_encoding"),
    ],
)
def test_exclusions(repo, path, content, reason):
    base = repo.commit({"keep.txt": "same\n"})
    head = repo.commit({path: content})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert plan.files[0].reason == reason
    assert not plan.chunks


def test_blob_and_file_limits(repo):
    base = repo.commit({"before": "same"})
    head = repo.commit({"a.py": "a\n", "b.py": "b\n", "large.py": "x" * 100})
    plan = build_plan(GitSource(repo.path), base, head, Config(max_files=1, max_blob_bytes=50))
    assert [file.status for file in plan.files] == ["planned", "deferred", "excluded"]
    assert plan.files[2].reason == "oversized_blob"


def test_related_context_committed_and_excluded(repo):
    base = repo.commit(
        {
            "src/users.py": "from .auth import value\nold\n",
            "src/auth.py": "value = 1\n",
            "tests/test_users.py": "assert True\n",
        }
    )
    head = repo.commit({"src/users.py": "from .auth import value\nnew\n"})
    repo.write("src/auth.py", "DIRTY_AUTH")
    plan = build_plan(GitSource(repo.path), base, head, Config(exclude=("tests/*",)))
    assert plan.context_files == ["src/auth.py"]
    assert "DIRTY_AUTH" not in str(plan.chunks[0].envelope())


def test_chunking_deterministic_with_complete_segment_coverage(repo):
    base = repo.commit({"large.py": "old\n"})
    head = repo.commit({"large.py": "".join(f"value_{i} = {i}\n" for i in range(300))})
    config = Config(chunk_tokens=4000)
    first = build_plan(GitSource(repo.path), base, head, config)
    second = build_plan(GitSource(repo.path), base, head, config)
    assert len(first.chunks) > 1
    assert first.public() == second.public()
    assert all(estimate_tokens(messages_for(chunk, True)) <= 4000 for chunk in first.chunks)
    lines = set().union(*(chunk.changed["RIGHT"] for chunk in first.chunks))
    assert lines == set(range(1, 301))


def test_single_huge_line_is_deferred(repo):
    base = repo.commit({"a.py": "old\n"})
    head = repo.commit({"a.py": "x" * 12000 + "\n"})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert any(segment["status"] == "deferred" for segment in plan.files[0].segments)


def test_bounded_sibling_caller_context(repo):
    base = repo.commit(
        {
            "lookup.py": "def lookup(key):\n    return {'name': key}\n",
            "service.py": (
                "from .lookup import lookup\ndef name(key):\n    return lookup(key)['name']\n"
            ),
        }
    )
    head = repo.commit({"lookup.py": "def lookup(key):\n    return key\n"})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert "service.py" in plan.context_files


def test_deleted_directory_does_not_break_context(repo):
    base = repo.commit({"removed/a.py": "def gone():\n    return 1\n"})
    head = repo.commit({"removed/a.py": None})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert plan.chunks and plan.chunks[0].changed["LEFT"] == {1, 2}


@pytest.mark.parametrize("revision", ["--help", "", "missing-branch"])
def test_invalid_revision(changed, revision):
    repo, _, head = changed
    with pytest.raises(GitError):
        GitSource(repo.path).revisions(revision, head)


def test_worktree(changed, tmp_path):
    repo, base, head = changed
    target = tmp_path / "worktree"
    repo.git("worktree", "add", "--detach", str(target), head)
    assert build_plan(GitSource(target), base, "HEAD", Config()).revisions["head"] == head


def test_shallow_and_unrelated(repo, tmp_path):
    base = repo.commit({"a.py": "old\n"})
    repo.commit({"a.py": "new\n"})
    shallow = tmp_path / "shallow"
    repo.git("clone", "--depth", "1", repo.path.as_uri(), str(shallow))
    with pytest.raises(GitError, match="Shallow"):
        GitSource(shallow)
    repo.git("checkout", "--orphan", "unrelated")
    other = repo.commit({"b.py": "other"})
    with pytest.raises(GitError):
        GitSource(repo.path).revisions(base, other)


def test_symlink_and_submodule_metadata(repo):
    base = repo.commit({"a.py": "old\n"})
    blob = repo.git("hash-object", "a.py")
    repo.git("update-index", "--add", "--cacheinfo", f"120000,{blob},link")
    repo.git("update-index", "--add", "--cacheinfo", f"160000,{base},submodule")
    repo.git("commit", "-m", "metadata")
    plan = build_plan(GitSource(repo.path), base, "HEAD", Config())
    assert {file.reason for file in plan.files} == {
        "symlink_metadata_only",
        "submodule_metadata_only",
    }


def test_multiple_merge_bases_are_rejected(repo):
    common = repo.commit({"a.py": "base\n"})
    a = repo.commit({"a.py": "branch a\n"})
    repo.git("checkout", "--detach", common)
    b = repo.commit({"a.py": "branch b\n"})
    tree = repo.git("rev-parse", "HEAD^{tree}")
    left = repo.git("commit-tree", tree, "-p", a, "-p", b, "-m", "left")
    right = repo.git("commit-tree", tree, "-p", b, "-p", a, "-m", "right")
    with pytest.raises(GitError, match="unambiguous"):
        GitSource(repo.path).revisions(left, right)


def test_git_native_diff_handles_unicode_line_separator(repo):
    base = repo.commit({"a.py": "x\u2028y\nunchanged\n"})
    head = repo.commit({"a.py": "z\u2028y\nunchanged\n"})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    assert plan.chunks[0].changed == {"LEFT": {1}, "RIGHT": {1}}


def test_environment_example_is_redacted_but_actual_environment_excluded(repo):
    base = repo.commit({"a.py": "same\n"})
    head = repo.commit({".env.example": "PASSWORD=example-value\n", ".env.production": "private\n"})
    plan = build_plan(GitSource(repo.path), base, head, Config())
    states = {file.path: file.status for file in plan.files}
    assert states == {".env.example": "planned", ".env.production": "excluded"}
    prompt = str(messages_for(plan.chunks[0]))
    assert "example-value" not in prompt


def test_diff_line_numbers_and_no_newline():
    rows = parse_hunks("@@ -3,2 +3,2 @@\n-old\n+new\n context\n\\ No newline at end of file")[0]
    assert [(row.old_line, row.new_line) for row in rows] == [(3, None), (None, 3), (4, 4)]
    assert diff_hunks("same", "same\n")[0][0].old_line == 1
    assert diff_hunks("a\r\n", "b\r\n")[0][1].new_line == 1
    assert diff_hunks("x\u2028z\n", "y\u2028z\n")[0][1].new_line == 1
