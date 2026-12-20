# Agent notes

Project rules for working with shop sites live in [`CLAUDE.md`](CLAUDE.md).
The normative contracts live in OpenSpec: read [`openspec/config.yaml`](openspec/config.yaml),
the relevant `openspec/specs/`, and any active `openspec/changes/<id>/` before changing behavior.

- Planned work goes through OpenSpec changes (`proposal → specs → design → tasks → review → archive`).
- Do not edit `openspec/specs/` outside a change; archive only after review and `openspec validate --all --strict`.
- Tests are offline: `.venv/bin/python -B -m unittest`. Never call live shops from tests.
- Publish changes only through Forge Gateway (`forge_propose`/`forge_lease_request` or `tools/mcp-save.py`); never run `git push`. GitHub is canonical; `origin` is the fork, `upstream` stays read-only.
