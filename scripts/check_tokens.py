#!/usr/bin/env python3
"""Fail if a synced copy of noodle-tokens.css was edited by hand.

Synced by satnoodle/noodle-design (scripts/sync.py). Do not edit here.
The token file carries a sha256 of its body in its header. Any local edit
breaks the match. Change the tokens in noodle-design and re-sync instead.

Usage: python scripts/check_tokens.py [path/to/noodle-tokens.css ...]
With no path, it finds every noodle-tokens.css under the current folder.
"""
import hashlib
import pathlib
import re
import sys

HEADER = re.compile(r"\A/\* noodle-tokens v(\d+\.\d+\.\d+) .*?sha256:([0-9a-f]{64}) \*/\n", re.S)
SKIP = {"node_modules", ".git", "dist", ".astro"}


def check(path: pathlib.Path) -> str | None:
    text = path.read_text(encoding="utf-8")
    m = HEADER.match(text)
    if not m:
        return f"{path}: missing the synced header. Re-sync from noodle-design."
    body = text[m.end():]
    if hashlib.sha256(body.encode()).hexdigest() != m.group(2):
        return f"{path}: edited by hand. Change noodle-design and re-sync instead."
    print(f"ok  {path} (noodle-tokens v{m.group(1)})")
    return None


def main(argv: list[str]) -> int:
    paths = [pathlib.Path(a) for a in argv] or [
        p for p in pathlib.Path(".").rglob("noodle-tokens.css") if not SKIP & set(p.parts)
    ]
    if not paths:
        print("no noodle-tokens.css found", file=sys.stderr)
        return 1
    errors = [e for e in map(check, paths) if e]
    for e in errors:
        print(e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
