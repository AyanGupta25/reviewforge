"""Read-only, snapshot-based pull request review."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("reviewforge")
except PackageNotFoundError:
    __version__ = "0.1.0"

__author__ = "Ayan Gupta"
SCHEMA_VERSION = "1.1"
PROMPT_VERSION = "1.1"
