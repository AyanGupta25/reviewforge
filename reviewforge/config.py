"""Trusted JSON configuration; never discover settings in the review target."""

import json
import math
import os
from dataclasses import dataclass, fields
from pathlib import Path


@dataclass
class Config:
    model: str = ""
    exclude: tuple = ()
    max_files: int = 50
    max_blob_bytes: int = 262144
    max_input_tokens: int = 60000
    chunk_tokens: int = 8000
    output_tokens: int = 2000
    context_window: int = 16384
    max_requests: int = 20
    max_findings: int = 20
    timeout: float = 60.0
    deadline: float = 600.0
    fail_on: str = "none"
    structured_output: str = "auto"
    verify_findings: bool = False

    def validate(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name in {"model", "fail_on", "structured_output"}:
                if not isinstance(value, str):
                    raise ValueError(f"{field.name} must be a string")
            elif field.name == "verify_findings":
                if type(value) is not bool:
                    raise ValueError("verify_findings must be a boolean")
            elif field.name == "exclude":
                if not isinstance(value, (list, tuple)) or not all(
                    isinstance(item, str) for item in value
                ):
                    raise ValueError("exclude must be a list of glob strings")
            elif (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
                or (field.name not in {"timeout", "deadline"} and not isinstance(value, int))
            ):
                raise ValueError(f"{field.name} must be a positive finite number")
        if self.fail_on not in {"none", "critical", "high", "medium", "low"}:
            raise ValueError("Invalid fail_on threshold")
        if self.structured_output not in {"auto", "required", "off"}:
            raise ValueError("structured_output must be auto, required, or off")
        if self.chunk_tokens < 2048 or self.output_tokens < 128:
            raise ValueError("chunk_tokens must be >= 2048 and output_tokens >= 128")
        if self.context_window < self.chunk_tokens + self.output_tokens:
            raise ValueError("context_window must reserve space for chunk and output tokens")
        return self


def load_config(overrides, filename=None):
    root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = Path(filename) if filename else root / "reviewforge" / "config.json"
    values = {}
    if filename or path.exists():
        if path.stat().st_size > 65536:
            raise ValueError("Configuration exceeds 64 KiB")
        values = json.loads(path.read_text(encoding="utf-8"))
        allowed = {field.name for field in fields(Config)}
        if not isinstance(values, dict) or set(values) - allowed:
            raise ValueError("Configuration must be an object containing known settings only")
    values.update({key: value for key, value in overrides.items() if value is not None})
    return Config(**values).validate()
