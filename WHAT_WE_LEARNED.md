# What We Learned — Actionable Feedback for OpenMinion `0.1.24`

While building and running **RepoAuditMinion** purely through the Python SDK (`openminion==0.1.24`), we encountered four concrete, reproducible friction points. Each one has a clear path to make the SDK much smoother for builders:

## 1. `OpenMinionConfig()` defaults fail `APIRuntime.from_config()` out of the box
- **Repro:**
  ```python
  from pathlib import Path
  from openminion import OpenMinionConfig, APIRuntime
  cfg = OpenMinionConfig()
  APIRuntime.from_config(config=cfg, home_root=Path("/tmp/h"), data_root=Path("/tmp/d"))
  ```
- **Actual behavior:** Raises `ConfigValidationError: OpenMinionConfig.agents is empty; no default agent is available. Post-CSC configs must populate the 'agents' catalog.`
- **Why it matters:** Python SDK users who construct `OpenMinionConfig()` programmatically (without first running the CLI `openminion setup`) hit an immediate crash.
- **Suggested fix:** Provide a helper like `OpenMinionConfig.minimal_local(model=..., base_url=...)` or auto-seed a `"default"` agent profile when `agents` is empty in `APIRuntime.from_config()`.

## 2. `inbound authenticity denied (reason=invalid_channel, mode=warn)` raises `RuntimeError` even in `warn` mode
- **Repro:** Populate `agents["my-agent"]` in `OpenMinionConfig` without explicitly setting `default_channel`, then call `Agent(...).run(...)`.
- **Actual behavior:** `openminion/services/gateway/security.py:132` raises:
  `RuntimeError: inbound authenticity denied (reason=invalid_channel, mode=warn)`
- **Why it matters:** Two surprises in one:
  1. `AgentProfileConfig.default_channel` defaults to `""`, which is treated as invalid by the gateway.
  2. Even though the message reports `mode=warn`, it still raises a hard `RuntimeError` instead of warning or defaulting to `"api"`/`"cli"` for in-process SDK calls.
- **Suggested fix:** Default `default_channel` to `"api"` (or `"cli"`) for in-process `Agent.run()`, and ensure `mode=warn` logs a warning instead of raising.

## 3. `APIRuntime.from_config()` requires keyword-only `config=`
- **Actual behavior:** Calling `APIRuntime.from_config(cfg, home_root=..., data_root=...)` raises `TypeError: takes 1 positional argument but 2 positional arguments were given`.
- **Suggested fix:** Allow `config` as a positional-or-keyword parameter (`def from_config(cls, config: OpenMinionConfig, *, home_root: Path, data_root: Path, ...)`), matching standard Python `from_*` constructors.

## 4. Startup log verbosity when embedding OpenMinion as a library
- **Actual behavior:** Bootstrapping `APIRuntime.from_config()` emits ~60 `INFO` log lines (`openminion.modules.tool.bootstrap`, `alembic.runtime.migration`, `openminion.storage`) directly to stderr/root logging, even when an application only wants clean JSON or Markdown CLI output.
- **Suggested fix:** Support a `quiet=True` or `minimal_tools=True` option on `APIRuntime.from_config()` so SDK consumers building lightweight single-purpose agents don't pay the registration/logging overhead of all 106 built-in tools.

## 5. `tool_call_strategy="hybrid"` leaks internal BrainRunner JSON on local 7B models
- **Repro:** Run `Agent.run(...)` with `qwen2.5-coder:7b` via Ollama (`/v1/chat/completions`) and `tool_call_strategy="hybrid"`.
- **Actual behavior:** `BrainRunner` returns `run_state="completed"` with `tool_calls=0`, emitting internal envelope JSON (`{"name": "start", ...}` / `{"name": "respond", "arguments": {...}}`) directly inside `result.text`.
- **Workaround used in RepoAuditMinion:** Switch to `tool_call_strategy="native"` and pair registered `@tool` definitions with deterministic ground-truth preflight telemetry so even small local 7B models produce 100% factual reports with zero hallucinated counts.
- **Suggested fix:** Add a parser fallback in `BrainRunner` that strips/unwraps internal `respond` envelopes before returning `AgentRunResult.text`, and surface a clear warning when a local OpenAI-compatible backend does not invoke registered tools.

