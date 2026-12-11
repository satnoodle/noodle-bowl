#!/usr/bin/env python3
"""Show that a bug fix's tests fail without the fix and pass with it.

Splits the changes since a base ref into tests and the fix, runs the test
command twice (fix in place, then fix set aside) and restores every file
byte for byte. Standard library only.

    prove.py plan  [--base REF] [--tests GLOB ...]
    prove.py run   [--base REF] [--tests GLOB ...] [--timeout S] [--json] -- <test command>
    prove.py restore

Exit codes: 0 proven (or plan/restore done), 1 not proven, 2 could not check.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

STATE_DIR = "prove-it-fails"

# Paths that look like tests in common ecosystems. --tests replaces these.
DEFAULT_TEST_GLOBS = [
    "test/*", "tests/*", "spec/*", "specs/*", "__tests__/*", "testdata/*", "fixtures/*",
    "*/test/*", "*/tests/*", "*/spec/*", "*/specs/*", "*/__tests__/*", "*/testdata/*", "*/fixtures/*",
    "test_*.py", "*/test_*.py", "*_test.py", "*_test.go", "conftest.py", "*/conftest.py",
    "*.test.*", "*.spec.*", "*Test.java", "*Tests.java", "*Test.kt", "*Tests.cs", "*_spec.rb",
]

# A red run that dies on one of these probably fails because code is missing,
# not because the test caught the bug.
WRONG_RED = re.compile(
    r"ImportError|ModuleNotFoundError|SyntaxError|IndentationError|NameError|"
    r"Cannot find module|is not defined|has no exported member|"
    r"undefined: |cannot find symbol|unresolved import|"
    r"no tests ran|collected 0 items|No tests found|no test files",
    re.IGNORECASE,
)

TAIL_LINES = 15


class Stop(Exception):
    """A problem that stops the check before or after a run."""


def git(*args: str, cwd: pathlib.Path, binary: bool = False):
    try:
        out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True)
    except FileNotFoundError:
        raise Stop("git is not installed")
    except subprocess.CalledProcessError as err:
        msg = err.stderr.decode(errors="replace").strip() or f"git {' '.join(args)} failed"
        raise Stop(msg)
    return out.stdout if binary else out.stdout.decode(errors="replace")


def repo_root() -> pathlib.Path:
    return pathlib.Path(git("rev-parse", "--show-toplevel", cwd=pathlib.Path.cwd()).strip())


def state_dir(root: pathlib.Path) -> pathlib.Path:
    git_dir = pathlib.Path(git("rev-parse", "--git-dir", cwd=root).strip())
    if not git_dir.is_absolute():
        git_dir = root / git_dir
    return git_dir / STATE_DIR


def is_test(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) for g in globs)


def changes(root: pathlib.Path, base: str) -> list[tuple[str, str]]:
    """(status, path) for every change between base and the working tree."""
    git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}", cwd=root)
    found: dict[str, str] = {}
    out = git("diff", "--name-status", "--no-renames", "-z", base, cwd=root)
    parts = [p for p in out.split("\0") if p]
    for status, path in zip(parts[0::2], parts[1::2]):
        found[path] = status[0]
    for path in git("ls-files", "--others", "--exclude-standard", "-z", cwd=root).split("\0"):
        if path:
            found[path] = "A"
    return sorted((s, p) for p, s in found.items())


def split(root: pathlib.Path, base: str, globs: list[str]):
    tests, fix = [], []
    for status, path in changes(root, base):
        if status not in "AMD":
            raise Stop(f"{path}: unsupported change type {status} (type change or conflict)")
        (tests if is_test(path, globs) else fix).append((status, path))
    return tests, fix


def digest(path: pathlib.Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def touch_forward(path: pathlib.Path, floor: float) -> None:
    """Move mtime at least 2s past floor, so build caches (Python bytecode,
    make, incremental compilers) see each swap as a change even within the
    same second and with the same file size."""
    stamp = max(time.time(), floor + 2)
    os.utime(path, (stamp, stamp))


def mtime(path: pathlib.Path) -> float:
    return path.stat().st_mtime if path.exists() else 0.0


def set_aside(root: pathlib.Path, base: str, fix, store: pathlib.Path) -> None:
    """Put each fix file back to how it was at base, keeping a backup first."""
    store.mkdir(parents=True)
    backup = store / "files"
    manifest = []
    for status, path in fix:
        src = root / path
        entry = {"status": status, "path": path, "sha256": digest(src)}
        if src.exists():
            dest = backup / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        manifest.append(entry)
    (store / "manifest.json").write_text(json.dumps({"base": base, "files": manifest}, indent=2))

    for status, path in fix:
        target = root / path
        if status == "A":
            target.unlink()
        else:
            floor = mtime(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(git("show", f"{base}:{path}", cwd=root, binary=True))
            touch_forward(target, floor)


def restore(root: pathlib.Path, store: pathlib.Path) -> list[str]:
    """Put every fix file back from the backup and check it byte for byte."""
    manifest = json.loads((store / "manifest.json").read_text())
    problems = []
    for entry in manifest["files"]:
        target = root / entry["path"]
        saved = store / "files" / entry["path"]
        if entry["sha256"] is None:
            if target.exists():
                target.unlink()
        else:
            floor = mtime(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(saved, target)
            shutil.copymode(saved, target)
            touch_forward(target, floor)
        if digest(target) != entry["sha256"]:
            problems.append(entry["path"])
    if problems:
        raise Stop("could not restore: " + ", ".join(problems) + f". Backup kept in {store}")
    shutil.rmtree(store)
    return [e["path"] for e in manifest["files"]]


def run_tests(argv: list[str], root: pathlib.Path, timeout: int) -> dict:
    try:
        proc = subprocess.run(argv, cwd=root, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise Stop(f"test runner not found: {argv[0]}")
    except subprocess.TimeoutExpired:
        return {"exit": None, "passed": False, "timed_out": True, "tail": [f"timed out after {timeout}s"]}
    output = (proc.stdout + proc.stderr).rstrip().splitlines()
    return {"exit": proc.returncode, "passed": proc.returncode == 0, "timed_out": False,
            "tail": output[-TAIL_LINES:], "full": "\n".join(output)}


def verdict(green: dict, red: dict | None) -> tuple[str, str]:
    if not green["passed"]:
        return "FAILS_WITH_FIX", "The tests fail even with the fix in place. Finish the fix first."
    if red is None:
        return "NO_CHECK", "Nothing was set aside."
    if red["passed"]:
        return ("PASSES_WITHOUT_FIX",
                "The tests pass without the fix, so they don't catch the bug. Change the test, not the fix.")
    if red.get("timed_out"):
        return "PROVEN_WITH_TIMEOUT", "Without the fix the run timed out. Check that a hang is the bug."
    if WRONG_RED.search(red.get("full", "")):
        return ("RED_FOR_WRONG_REASON",
                "Without the fix the tests error out before any assertion (missing name, import or no tests). "
                "Make the test reach the buggy behaviour, for example by testing an existing entry point.")
    return "PROVEN", "The tests fail without the fix and pass with it."


def print_split(tests, fix) -> None:
    print("Tests (kept in place):")
    for status, path in tests or [("-", "none")]:
        print(f"  {status} {path}")
    print("Fix (set aside for the red run):")
    for status, path in fix or [("-", "none")]:
        print(f"  {status} {path}")


def cmd_plan(args) -> int:
    root = repo_root()
    tests, fix = split(root, args.base, args.tests or DEFAULT_TEST_GLOBS)
    print_split(tests, fix)
    if not tests:
        print("\nNo test changes found. Add or change a test first, or pass --tests.")
        return 1
    if not fix:
        print("\nNo fix changes found. Is --base right?")
        return 1
    return 0


def cmd_run(args) -> int:
    if not args.command:
        raise Stop("give the test runner after --, for example: run -- pytest tests/test_upload.py")
    root = repo_root()
    store = state_dir(root)
    if store.exists():
        raise Stop(f"an earlier run was interrupted. Run `prove.py restore` first ({store})")
    tests, fix = split(root, args.base, args.tests or DEFAULT_TEST_GLOBS)
    if not tests or not fix:
        print_split(tests, fix)
        raise Stop("need both a test change and a fix change since " + args.base)

    green = run_tests(args.command, root, args.timeout)
    red = None
    if green["passed"]:
        set_aside(root, args.base, fix, store)
        try:
            red = run_tests(args.command, root, args.timeout)
        finally:
            restore(root, store)
    name, why = verdict(green, red)

    if args.json:
        slim = lambda r: r and {k: v for k, v in r.items() if k != "full"}  # noqa: E731
        print(json.dumps({"verdict": name, "why": why, "base": args.base,
                          "tests": [p for _, p in tests], "fix": [p for _, p in fix],
                          "with_fix": slim(green), "without_fix": slim(red)}, indent=2))
    else:
        print_split(tests, fix)
        for label, result in (("With the fix", green), ("Without the fix", red)):
            if result is None:
                continue
            state = "pass" if result["passed"] else "FAIL"
            print(f"\n{label}: {state} (exit {result['exit']})")
            for line in result["tail"]:
                print(f"  | {line}")
        print(f"\nVerdict: {name}\n{why}\nAll fix files restored." if red is not None
              else f"\nVerdict: {name}\n{why}")
    return 0 if name == "PROVEN" else 1


def cmd_restore(_args) -> int:
    root = repo_root()
    store = state_dir(root)
    if not store.exists():
        print("Nothing to restore.")
        return 0
    for path in restore(root, store):
        print(f"restored {path}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="prove.py", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run"):
        p = sub.add_parser(name)
        p.add_argument("--base", default="HEAD", help="compare against this ref (default HEAD)")
        p.add_argument("--tests", nargs="+", metavar="GLOB", help="paths that count as tests")
        if name == "run":
            p.add_argument("--timeout", type=int, default=600, help="seconds per run (default 600)")
            p.add_argument("--json", action="store_true")
            p.add_argument("command", nargs=argparse.REMAINDER)
    sub.add_parser("restore")
    args = parser.parse_args(argv)
    if getattr(args, "command", None) and args.command[0] == "--":
        args.command = args.command[1:]
    try:
        return {"plan": cmd_plan, "run": cmd_run, "restore": cmd_restore}[args.cmd](args)
    except Stop as err:
        print(f"prove-it-fails: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
