# Repository cleanup

The tracked project is intentionally limited to runtime code, scripts, tests, workflows, configuration, documentation, synthetic examples, and required notices.

## Local-only material

- `.local-archive/historical-plans/`: superseded transformation plan and pre-upload implementation-status snapshot, preserved rather than destroyed.
- `.upstream/` and `.github/legacy/`: existing ignored legacy archives.
- `.venv/`: local environment, prepared demo, real review reports, and task diagnostics.
- `build/`, `dist/`, `*.egg-info/`, pytest/cache folders: ignored generated development artifacts.
- `.env.local`, `.env`, `.vercel/`, and `node_modules/`: ignored secrets, deployment state, and installed frontend dependencies.

Synthetic `web/public/demo.json` is intentionally public and marked `demonstration: true`. Real reports remain in private storage; do not copy them into the public directory.

The old tracked transformation plan is removed in the new change. Its earlier version remains in Git history and in the local archive. No shared commits are reverted wholesale and no remote history is force-rewritten. This avoids discarding working project code alongside documentation cleanup.

The two existing commits were dated on 9 December 2026 and did not require a future-date correction when inspected. New work keeps its actual timestamps. Fabricated month-long activity is not created.

Keep `LICENSE.txt`, `UPSTREAM_NOTICES.md`, and applicable source notices. Reused code and dependency licenses remain applicable after renaming or redesigning an application.
