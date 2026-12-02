"""CLI entrypoint for RepoAuditMinion."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import AuditRunConfig, default_config_from_env, run_repo_audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo-audit-minion",
        description="Local-first repository security & release-readiness audit agent powered by OpenMinion 0.1 SDK.",
    )
    parser.add_argument("--target", default=".", help="Path to local repository to audit (default: current directory)")
    parser.add_argument("--model", default=None, help="Model name (e.g. qwen2.5-coder:7b or Cortensor Portal model)")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible base URL (default: http://127.0.0.1:11434/v1)")
    parser.add_argument("--api-key", default=None, help="API key (default: ollama-local or OPENMINION_API_KEY)")
    parser.add_argument("--session", default="repo-audit-cli", help="Durable OpenMinion session ID")
    parser.add_argument("--state-dir", default=None, help="Optional directory for OpenMinion session/storage state")
    parser.add_argument("--follow-up", default=None, help="Optional second turn on the same session to verify memory")
    parser.add_argument("--json", action="store_true", help="Emit full structured JSON including runtime diagnostics")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = default_config_from_env(str(Path(args.target).resolve()), session_id=args.session)
    if args.model:
        cfg.model = args.model
    if args.base_url:
        cfg.base_url = args.base_url
    if args.api_key:
        cfg.api_key = args.api_key
    if args.state_dir:
        cfg.state_dir = args.state_dir

    output = run_repo_audit(cfg, follow_up=args.follow_up)
    if args.json:
        print(json.dumps(output, indent=2, default=str))
    else:
        if not output.get("ok"):
            print(f"[ERROR] {output.get('error_type')}: {output.get('error')}", file=sys.stderr)
            return 1
        print(output["report_markdown"])
        if output.get("follow_up_markdown"):
            print("\n---\n### Session Follow-Up Turn\n")
            print(output["follow_up_markdown"])
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
