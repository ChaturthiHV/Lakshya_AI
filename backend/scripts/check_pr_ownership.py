"""Fails a pull request that edits files owned by someone else, unless the PR is marked cross-module.

    python backend/scripts/check_pr_ownership.py --author alice --base origin/main
Environment: PR_AUTHOR, BASE_REF, ALLOW_CROSS_MODULE=1 (set from the 'cross-module' PR label).
Reads .github/CODEOWNERS (last matching pattern wins). An owner entry is matched case-insensitively against the
author, with or without a leading @. Files owned by nobody are allowed.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def parse_codeowners(text: str) -> list[tuple[str, list[str]]]:
    rules = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        pattern, *owners = line.split()
        rules.append((pattern, [o.lstrip("@").lower() for o in owners]))
    return rules


def _matches(pattern: str, path: str) -> bool:
    if pattern == "*":
        return True
    anchored = pattern.startswith("/")
    pat = pattern.lstrip("/")
    if pat.endswith("/"):  # directory
        return path.startswith(pat) if anchored else (path.startswith(pat) or f"/{pat}" in f"/{path}")
    if anchored:
        return path == pat or fnmatch.fnmatch(path, pat)
    return fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(path.rsplit("/", 1)[-1], pat)


def owners_of(path: str, rules: list[tuple[str, list[str]]]) -> list[str]:
    result: list[str] = []
    for pattern, owners in rules:
        if _matches(pattern, path):
            result = owners
    return result


def not_owned(author: str, files: list[str], rules) -> list[tuple[str, list[str]]]:
    a = author.lstrip("@").lower()
    bad = []
    for f in files:
        owners = owners_of(f, rules)
        if owners and a not in owners:
            bad.append((f, owners))
    return bad


def changed_files(base: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], capture_output=True, text=True, check=True, cwd=ROOT)
    return [l for l in out.stdout.splitlines() if l.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--author", default=os.environ.get("PR_AUTHOR", ""))
    ap.add_argument("--base", default=os.environ.get("BASE_REF", "origin/main"))
    args = ap.parse_args()
    if not args.author:
        print("No PR author given (--author or PR_AUTHOR).", file=sys.stderr)
        return 2
    if os.environ.get("ALLOW_CROSS_MODULE") == "1":
        print("cross-module label set: ownership check skipped")
        return 0
    rules = parse_codeowners((ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8"))
    bad = not_owned(args.author, changed_files(args.base), rules)
    if not bad:
        print("Ownership check passed.")
        return 0
    print("These files belong to someone else. Ask the owner, or add the 'cross-module' label with the owner's approval:")
    for f, owners in bad:
        print(f"  {f}  (owner: {', '.join('@' + o for o in owners)})")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
