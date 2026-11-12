"""Generate and parse text hunks from immutable, UTF-8 Git blobs."""

import difflib
import re
from dataclasses import dataclass

HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class Row:
    kind: str
    old_line: int | None
    new_line: int | None


def parse_hunks(patch):
    hunks, rows = [], None
    old = new = 0
    for line in patch.split("\n"):
        header = HEADER.match(line)
        if header:
            if rows is not None:
                hunks.append(rows)
            rows = []
            old, new = int(header[1]), int(header[3])
        elif rows is not None and line and line[0] in " +-":
            kind = line[0]
            rows.append(Row(kind, old if kind != "+" else None, new if kind != "-" else None))
            old += kind != "+"
            new += kind != "-"
    if rows is not None:
        hunks.append(rows)
    return hunks


def text_lines(text):
    # Git's line separator is LF; Python splitlines would split Unicode separators as well.
    return text.split("\n")[:-1] if text.endswith("\n") else (text.split("\n") if text else [])


def diff_hunks(old, new):
    before, after = text_lines(old), text_lines(new)
    # Preserve CR and final-newline differences while keeping line numbers accurate.
    # SequenceMatcher directly avoids any filename or hunk text interpretation.
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=True)
    hunks = []
    for group in matcher.get_grouped_opcodes(3):
        rows = []
        for kind, a, b, c, d in group:
            if kind == "equal":
                rows.extend(Row(" ", a + i + 1, c + i + 1) for i in range(b - a))
            else:
                if kind in {"delete", "replace"}:
                    rows.extend(Row("-", i + 1, None) for i in range(a, b))
                if kind in {"insert", "replace"}:
                    rows.extend(Row("+", None, i + 1) for i in range(c, d))
        hunks.append(rows)
    if not hunks and old.endswith("\n") != new.endswith("\n"):
        # A final newline-only change still has a real changed line on each nonempty side.
        hunks = [[Row("-", len(before), None), Row("+", None, len(after))]]
    return hunks
