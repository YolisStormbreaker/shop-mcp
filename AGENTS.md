# Agent notes

Project rules for working with shop sites live in [`CLAUDE.md`](CLAUDE.md).
The normative contracts live in OpenSpec: read [`openspec/config.yaml`](openspec/config.yaml),
the relevant `openspec/specs/`, and any active `openspec/changes/<id>/` before changing behavior.

- Planned work goes through OpenSpec changes (`proposal → specs → design → tasks → review → archive`).
- Do not edit `openspec/specs/` outside a change; archive only after review and `openspec validate --all --strict`.
- Tests are offline: `.venv/bin/python -B -m unittest`. Never call live shops from tests.
- Push only to the fork (`origin`); never run `git push` directly — use `tools/mcp-save.py` or the GitHub MCP.
