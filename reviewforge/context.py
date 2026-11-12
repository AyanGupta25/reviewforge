"""Bounded contexts built entirely from resolved commit objects."""

import hashlib
import re
import time
from pathlib import PurePosixPath

from .budget import estimate_tokens, schema_overhead
from .diff_parser import text_lines
from .prompts import messages_for
from .schemas import Block, Chunk, FileCoverage, Plan
from .security import exclusion, redact


def related_paths(path, text):
    parent = PurePosixPath(path).parent
    stem = PurePosixPath(path).stem
    candidates = [str(parent / f"test_{stem}.py"), f"tests/test_{stem}.py"]
    for module in re.findall(r"^from\s+(\.[\w.]+)\s+import\s", text, re.M):
        candidates.append(str(parent / (module.lstrip(".").replace(".", "/") + ".py")))
    for module in re.findall(r"(?:from\s+|require\()[\"'](\./[^\"']+)[\"']", text):
        candidate = str(parent / module)
        candidates.extend([candidate, candidate + ".js", candidate + ".ts"])
    return sorted(set(candidates) - {path})


def collect_related(source, revision, path, text, config, changed_paths):
    blocks = []
    for candidate in related_paths(path, text):
        if exclusion(candidate, config.exclude) or candidate in changed_paths:
            continue
        if ".." in PurePosixPath(candidate).parts:
            continue
        entry = source.tree_entry(revision, candidate)
        if not entry or entry[0] != "100644" or entry[1] != "blob":
            continue
        try:
            content = source.blob(entry[2], min(config.max_blob_bytes, 16384))
        except ValueError:
            continue
        lines, size = [], 0
        for line in text_lines(content)[:60]:
            if size + len(line.encode("utf-8")) > 800:
                break
            lines.append(redact(line))
            size += len(line.encode("utf-8"))
        if lines:
            blocks.append(Block(candidate, "RIGHT", revision, 1, lines))
        if len(blocks) == 2:
            break
    # Bounded caller discovery: at most 20 sibling source blobs / 16 KiB, no recursive scan.
    parent, stem = PurePosixPath(path).parent, PurePosixPath(path).stem
    scanned = 0
    pattern = re.compile(
        r"(?:from\s+\.*"
        + re.escape(stem)
        + r"\s+import|[\"']\./"
        + re.escape(stem)
        + r"(?:\.[jt]s)?[\"'])"
    )
    for name, mode, kind, oid in source.siblings(revision, str(parent))[:20]:
        if len(blocks) >= 2 or scanned >= 16384:
            break
        candidate = str(parent / name)
        if (
            mode != "100644"
            or kind != "blob"
            or candidate in changed_paths
            or exclusion(candidate, config.exclude)
            or PurePosixPath(name).suffix not in {".py", ".js", ".ts", ".tsx", ".jsx"}
            or any(block.path == candidate for block in blocks)
        ):
            continue
        try:
            content = source.blob(oid, min(config.max_blob_bytes, 16384 - scanned))
        except ValueError:
            continue
        scanned += len(content.encode("utf-8"))
        lines = text_lines(content)
        if pattern.search(content) and len(content.encode("utf-8")) <= 1000:
            blocks.append(Block(candidate, "RIGHT", revision, 1, [redact(line) for line in lines]))
    return blocks


def build_plan(source, base, head, config):
    started = time.monotonic()
    revisions = source.revisions(base, head)
    changes = source.changes(revisions)
    files, chunks, context_files = [], [], set()
    eligible = 0
    message_limit = min(
        config.chunk_tokens, config.context_window - config.output_tokens - schema_overhead(config)
    )
    changed_paths = {change.path for change in changes} | {change.old_path for change in changes}
    for change in changes:
        coverage = FileCoverage(change.path, change.old_path, change.status)
        files.append(coverage)
        reason = exclusion(change.path, config.exclude) or exclusion(
            change.old_path, config.exclude
        )
        if "160000" in (change.old_mode, change.new_mode):
            reason = "submodule_metadata_only"
        elif "120000" in (change.old_mode, change.new_mode):
            reason = "symlink_metadata_only"
        if reason:
            coverage.status, coverage.reason = "excluded", reason
            continue
        if time.monotonic() - started >= config.deadline:
            coverage.status, coverage.reason = "deferred", "run_deadline"
            continue
        try:
            old = source.blob(change.old_oid, config.max_blob_bytes)
            new = source.blob(change.new_oid, config.max_blob_bytes)
        except ValueError as exc:
            coverage.status, coverage.reason = "excluded", str(exc)
            continue
        hunks = source.hunks(change, old, new)
        if not hunks:
            coverage.status, coverage.reason = "excluded", "metadata_only"
            continue
        eligible += 1
        if eligible > config.max_files:
            coverage.status, coverage.reason = "deferred", "file_limit"
            continue
        texts = {"LEFT": text_lines(old), "RIGHT": text_lines(new)}
        related = collect_related(
            source, revisions["head"], change.path, new, config, changed_paths
        )

        def make_chunk(rows, label, extras):
            blocks = []
            changed = {
                "LEFT": {row.old_line for row in rows if row.kind == "-"},
                "RIGHT": {row.new_line for row in rows if row.kind == "+"},
            }
            for side, attr in (("LEFT", "old_line"), ("RIGHT", "new_line")):
                coords = [getattr(row, attr) for row in rows if getattr(row, attr)]
                if not coords:
                    continue
                start, end = max(1, min(coords) - 3), min(len(texts[side]), max(coords) + 3)
                path = change.old_path if side == "LEFT" else change.path
                revision = revisions["merge_base"] if side == "LEFT" else revisions["head"]
                blocks.append(Block(path, side, revision, start, texts[side][start - 1 : end]))
            prefix = hashlib.sha256(change.path.encode("utf-8", "surrogateescape")).hexdigest()[:20]
            return Chunk(f"{prefix}:{label}", change.path, blocks + extras, changed)

        def split(rows, label):
            if not any(row.kind in "+-" for row in rows):
                return
            chunk = make_chunk(rows, label, related)
            if estimate_tokens(messages_for(chunk, repair=True)) > message_limit:
                chunk = make_chunk(rows, label, [])
            if estimate_tokens(messages_for(chunk, repair=True)) > message_limit:
                if len(rows) > 1:
                    middle = len(rows) // 2
                    split(rows[:middle], label + "a")
                    split(rows[middle:], label + "b")
                else:
                    coverage.segments.append(
                        {
                            "id": chunk.id,
                            "status": "deferred",
                            "reason": "single_line_context_limit",
                        }
                    )
                return
            chunks.append(chunk)
            coverage.segments.append({"id": chunk.id, "status": "planned", "reason": ""})
            for block in chunk.blocks:
                if block.path not in {change.path, change.old_path}:
                    context_files.add(block.path)

        for index, rows in enumerate(hunks):
            split(rows, str(index))
    return Plan(revisions, files, chunks, sorted(context_files), started)
