"""Unit tests for RepoAuditMinion structured tools and OpenMinion config builder."""

from __future__ import annotations

import json
from pathlib import Path

from repo_audit_minion.agent import AuditRunConfig, build_openminion_config
from repo_audit_minion.tools import (
    audit_secrets_and_hygiene,
    check_release_readiness,
    scan_repo_structure,
)


def _call_tool(t, *args, **kwargs):
    if callable(t):
        return t(*args, **kwargs)
    if hasattr(t, "fn"):
        return t.fn(*args, **kwargs)
    if hasattr(t, "func"):
        return t.func(*args, **kwargs)
    raise TypeError(f"Unsupported tool wrapper: {type(t)}")


def test_scan_repo_structure(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    raw = _call_tool(scan_repo_structure, str(tmp_path))
    data = json.loads(raw)
    assert data["repo_name"] == tmp_path.name
    assert data["files_scanned"] == 2
    assert "README.md" in data["present_manifests"]


def test_audit_secrets_and_hygiene_detects_env_and_pattern(tmp_path: Path):
    (tmp_path / ".env").write_text("API_KEY=dummy\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("result = eval('1+1')\n", encoding="utf-8")
    raw = _call_tool(audit_secrets_and_hygiene, str(tmp_path))
    data = json.loads(raw)
    assert data["high_findings"] >= 1
    assert data["medium_findings"] >= 1


def test_check_release_readiness(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (tmp_path / "test_sample.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    raw = _call_tool(check_release_readiness, str(tmp_path))
    data = json.loads(raw)
    assert data["has_readme"] is True
    assert data["has_license"] is True
    assert data["test_file_count"] == 1
    assert data["readiness_score_100"] == 70


def test_build_openminion_config():
    cfg = build_openminion_config(
        AuditRunConfig(
            target_path=".",
            model="qwen2.5-coder:7b",
            base_url="http://127.0.0.1:11434/v1",
        )
    )
    d = cfg.to_dict()
    assert d["providers"]["openai"]["model"] == "qwen2.5-coder:7b"
    assert d["providers"]["openai"]["base_url"] == "http://127.0.0.1:11434/v1"
