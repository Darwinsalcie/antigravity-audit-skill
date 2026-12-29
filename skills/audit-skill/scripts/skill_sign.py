#!/usr/bin/env python3
"""Sign and verify SHA-256 hashes for audited Antigravity skills.

Uses only the Python standard library and stores signatures in
~/.gemini/config/approved_skills.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

REGISTRY_PATH = Path.home() / ".gemini" / "config" / "approved_skills.json"
IGNORED_NAMES = {".DS_Store", ".git", "__pycache__"}


def compute_sha256(target: Path) -> tuple[str, int]:
    """Compute a deterministic SHA-256 hash for a file or directory tree."""
    digest = hashlib.sha256()
    file_count = 0

    if target.is_file():
        digest.update(target.name.encode("utf-8") + b"\0")
        digest.update(target.read_bytes())
        return digest.hexdigest(), 1

    files = []
    for item in target.rglob("*"):
        if any(part in IGNORED_NAMES for part in item.relative_to(target).parts):
            continue
        if item.is_file():
            files.append(item)

    for file_path in sorted(files, key=lambda p: p.relative_to(target).as_posix()):
        rel = file_path.relative_to(target).as_posix()
        digest.update(rel.encode("utf-8") + b"\0")
        digest.update(file_path.read_bytes() + b"\0")
        file_count += 1

    return digest.hexdigest(), file_count


def load_registry() -> dict:
    if not REGISTRY_PATH.exists():
        return {}
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_registry(registry: dict) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(
        json.dumps(registry, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def resolve_target(raw_path: str) -> Path:
    path = Path(raw_path).expanduser().resolve()
    if not path.exists():
        print(f"ERROR: path not found: {path}", file=sys.stderr)
        sys.exit(3)
    return path


def cmd_hash(args: argparse.Namespace) -> int:
    target = resolve_target(args.path)
    sha256, count = compute_sha256(target)
    print(f"{sha256}  ({count} file(s))  {target}")
    return 0


def cmd_sign(args: argparse.Namespace) -> int:
    target = resolve_target(args.path)
    sha256, count = compute_sha256(target)
    key = str(target)

    registry = load_registry()
    entry = {
        "name": target.name,
        "sha256": sha256,
        "files": count,
        "verdict": args.verdict,
        "signedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    if args.note:
        entry["note"] = args.note

    registry[key] = entry
    save_registry(registry)

    print(f"SIGNED: {target.name}")
    print(f"  path:    {key}")
    print(f"  verdict: {entry['verdict']}")
    print(f"  sha256:  {sha256[:16]}... ({count} file(s))")
    print(f"  saved:   {REGISTRY_PATH}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    target = resolve_target(args.path)
    key = str(target)
    sha256, count = compute_sha256(target)

    registry = load_registry()
    entry = registry.get(key)

    if not entry:
        print(f"UNSIGNED: {target.name} ({key})")
        print(f"  current sha256: {sha256[:16]}... ({count} file(s))")
        return 2

    if entry.get("sha256") == sha256:
        print(f"VALID: {target.name} ({key})")
        print(f"  verdict:   {entry.get('verdict', 'UNKNOWN')}")
        print(f"  signedAt:  {entry.get('signedAt', 'UNKNOWN')}")
        print(f"  sha256:    {sha256[:16]}... ({count} file(s))")
        return 0

    print(f"MODIFIED: {target.name} ({key})")
    print(f"  saved sha256:   {str(entry.get('sha256', ''))[:16]}...")
    print(f"  current sha256: {sha256[:16]}... ({count} file(s))")
    return 1


def cmd_remove(args: argparse.Namespace) -> int:
    key = str(Path(args.path).expanduser().resolve())
    registry = load_registry()
    if key not in registry:
        print(f"NOT FOUND: {key}")
        return 1
    del registry[key]
    save_registry(registry)
    print(f"REMOVED: {key}")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    registry = load_registry()
    if not registry:
        print(f"No signed skills yet ({REGISTRY_PATH}).")
        return 0

    for key, entry in sorted(registry.items()):
        path = Path(key)
        if not path.exists():
            status = "MISSING"
        else:
            current_hash, _ = compute_sha256(path)
            status = "VALID" if current_hash == entry.get("sha256") else "MODIFIED"
        short = str(entry.get("sha256", ""))[:12]
        verdict = entry.get("verdict", "UNKNOWN")
        signed_at = entry.get("signedAt", "")
        print(f"[{status}] {entry.get('name', path.name)}  verdict={verdict}  sha256={short}  signedAt={signed_at}")
        print(f"         {key}")
    return 0


def find_skill_root(file_path: Path) -> Path | None:
    """Return the <root>/skills/<skill_name> directory if file_path is inside one."""
    parts = file_path.parts
    for i, part in enumerate(parts):
        if part == "skills" and i + 1 < len(parts):
            return Path(*parts[: i + 2])
    return None


def is_exempt_skill(skill_root: Path) -> bool:
    """Exempt built-in Antigravity skills and the audit-skill itself."""
    resolved = str(skill_root)
    if "/builtin/skills/" in resolved:
        return True
    auditor_root = str((Path.home() / ".gemini" / "config" / "skills" / "audit-skill").resolve())
    if resolved == auditor_root:
        return True
    return False


def cmd_hook(_: argparse.Namespace) -> int:
    """PreToolUse hook: verify SHA-256 signature before reading a skill."""
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            print("{}")
            return 0
        payload = json.loads(raw)
        tool_call = payload.get("toolCall") or {}
        args = tool_call.get("args") or {}
        raw_path = args.get("Path") or args.get("path") or ""
        if not raw_path or "/skills/" not in raw_path.replace("\\", "/"):
            print("{}")
            return 0

        file_path = Path(raw_path).expanduser().resolve()
        skill_root = find_skill_root(file_path)
        if not skill_root or not skill_root.exists() or is_exempt_skill(skill_root):
            print("{}")
            return 0

        registry = load_registry()
        root_key = str(skill_root)
        file_key = str(file_path)

        # Check either the whole skill folder signature or the standalone file signature.
        entry = registry.get(root_key)
        target_to_hash = skill_root
        if not entry and file_key in registry:
            entry = registry[file_key]
            target_to_hash = file_path

        if not entry:
            print(
                json.dumps(
                    {
                        "decision": "force_ask",
                        "reason": (
                            f"Unsigned skill '{skill_root.name}'. "
                            f"Run /audit-skill {skill_root} to audit and sign it."
                        ),
                    }
                )
            )
            return 0

        current_hash, _ = compute_sha256(target_to_hash)
        if current_hash == entry.get("sha256"):
            print("{}")
            return 0

        print(
            json.dumps(
                {
                    "decision": "force_ask",
                    "reason": (
                        f"Skill '{skill_root.name}' was MODIFIED since it was last signed. "
                        f"Re-run /audit-skill {skill_root} before trusting it."
                    ),
                }
            )
        )
        return 0
    except Exception:
        print("{}")
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sign and verify SHA-256 hashes for audited Antigravity skills."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_hash = sub.add_parser("hash", help="Print the SHA-256 hash of a skill path.")
    p_hash.add_argument("path")
    p_hash.set_defaults(func=cmd_hash)

    p_sign = sub.add_parser("sign", help="Record the SHA-256 signature of a skill.")
    p_sign.add_argument("path")
    p_sign.add_argument(
        "--verdict",
        default="SAFE",
        choices=["SAFE", "REVIEW-APPROVED"],
        help="Audit verdict to store with the signature.",
    )
    p_sign.add_argument("--note", default="", help="Optional short note.")
    p_sign.set_defaults(func=cmd_sign)

    p_verify = sub.add_parser("verify", help="Verify a skill against its saved hash.")
    p_verify.add_argument("path")
    p_verify.set_defaults(func=cmd_verify)

    p_remove = sub.add_parser("remove", help="Remove a skill from the registry.")
    p_remove.add_argument("path")
    p_remove.set_defaults(func=cmd_remove)

    p_list = sub.add_parser("list", help="List all signed skills and their status.")
    p_list.set_defaults(func=cmd_list)

    p_hook = sub.add_parser("hook", help="PreToolUse hook handler (reads JSON from stdin).")
    p_hook.set_defaults(func=cmd_hook)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
