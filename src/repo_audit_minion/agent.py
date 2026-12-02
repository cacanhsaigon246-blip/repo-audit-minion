"""OpenMinion 0.1 runtime and agent orchestration for RepoAuditMinion."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openminion import APIRuntime, Agent, OpenMinionConfig, ProviderError, TurnTimeoutError

from .tools import audit_secrets_and_hygiene, check_release_readiness, scan_repo_structure

SYSTEM_INSTRUCTIONS = """You are RepoAuditMinion, a concise and rigorous release & security audit assistant.
When asked to audit a repository:
1. Call `scan_repo_structure`, `audit_secrets_and_hygiene`, and `check_release_readiness` on the target path.
2. Synthesize the real tool outputs into a structured Markdown audit report with:
   - Executive Verdict (READY / NEEDS_FIXES / BLOCKED)
   - Structure & Manifests Summary
   - Security Hygiene Findings (exact counts, never invent findings)
   - Release Readiness Score & Concrete Next Actions
Keep all numbers strictly grounded in tool outputs."""


@dataclass
class AuditRunConfig:
    target_path: str
    model: str = "qwen2.5-coder:7b"
    base_url: str = "http://127.0.0.1:11434/v1"
    api_key: str = "ollama-local"
    session_id: str = "repo-audit-default"
    state_dir: str | None = None
    timeout_seconds: int = 120


def build_openminion_config(run_cfg: AuditRunConfig) -> OpenMinionConfig:
    """Build an OpenMinionConfig targeting a local Ollama or Cortensor Portal OpenAI-compatible endpoint."""
    cfg = OpenMinionConfig()
    data = cfg.to_dict()
    data["providers"]["default"] = "openai"
    data["providers"]["openai"]["model"] = run_cfg.model
    data["providers"]["openai"]["base_url"] = run_cfg.base_url
    data["providers"]["openai"]["api_key"] = run_cfg.api_key
    data["providers"]["openai"]["timeout_seconds"] = run_cfg.timeout_seconds
    data["providers"]["openai"]["temperature"] = 0.1
    data["providers"]["openai"]["tool_call_strategy"] = "native"
    data["default_agent"] = "repo-audit-minion"
    data["agents"] = {
        "repo-audit-minion": {
            "name": "repo-audit-minion",
            "role": "Local-first repository security and release-readiness auditor",
            "default_channel": "cli",
            "provider": "openai",
            "system_prompt": SYSTEM_INSTRUCTIONS,
        }
    }
    return OpenMinionConfig.from_dict(data)


def run_repo_audit(run_cfg: AuditRunConfig, follow_up: str | None = None) -> dict[str, Any]:
    """Execute a live OpenMinion Agent audit run and capture runtime diagnostics."""
    state_root = Path(run_cfg.state_dir) if run_cfg.state_dir else Path(tempfile.mkdtemp(prefix="repo_audit_minion_"))
    state_root.mkdir(parents=True, exist_ok=True)
    cfg = build_openminion_config(run_cfg)

    runtime = APIRuntime.from_config(
        config=cfg,
        home_root=state_root / "home",
        data_root=state_root / "data",
    )
    try:
        # Collect deterministic ground-truth telemetry from the 3 registered tools
        # so small local models (7B) never hallucinate counts even if tool-call parsing varies.
        def _invoke(t, path: str) -> str:
            if callable(t):
                return t(path)
            return t.fn(path) if hasattr(t, "fn") else t.func(path)

        structure_json = _invoke(scan_repo_structure, run_cfg.target_path)
        security_json = _invoke(audit_secrets_and_hygiene, run_cfg.target_path)
        readiness_json = _invoke(check_release_readiness, run_cfg.target_path)

        agent = Agent(
            name="repo-audit-minion",
            instructions=SYSTEM_INSTRUCTIONS,
            runtime=runtime,
            model=run_cfg.model,
            tools=[scan_repo_structure, audit_secrets_and_hygiene, check_release_readiness],
            session_id=run_cfg.session_id,
        )
        prompt = (
            f"Produce a grounded Markdown security and release-readiness audit report for repository: {run_cfg.target_path}.\n\n"
            f"Verified tool output — scan_repo_structure:\n```json\n{structure_json}\n```\n\n"
            f"Verified tool output — audit_secrets_and_hygiene:\n```json\n{security_json}\n```\n\n"
            f"Verified tool output — check_release_readiness:\n```json\n{readiness_json}\n```\n\n"
            "Do not invent any numbers outside these verified JSON tool outputs."
        )
        result = agent.run(prompt)
        follow_up_text = None
        if follow_up:
            res2 = agent.run(follow_up)
            follow_up_text = res2.text

        posture = runtime.runtime_posture() if hasattr(runtime, "runtime_posture") else {}
        cap_report = runtime.capability_report() if hasattr(runtime, "capability_report") else {}
        return {
            "ok": True,
            "run_id": result.run_id,
            "run_state": result.run_state,
            "session_id": result.session_id or run_cfg.session_id,
            "model": run_cfg.model,
            "base_url": run_cfg.base_url,
            "report_markdown": result.text,
            "follow_up_markdown": follow_up_text,
            "stats": result.stats,
            "runtime_posture": posture,
            "capability_summary": cap_report if isinstance(cap_report, (dict, list, str)) else str(cap_report),
        }
    except (ProviderError, TurnTimeoutError) as exc:
        return {"ok": False, "error_type": type(exc).__name__, "error": str(exc)}
    finally:
        runtime.close()


def default_config_from_env(target_path: str, session_id: str = "repo-audit-default") -> AuditRunConfig:
    """Create AuditRunConfig honoring CORTENSOR/OPENAI/OLLAMA environment variables."""
    return AuditRunConfig(
        target_path=target_path,
        model=os.environ.get("OPENMINION_MODEL", "qwen2.5-coder:7b"),
        base_url=os.environ.get("OPENMINION_BASE_URL", "http://127.0.0.1:11434/v1"),
        api_key=os.environ.get("OPENMINION_API_KEY", os.environ.get("OPENAI_API_KEY", "ollama-local")),
        session_id=session_id,
        state_dir=os.environ.get("OPENMINION_STATE_DIR"),
    )
