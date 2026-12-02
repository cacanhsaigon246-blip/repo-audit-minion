# RepoAuditMinion

**Local-first repository security, release-readiness, and runtime diagnostics agent built on the OpenMinion `0.1` Python SDK.**

Built for **Cortensor Hackathon #5** to exercise OpenMinion's real Python SDK (`OpenMinionConfig`, `APIRuntime`, `Agent`, `@tool`, durable SQLite sessions, and runtime posture/capability diagnostics) with zero cloud lock-in — works out of the box with local **Ollama** or any **Cortensor Portal / OpenAI-compatible** endpoint.

## What It Does

Given any local repository path, `repo-audit-minion` runs a repeatable, inspectable OpenMinion agent workflow using three structured read-only `@tool` definitions:

1. **`scan_repo_structure`** — inspects directory layout, file counts by extension, and manifest files (`README.md`, `LICENSE`, `pyproject.toml`, `package.json`, `Dockerfile`, etc.).
2. **`audit_secrets_and_hygiene`** — scans source files for hardcoded secret patterns, committed `.env` files, and risky execution calls (`eval()`, `exec()`, `subprocess(..., shell=True)`), reporting file/line counts without leaking raw secrets.
3. **`check_release_readiness`** — computes a deterministic `0–100` readiness score from documentation, license, test suite presence, CI workflows, and git cleanliness.

The agent synthesizes all real tool outputs into a grounded Markdown audit report and supports multi-turn follow-up queries over the same durable OpenMinion `session_id`.

## Architecture

```text
CLI (repo-audit-minion --target .)
  └── OpenMinionConfig (OpenAI-compatible: Local Ollama or Cortensor Portal)
        └── APIRuntime.from_config (isolated home_root + data_root + SQLite sessions)
              └── Agent ("repo-audit-minion", durable session_id)
                    ├── @tool scan_repo_structure
                    ├── @tool audit_secrets_and_hygiene
                    └── @tool check_release_readiness
                          └── Grounded Markdown Audit Report + Runtime Diagnostics (--json)
```

## Quick Start

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e . pytest
```

### 2. Run Unit Tests

```bash
pytest -v
```

### 3. Run Live with Local Ollama (or Cortensor Portal)

```bash
# Default: local Ollama OpenAI-compatible endpoint (http://127.0.0.1:11434/v1)
repo-audit-minion \
  --target . \
  --model qwen2.5-coder:7b \
  --session demo-session-01 \
  --follow-up "List only the top 2 highest-priority release actions."
```

To point at **Cortensor Portal** or any OpenAI-compatible hosted endpoint, set the environment variables `OPENMINION_BASE_URL`, `OPENMINION_MODEL`, and your provider credential variable (`OPENMINION_API_KEY`) before running:

```bash
repo-audit-minion --target /path/to/repo --json
```

## Hackathon Submission Docs

- **Building Blocks Tested:** [BUILDING_BLOCKS_TESTED.md](BUILDING_BLOCKS_TESTED.md)
- **What We Learned (Actionable SDK Feedback):** [WHAT_WE_LEARNED.md](WHAT_WE_LEARNED.md)
- **Live Model-Backed Run Artifact:** [examples/live_run_output.json](examples/live_run_output.json)

## License

MIT
