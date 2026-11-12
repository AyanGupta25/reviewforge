import html
import json
import os
import tempfile
from pathlib import Path

from .schemas import SEVERITIES
from .security import safe_text


def sanitize(value):
    if isinstance(value, str):
        return safe_text(value)
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, dict):
        return {key: sanitize(item) for key, item in value.items()}
    return value


def markdown_text(value):
    text = html.escape(safe_text(value), quote=True)
    for character in "\\`*_{}[]()#+-.!|":
        text = text.replace(character, "\\" + character)
    return text.replace("\n", " ").replace("\r", " ")


def render(report, format="terminal"):
    report = sanitize(report)
    if format == "json":
        return json.dumps(report, indent=2, ensure_ascii=True) + "\n"
    md = format == "markdown"
    text = markdown_text if md else lambda value: str(value).replace("\n", " ")
    lines = [
        "# ReviewForge" if md else "ReviewForge",
        "",
        text(report.get("summary", report["status"])),
    ]
    lines += ["", "Revisions: " + text(json.dumps(report.get("revisions", {})))]
    for item in report.get("findings", []):
        location = f"{item['path']}:{item['start_line']}-{item['end_line']} ({item['side']})"
        lines += [
            "",
            ("## " if md else "") + text(f"[{item['severity']}] {item['title']}"),
            text(location),
            "",
            text(item["body"]),
            "Trigger: " + text(item["trigger"]),
            "Impact: " + text(item["impact"]),
            "Suggestion: " + text(item["suggestion"]),
        ]
    lines += ["", "## Coverage" if md else "Coverage"]
    for file in report.get("coverage", {}).get("files", []):
        lines.append(text(f"{file['path']}: {file['status']} {file['reason']}".rstrip()))
        for segment in file["segments"]:
            lines.append(
                text(f"  {segment['id']}: {segment['status']} {segment['reason']}".rstrip())
            )
    for path in report.get("coverage", {}).get("context_only_files", []):
        lines.append("Context only: " + text(path))
    for warning in report.get("warnings", []):
        lines += ["", "Warning: " + text(warning)]
    for error in report.get("errors", []):
        lines += ["", "Error: " + text(error)]
    if "usage" in report:
        usage = report["usage"]
        # Render trusted numeric metrics separately from credential-like assignments.
        lines += ["", "Usage:"]
        labels = {
            "model": "Model",
            "attempts": "Attempts",
            "estimated_input_tokens": "Estimated input count",
            "actual_input_tokens": "Actual input count",
            "actual_output_tokens": "Actual output count",
            "duration_seconds": "Duration in seconds",
            "output_modes": "Output modes",
        }
        for key, label in labels.items():
            lines.append(text(f"{label}: {usage.get(key)}"))
    if report["status"] == "dry_run":
        lines += ["", text(report["note"])]
    return "\n".join(lines) + "\n"


def exit_code(report, threshold):
    if report["status"] == "failed":
        return 2
    if report["status"] == "partial":
        return 3
    if threshold != "none" and any(
        SEVERITIES.index(item["severity"]) <= SEVERITIES.index(threshold)
        for item in report.get("findings", [])
    ):
        return 1
    return 0


def check_output(path, source=None, overwrite=False):
    destination = Path(path).absolute()
    if destination.is_symlink() or any(parent.is_symlink() for parent in destination.parents):
        raise ValueError("Report output must not traverse symlinks")
    if source:
        for metadata in (source.git_dir, source.common_dir):
            if destination.resolve() == metadata or metadata in destination.resolve().parents:
                raise ValueError("Report output must not overwrite Git metadata")
        try:
            destination.resolve().relative_to(source.root)
        except ValueError:
            pass
        else:
            if ".git" in destination.relative_to(source.root).parts:
                raise ValueError("Report output must not overwrite Git metadata")
            if source.is_tracked(destination):
                raise ValueError("Refusing to overwrite a tracked target file")
    if destination.exists() and not overwrite:
        raise ValueError("Report exists; use --overwrite explicitly")
    if not destination.parent.is_dir():
        raise ValueError("Report parent directory does not exist")
    return destination


def write_output(path, content, source=None, overwrite=False):
    destination = check_output(path, source, overwrite)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False, prefix=".reviewforge-"
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        if overwrite:
            os.replace(temporary, destination)
        else:
            # Hard-link creation is atomic and refuses an output created after the existence check.
            os.link(temporary, destination)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
