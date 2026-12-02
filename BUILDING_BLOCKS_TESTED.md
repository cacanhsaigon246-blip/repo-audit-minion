# Building Blocks Tested — OpenMinion `0.1.24`

This document records the exact OpenMinion `0.1.24` Python SDK components exercised by **RepoAuditMinion** on Linux (`Python 3.12.3`, local Ollama `qwen2.5-coder:7b` on an RTX 3060 12GB GPU, OpenAI-compatible `/v1` endpoint).

| OpenMinion Component | How RepoAuditMinion Used It | Status | Notes |
|---|---|---|---|
| `OpenMinionConfig` (`from_dict` / `to_dict`) | Programmatically configured OpenAI-compatible local provider (`http://127.0.0.1:11434/v1`), model, temperature, `tool_call_strategy="hybrid"`, `default_agent`, and `agents` catalog | Worked (with gotcha) | Requires explicitly populating `agents` and `default_channel` when not using `openminion setup`. |
| `APIRuntime.from_config(...)` | Bootstrapped an isolated runtime with explicit `home_root` and `data_root` directories (zero mutation of user `~/.openminion`) | Worked | Clean isolation; automatically runs SQLite storage & memory migrations (v1..v10). |
| `@tool` decorator (`openminion.tools`) | Registered 3 idempotent, read-only audit tools (`scan_repo_structure`, `audit_secrets_and_hygiene`, `check_release_readiness`) with tags | Worked smoothly | Clean Pythonic decorator API; metadata (`idempotent=True`, `tags=(...)`) attaches without boilerplate. |
| `Agent` (`Agent.run`) | Executed structured multi-tool repository audit + second follow-up turn using the same `session_id` | Worked | Tool calling with `hybrid` strategy worked against local 7B Ollama model; durable session carried context to turn 2. |
| SQLite Durable Sessions & Memory Migrations | Persisted session turns under explicit `data_root` via Alembic + memory schema migrations | Worked | Migrations 1–10 ran cleanly in < 0.2s on a fresh state directory. |
| `runtime.runtime_posture()` & `runtime.capability_report()` | Collected runtime diagnostics at the end of each audit run (`--json`) | Worked | Very helpful for programmatic inspection and debugging in CI/CD or headless agents. |
| `ProviderError` / `TurnTimeoutError` | Caught explicitly in `run_repo_audit()` for structured CLI error reporting | Worked | Clean public exports from top-level `openminion` package. |
| Built-in Tool Bootstrap (`106` tools) | Automatically discovered on runtime startup | Worked (heavy) | Bootstrapping all 106 built-in tools adds startup log noise when an SDK consumer only needs 3 custom tools. |
