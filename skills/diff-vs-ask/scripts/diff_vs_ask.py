#!/usr/bin/env python3
"""Match every hunk of a change to the ask it serves.

    diff_vs_ask.py hunks [--base REF] [--full] [--json] [--template]
    diff_vs_ask.py check MAP [--base REF] [--json]

`hunks` lists each changed hunk with a short, stable id and a few hints
(whitespace only, new dependency, lockfile, CI, rename and so on).
`check` reads a small map file that ties each hunk id to an ask (A1, A2 ...)
or marks it `off:` with a reason, and reports one verdict.

Standard library only. Reads git, never writes to the repo.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

MANIFESTS = {
    "package.json", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile",
    "Cargo.toml", "go.mod", "Gemfile", "pom.xml", "build.gradle",
    "build.gradle.kts", "composer.json", "mix.exs", "pubspec.yaml",
}
LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
    "poetry.lock", "uv.lock", "Pipfile.lock", "Cargo.lock", "go.sum",
    "Gemfile.lock", "composer.lock", "mix.lock", "pubspec.lock",
}
TEST_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.[^/]+$|\.(test|spec)\.[^/]+$"
)
ASK_RE = re.compile(r"^(A\d+)\s*[:.)-]\s*(.*)$")
ID_RE = re.compile(r"^[0-9a-f]{7}$")
SHOW_LINES = 6


class GitError(Exception):
    pass


def git(*args):
    proc = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise GitError(proc.stderr.strip() or "git " + " ".join(args) + " failed")
    return proc.stdout


def file_hints(path, kind):
    base = os.path.basename(path)
    hints = []
    if kind != "edit":
        hints.append(kind)
    if base in LOCKFILES:
        hints.append("lockfile")
    elif base in MANIFESTS or re.match(r"requirements.*\.txt$", base):
        hints.append("dependencies")
    if path.startswith(".github/workflows/") or base in {".gitlab-ci.yml", "Jenkinsfile"}:
        hints.append("ci")
    if TEST_RE.search(path):
        hints.append("test")
    return hints


def make_hunk(path, header, body, hints):
    digest = hashlib.sha256((path + "\n" + "\n".join(body)).encode("utf-8")).hexdigest()
    removed = [l[1:] for l in body if l.startswith("-")]
    added = [l[1:] for l in body if l.startswith("+")]
    hints = list(hints)
    if removed and added and "".join("".join(removed).split()) == "".join("".join(added).split()):
        hints.append("whitespace-only")
    return {
        "id": digest[:7], "path": path, "where": header,
        "added": len(added), "removed": len(removed),
        "hints": hints, "body": body,
    }


def parse_diff(text):
    hunks = []
    blocks = re.split(r"^(?=diff --git )", text, flags=re.M)
    for block in blocks:
        if not block.startswith("diff --git "):
            continue
        lines = block.splitlines()
        path = old_path = None
        kind = "edit"
        m = re.match(r'^diff --git "?a/(.+?)"? "?b/(.+?)"?$', lines[0])
        if m:
            old_path, path = m.group(1), m.group(2)
        body = None
        header = ""
        file_hunks = []
        meta = []
        for line in lines[1:]:
            if body is None:
                if line.startswith("new file mode"):
                    kind = "new-file"
                elif line.startswith("deleted file mode"):
                    kind = "deleted-file"
                elif line.startswith("rename from "):
                    kind = "rename"
                    old_path = line[len("rename from "):]
                elif line.startswith("rename to "):
                    path = line[len("rename to "):]
                elif line.startswith(("old mode", "new mode")):
                    meta.append(line)
                elif line.startswith("Binary files"):
                    meta.append("binary")
                elif line.startswith("+++ "):
                    if line != "+++ /dev/null" and line.startswith("+++ b/"):
                        path = line[6:]
                elif line.startswith("--- ") and line[4:] != "/dev/null" and line.startswith("--- a/"):
                    old_path = line[6:]
            if line.startswith("@@"):
                if body is not None:
                    file_hunks.append((header, body))
                header = line.split("@@")[1].strip() if line.count("@@") >= 2 else line
                body = []
            elif body is not None and line[:1] in "+- ":
                body.append(line)
        if body is not None:
            file_hunks.append((header, body))
        if path is None:
            continue
        hints = file_hints(path, kind)
        if kind == "rename":
            hints.append("from " + old_path)
        if not file_hunks:
            note = meta or ([kind] if kind != "edit" else ["metadata"])
            if "binary" in meta:
                hints.append("binary")
            hunks.append(make_hunk(path, "whole file", ["~" + n for n in note], hints))
            continue
        for header, body in file_hunks:
            hunks.append(make_hunk(path, header, body, hints))
    return hunks


def untracked_hunks(skip=()):
    hunks = []
    out = git("ls-files", "--others", "--exclude-standard", "-z")
    for path in sorted(p for p in out.split("\0") if p and p not in skip):
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        hints = file_hints(path, "new-file") + ["untracked"]
        if b"\0" in raw[:8000]:
            body = ["~binary " + hashlib.sha256(raw).hexdigest()]
            hints.append("binary")
        else:
            body = ["+" + l for l in raw.decode("utf-8", "replace").splitlines()]
        hunks.append(make_hunk(path, "whole file", body, hints))
    return hunks


def collect(base, map_path=None):
    """Hunks between BASE and the working tree, plus untracked files."""
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    try:
        git("rev-parse", "--verify", "--quiet", base + "^{commit}")
    except GitError:
        raise GitError(f"'{base}' is not a commit here")
    text = git("diff", "--no-color", "--no-ext-diff", "-U0", "-M", base)
    skip = set()
    if map_path:
        rel = os.path.relpath(map_path)
        if not rel.startswith(".."):
            skip.add(rel.replace(os.sep, "/"))
    return parse_diff(text) + untracked_hunks(skip)


def print_hunks(hunks, base, full):
    files = len({h["path"] for h in hunks})
    print(f"Base: {base}  ({len(hunks)} hunks in {files} files)")
    for h in hunks:
        hint = ("  [" + ", ".join(h["hints"]) + "]") if h["hints"] else ""
        print(f"\n{h['id']}  {h['path']}  {h['where']}  (+{h['added']} -{h['removed']}){hint}")
        body = h["body"] if full else h["body"][:SHOW_LINES]
        for line in body:
            print("    " + line)
        if not full and len(h["body"]) > SHOW_LINES:
            print(f"    ... {len(h['body']) - SHOW_LINES} more lines (--full shows all)")


def print_template(hunks):
    print("# Asks: one per line, in the user's words. Add as many as there were.")
    print("A1: ")
    print()
    print("# Hunks: put the ask ids it serves after each id, or off: and why.")
    for h in hunks:
        print(f"{h['id']} ?    # {h['path']} {h['where']}")


def parse_map(text):
    asks, rows, errors = {}, {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = ASK_RE.match(line)
        if m:
            if not m.group(2).strip():
                errors.append(f"line {n}: ask {m.group(1)} has no text")
            asks[m.group(1)] = m.group(2).strip()
            continue
        parts = line.split(None, 1)
        hid = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""
        if not ID_RE.match(hid):
            errors.append(f"line {n}: can't read '{raw.strip()}'")
            continue
        if hid in rows:
            errors.append(f"line {n}: hunk {hid} is listed twice")
        if rest.lower().startswith("off"):
            reason = rest[3:].lstrip(":").strip()
            rows[hid] = ("off", reason)
        elif rest in ("", "?"):
            rows[hid] = ("unmapped", "")
        else:
            ids = re.split(r"[\s,]+", rest)
            rows[hid] = ("asks", [i for i in ids if i])
    return asks, rows, errors


def check(hunks, map_text):
    asks, rows, problems = parse_map(map_text)
    by_id = {h["id"]: h for h in hunks}
    covered = {a: [] for a in asks}
    off, unmapped, stale, reverted = [], [], [], []
    if not asks:
        problems.append("the map lists no asks (A1: ...)")
    for hid, (state, value) in rows.items():
        if hid not in by_id:
            # An off-task hunk that is gone was reverted: that is the goal.
            (reverted if state == "off" else stale).append(hid)
            continue
        if state == "off":
            if not value:
                problems.append(f"hunk {hid} is off-task but gives no reason")
            off.append((by_id[hid], value))
        elif state == "unmapped":
            unmapped.append(by_id[hid])
        else:
            for a in value:
                if a not in asks:
                    problems.append(f"hunk {hid} points at {a}, which isn't in the asks")
                else:
                    covered[a].append(hid)
    for h in hunks:
        if h["id"] not in rows:
            unmapped.append(h)
    missing = [a for a, ids in covered.items() if not ids]
    if problems or stale or unmapped:
        verdict = "INCOMPLETE_MAP"
    elif missing:
        verdict = "ASK_NOT_DONE"
    elif off:
        verdict = "OFF_TASK"
    else:
        verdict = "ON_TASK"
    return {
        "verdict": verdict, "asks": asks, "covered": covered,
        "off": [{"id": h["id"], "path": h["path"], "reason": r} for h, r in off],
        "unmapped": [{"id": h["id"], "path": h["path"], "where": h["where"]} for h in unmapped],
        "stale": stale, "reverted": reverted, "missing": missing, "problems": problems,
        "hunks": len(hunks),
    }


def print_report(r):
    print(f"Asks: {len(r['asks'])}   Hunks: {r['hunks']}")
    for a, text in r["asks"].items():
        ids = ", ".join(r["covered"][a]) or "no hunk"
        print(f"  {a} {text}: {ids}")
    if r["off"]:
        print("Off-task, still in the diff:")
        for o in r["off"]:
            print(f"  {o['id']}  {o['path']}  {o['reason'] or '(no reason)'}")
    if r["unmapped"]:
        print("Not mapped yet:")
        for u in r["unmapped"]:
            print(f"  {u['id']}  {u['path']}  {u['where']}")
    if r["reverted"]:
        print("Reverted: " + ", ".join(r["reverted"]))
    if r["stale"]:
        print("Changed since the map was written (run hunks again): " + ", ".join(r["stale"]))
    if r["missing"]:
        print("Asks with no hunk: " + ", ".join(r["missing"]))
    for p in r["problems"]:
        print("Problem: " + p)
    print(f"Verdict: {r['verdict']}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="diff_vs_ask.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="action", required=True)
    h = sub.add_parser("hunks", help="list changed hunks with ids and hints")
    h.add_argument("--base", default="HEAD")
    h.add_argument("--full", action="store_true", help="show every line of each hunk")
    h.add_argument("--json", action="store_true")
    h.add_argument("--template", action="store_true", help="print a map file to fill in")
    c = sub.add_parser("check", help="check a filled map against the current diff")
    c.add_argument("map")
    c.add_argument("--base", default="HEAD")
    c.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    map_path = os.path.abspath(args.map) if args.action == "check" else None
    try:
        hunks = collect(args.base, map_path)
    except GitError as exc:
        print(f"diff_vs_ask: {exc}", file=sys.stderr)
        return 2
    if args.action == "hunks":
        if args.json:
            print(json.dumps({"base": args.base, "hunks": hunks}, indent=2))
        elif args.template:
            print_template(hunks)
        else:
            print_hunks(hunks, args.base, args.full)
        return 0
    try:
        with open(map_path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"diff_vs_ask: can't read {args.map}: {exc.strerror}", file=sys.stderr)
        return 2
    report = check(hunks, text)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_report(report)
    return 0 if report["verdict"] == "ON_TASK" else 1


if __name__ == "__main__":
    sys.exit(main())
