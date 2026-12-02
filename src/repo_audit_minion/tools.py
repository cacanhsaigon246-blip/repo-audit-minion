"""Structured OpenMinion tools for read-only repository auditing."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from openminion import tool

IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI/Stripe-like secret key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("GitHub personal token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Hardcoded password assignment", re.compile(r"(?i)\b(?:password|passwd|api_secret)\s*=\s*['\"][^'\"]{6,}['\"]")),
]

RISKY_CODE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("subprocess with shell=True", re.compile(r"subprocess\.[a-zA-Z_]+\([^)]*shell\s*=\s*True")),
    ("dynamic eval()", re.compile(r"\beval\s*\(")),
    ("dynamic exec()", re.compile(r"\bexec\s*\(")),
]


def _resolve_repo(target_path: str) -> Path:
    path = Path(target_path).expanduser().resolve()
    if not path.exists() or not path.is_dir():
        raise ValueError(f"Target directory does not exist: {target_path}")
    return path


def _iter_files(root: Path, max_files: int = 300) -> list[Path]:
    collected: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in sorted(dirnames) if d not in IGNORED_DIRS]
        for fname in sorted(filenames):
            collected.append(Path(dirpath) / fname)
            if len(collected) >= max_files:
                return collected
    return collected


@tool(
    name="scan_repo_structure",
    description="Inspect a local repository directory: file counts by extension, key manifest files, and top-level layout.",
    idempotent=True,
    tags=("audit", "readonly", "structure"),
)
def scan_repo_structure(target_path: str) -> str:
    """Return a JSON summary of repository structure and manifest files."""
    root = _resolve_repo(target_path)
    files = _iter_files(root)
    ext_counts = Counter(f.suffix.lower() or "(no-ext)" for f in files)
    top_level = sorted(p.name for p in root.iterdir() if p.name not in IGNORED_DIRS)

    manifests = [
        name
        for name in (
            "README.md",
            "LICENSE",
            "pyproject.toml",
            "requirements.txt",
            "package.json",
            "Cargo.toml",
            "Dockerfile",
            ".gitignore",
        )
        if (root / name).exists()
    ]
    payload: dict[str, Any] = {
        "repo_name": root.name,
        "files_scanned": len(files),
        "top_level_entries": top_level[:25],
        "present_manifests": manifests,
        "top_extensions": ext_counts.most_common(8),
    }
    return json.dumps(payload, indent=2)


@tool(
    name="audit_secrets_and_hygiene",
    description="Scan source files in a local repository for hardcoded secrets, committed .env files, and risky execution patterns.",
    idempotent=True,
    tags=("audit", "readonly", "security"),
)
def audit_secrets_and_hygiene(target_path: str) -> str:
    """Return a JSON security hygiene report without leaking raw secret values."""
    root = _resolve_repo(target_path)
    files = _iter_files(root)
    findings: list[dict[str, Any]] = []

    for fpath in files:
        rel = str(fpath.relative_to(root))
        if fpath.name == ".env" or fpath.name.startswith(".env.") and not fpath.name.endswith(".example"):
            findings.append({"severity": "HIGH", "kind": "Committed env file", "file": rel, "line": 0})
            continue
        if fpath.suffix.lower() not in {".py", ".js", ".ts", ".tsx", ".sh", ".json", ".yaml", ".yml", ".toml", ".md"}:
            continue
        if fpath.stat().st_size > 200_000:
            continue
        try:
            lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for idx, line in enumerate(lines, 1):
            for label, pat in SECRET_PATTERNS:
                if pat.search(line):
                    findings.append({"severity": "HIGH", "kind": label, "file": rel, "line": idx})
            if fpath.suffix.lower() in {".py", ".js", ".ts"} and not rel.startswith("tests/"):
                for label, pat in RISKY_CODE_PATTERNS:
                    if pat.search(line):
                        findings.append({"severity": "MEDIUM", "kind": label, "file": rel, "line": idx})

    payload = {
        "repo_name": root.name,
        "files_audited": len(files),
        "high_findings": sum(1 for f in findings if f["severity"] == "HIGH"),
        "medium_findings": sum(1 for f in findings if f["severity"] == "MEDIUM"),
        "findings": findings[:25],
    }
    return json.dumps(payload, indent=2)


@tool(
    name="check_release_readiness",
    description="Check git cleanliness, test suite presence, CI workflows, and documentation readiness for a release.",
    idempotent=True,
    tags=("audit", "readonly", "release"),
)
def check_release_readiness(target_path: str) -> str:
    """Return a JSON release-readiness checklist for the repository."""
    root = _resolve_repo(target_path)
    files = _iter_files(root)
    rel_paths = [str(f.relative_to(root)) for f in files]

    test_files = [p for p in rel_paths if "test" in p.lower() and p.endswith((".py", ".js", ".ts"))]
    ci_files = [p for p in rel_paths if p.startswith(".github/workflows/")]
    has_readme = (root / "README.md").exists()
    has_license = (root / "LICENSE").exists() or (root / "LICENSE.md").exists()

    git_status = "not_a_git_repo"
    recent_commits: list[str] = []
    if (root / ".git").exists():
        st = subprocess.run(["git", "-C", str(root), "status", "--short"], capture_output=True, text=True, timeout=5)
        git_status = "clean" if st.returncode == 0 and not st.stdout.strip() else "dirty"
        lg = subprocess.run(
            ["git", "-C", str(root), "log", "-n", "3", "--oneline"], capture_output=True, text=True, timeout=5
        )
        if lg.returncode == 0:
            recent_commits = [ln.strip() for ln in lg.stdout.splitlines() if ln.strip()]

    score = sum([
        25 if has_readme else 0,
        20 if has_license else 0,
        25 if len(test_files) > 0 else 0,
        15 if len(ci_files) > 0 else 0,
        15 if git_status == "clean" else 0,
    ])
    payload = {
        "repo_name": root.name,
        "readiness_score_100": score,
        "has_readme": has_readme,
        "has_license": has_license,
        "test_file_count": len(test_files),
        "ci_workflow_count": len(ci_files),
        "git_status": git_status,
        "recent_commits": recent_commits,
    }
    return json.dumps(payload, indent=2)
