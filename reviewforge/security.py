"""Best-effort secret filtering and output control-character sanitization."""

import fnmatch
import os
import re
from pathlib import PurePosixPath

ASSIGNMENT = re.compile(
    r"(?i)([\w-]*(?:api[_-]?key|password|passwd|secret|(?:access[_-]?|auth[_-]?)?token)"
    r"[\w-]*[\"']?\s*[:=]\s*[\"']?)([^\s\"',;}]+)"
)
TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|gsk_[A-Za-z0-9]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b"
)
PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S
)
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|$))")


def redact(text):
    text = PRIVATE_KEY.sub("[REDACTED PRIVATE KEY]", str(text))
    text = TOKEN.sub("[REDACTED]", text)
    text = ASSIGNMENT.sub(r"\1[REDACTED]", text)
    for name, value in os.environ.items():
        if any(part in name.upper() for part in ("KEY", "TOKEN", "PASSWORD", "SECRET")):
            if len(value) >= 8:
                text = text.replace(value, "[REDACTED]")
    return text


def safe_text(text):
    text = ANSI.sub("", redact(text))
    text = "".join(f"\\u{ord(ch):04x}" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)
    return "".join(
        ch if ch in "\n\t" or (ord(ch) >= 32 and not 0x7F <= ord(ch) <= 0x9F) else ""
        for ch in text
        if not 0x202A <= ord(ch) <= 0x202E and not 0x2066 <= ord(ch) <= 0x2069
    )


def exclusion(path, patterns=()):
    parts = PurePosixPath(path).parts
    name = parts[-1].lower() if parts else ""
    if any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns):
        return "configured_exclusion"
    if any(part.lower() in {".git", "node_modules", "vendor", "dist", "build"} for part in parts):
        return "metadata_or_generated_directory"
    if (
        (name.startswith(".env") and name not in {".env.example", ".env.sample", ".env.template"})
        or name in {"credentials", "credentials.json", "id_rsa", "id_ed25519", ".npmrc", ".pypirc"}
        or name.endswith((".pem", ".key", ".p12", ".pfx", ".keystore"))
        or any(part.lower() in {".aws", ".ssh"} for part in parts)
    ):
        return "sensitive_file"
    if name.endswith((".lock", ".min.js", ".min.css", ".map")) or name in {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
    }:
        return "generated_or_lockfile"
    return ""
