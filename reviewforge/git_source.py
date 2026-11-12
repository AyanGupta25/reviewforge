"""Git object reads only: no checkout, hooks, target imports, or shell commands."""

import os
import re
import subprocess
from pathlib import Path

from .diff_parser import Row, parse_hunks, text_lines
from .schemas import Change


class GitError(ValueError):
    pass


class GitSource:
    def __init__(self, path, trust_repo=False):
        self.root = Path(path).resolve()
        self.trusted_root = self.root if trust_repo else None
        top = (
            self.run("rev-parse", "--show-toplevel")
            .removesuffix(b"\n")
            .decode("utf-8", "surrogateescape")
        )
        self.root = Path(top)
        self.git_dir = Path(
            self.run("rev-parse", "--absolute-git-dir")
            .removesuffix(b"\n")
            .decode("utf-8", "surrogateescape")
        )
        common = (
            self.run("rev-parse", "--git-common-dir")
            .removesuffix(b"\n")
            .decode("utf-8", "surrogateescape")
        )
        self.common_dir = (self.root / common).resolve()
        if self.run("rev-parse", "--is-shallow-repository").strip() == b"true":
            raise GitError("Shallow history: fetch full history explicitly before reviewing")

    def run(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(
            GIT_OPTIONAL_LOCKS="0",
            GIT_NO_LAZY_FETCH="1",
            GIT_TERMINAL_PROMPT="0",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_LITERAL_PATHSPECS="1",
        )
        try:
            command = ["git", "--no-pager", "-c", "core.fsmonitor=false"]
            if self.trusted_root is not None:
                # Explicit, per-process exception for one selected directory; never '*'.
                command.extend(["-c", "safe.directory=" + self.trusted_root.as_posix()])
            command.extend(["-C", str(self.root), *args])
            result = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitError("Git unavailable or read timed out") from exc
        if result.returncode:
            # Git stderr can contain attacker-controlled paths/config: do not echo it.
            steps = {
                "--show-toplevel": "locating repository root",
                "--absolute-git-dir": "locating Git metadata",
                "--git-common-dir": "locating shared Git metadata",
                "--is-shallow-repository": "checking history depth",
                "--verify": "resolving commit revision",
            }
            step = steps.get(args[1], args[0]) if len(args) > 1 else args[0]
            detail = "check repository, revisions, and full history"
            if b"dubious ownership" in result.stderr.lower():
                detail = (
                    "Git rejected the repository ownership; "
                    "use --trust-repo only for this repository if you trust its owner"
                )
            elif b"not a git repository" in result.stderr.lower():
                detail = "the selected folder does not contain accessible Git metadata"
            elif b"cannot change to" in result.stderr.lower():
                detail = "the selected repository folder could not be opened"
            raise GitError(f"Git failed while {step}: {detail}")
        return result.stdout

    def resolve(self, revision):
        if not isinstance(revision, str) or not revision or revision.startswith("-"):
            raise GitError("Revision must be nonempty and must not start with '-'")
        oid = self.run("rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
        oid = oid.decode("ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{40,64}", oid):
            raise GitError("Git did not return a valid commit object ID")
        return oid

    def revisions(self, base, head):
        base_oid, head_oid = self.resolve(base), self.resolve(head)
        bases = self.run("merge-base", "--all", base_oid, head_oid).decode("ascii").split()
        if len(bases) != 1:
            raise GitError("Review requires one unambiguous merge base")
        return {
            "requested_base": base,
            "requested_head": head,
            "base": base_oid,
            "head": head_oid,
            "merge_base": bases[0],
        }

    def changes(self, revisions):
        raw = self.run(
            "diff-tree",
            "--no-commit-id",
            "--no-ext-diff",
            "--no-textconv",
            "-r",
            "-z",
            "--no-abbrev",
            "-M",
            revisions["merge_base"],
            revisions["head"],
            "--",
        ).split(b"\0")
        changes = []
        index = 0
        while index < len(raw) and raw[index]:
            metadata = raw[index].decode("ascii").split()
            old_mode, new_mode, old_oid, new_oid, status = metadata
            old_path = raw[index + 1].decode("utf-8", "surrogateescape")
            index += 2
            path = old_path
            if status[0] in "RC":
                path = raw[index].decode("utf-8", "surrogateescape")
                index += 1
            changes.append(Change(path, old_path, status, old_mode[1:], new_mode, old_oid, new_oid))
        return sorted(changes, key=lambda item: item.path)

    def blob(self, oid, limit):
        if set(oid) == {"0"}:
            return ""
        size = int(self.run("cat-file", "-s", oid))
        if size > limit:
            raise ValueError("oversized_blob")
        data = self.run("cat-file", "blob", oid)
        if b"\0" in data:
            raise ValueError("binary")
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("unsupported_encoding") from exc

    def hunks(self, change, old, new):
        """Git-native alignment for blob pairs; absent sides have no ambiguous alignment."""
        if set(change.old_oid) == {"0"}:
            rows = [Row("+", None, line) for line in range(1, len(text_lines(new)) + 1)]
            return [rows] if rows else []
        if set(change.new_oid) == {"0"}:
            rows = [Row("-", line, None) for line in range(1, len(text_lines(old)) + 1)]
            return [rows] if rows else []
        patch = self.run(
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--no-renames",
            "--diff-algorithm=myers",
            "--no-indent-heuristic",
            "--unified=3",
            "--inter-hunk-context=0",
            "--output-indicator-new=+",
            "--output-indicator-old=-",
            "--output-indicator-context= ",
            change.old_oid,
            change.new_oid,
            "--",
        ).decode("utf-8")
        return parse_hunks(patch)

    def tree_entry(self, revision, path):
        data = self.run("ls-tree", "-z", revision, "--", path)
        if not data:
            return None
        metadata, actual = data.rstrip(b"\0").split(b"\t", 1)
        if actual.decode("utf-8", "surrogateescape") != path:
            return None
        mode, kind, oid = metadata.decode("ascii").split()
        return mode, kind, oid

    def siblings(self, revision, directory):
        tree = revision
        if directory != ".":
            entry = self.tree_entry(revision, directory)
            if not entry or entry[1] != "tree":
                return []
            tree = entry[2]
        result = []
        for entry in self.run("ls-tree", "-z", tree).split(b"\0"):
            if not entry:
                continue
            metadata, name = entry.split(b"\t", 1)
            mode, kind, oid = metadata.decode("ascii").split()
            result.append((name.decode("utf-8", "surrogateescape"), mode, kind, oid))
        return result

    def is_tracked(self, path):
        relative = Path(path).resolve().relative_to(self.root).as_posix()
        return bool(self.run("ls-files", "-z", "--", relative))
