from dataclasses import asdict, dataclass, field

SEVERITIES = ("critical", "high", "medium", "low")
CATEGORIES = ("correctness", "security", "performance", "compatibility", "data_integrity")
SEVERITY_RUBRIC = {
    "critical": "Credible widespread compromise, irreversible data loss, or total outage.",
    "high": "A common supported operation fails or a concrete serious security flaw is introduced.",
    "medium": "A supported edge case produces incorrect behavior with meaningful impact.",
    "low": "A narrow but concrete defect with limited impact; never a style preference.",
}


@dataclass
class Change:
    path: str
    old_path: str
    status: str
    old_mode: str
    new_mode: str
    old_oid: str
    new_oid: str


@dataclass
class Block:
    path: str
    side: str
    revision: str
    start_line: int
    lines: list

    @property
    def end_line(self):
        return self.start_line + len(self.lines) - 1


@dataclass
class Chunk:
    id: str
    path: str
    blocks: list
    changed: dict

    def envelope(self):
        return {
            "segment": self.id,
            "changed_lines": {side: sorted(lines) for side, lines in self.changed.items()},
            "blocks": [asdict(block) for block in self.blocks],
        }


@dataclass
class FileCoverage:
    path: str
    old_path: str
    change: str
    status: str = "planned"
    reason: str = ""
    segments: list = field(default_factory=list)


@dataclass
class Plan:
    revisions: dict
    files: list
    chunks: list
    context_files: list
    started: float = 0.0

    def public(self):
        return {
            "status": "dry_run",
            "revisions": self.revisions,
            "coverage": {
                "files": [asdict(item) for item in self.files],
                "context_only_files": self.context_files,
            },
            "planned_segments": len(self.chunks),
            "note": "Plan only; no provider calls. Uncommitted changes are ignored.",
        }
