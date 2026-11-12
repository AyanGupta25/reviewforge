# Contributing to ReviewForge

Use this repository's issue tracker and pull requests for ReviewForge changes.
Describe the observed behavior, expected behavior, and a minimal reproduction.
Remove credentials and private source from reports before sharing them.

## Development

Use Python 3.11-3.14. Create a virtual environment, install the project with
`python -m pip install -e .`, and install pytest and pytest-env for offline tests.

```text
python -m pytest -q
python -m build --wheel
```

Tests must use fake provider responses by default. Live evaluation requires
explicit credentials and may incur API charges. Preserve committed-snapshot
semantics, read-only target behavior, bounded requests, and accurate coverage.

See [architecture](docs/reviewforge/ARCHITECTURE.md) for integration boundaries.
Retain [LICENSE.txt](LICENSE.txt), third-party notices, and applicable source
notices when modifying or distributing reused code.
