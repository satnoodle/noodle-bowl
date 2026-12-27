#!/usr/bin/env python3
"""Check a suspected cause by running the same repro with it and without it.

    cause.py trial --with VALUE --without VALUE [where] [options] -- <repro>
    cause.py clue  --broken VALUE --working VALUE --finding REGEX [where] -- <probe>

The two values go wherever {} appears in the repro, or into a variable with
--env NAME, or are folders to run in with --as-dir. Nothing else differs
between the two sides. Standard library only; never edits your files.

Exit codes: 0 the cause (or clue) holds up, 1 it doesn't or can't be told yet,
2 the check could not run.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile

CHANCE = 0.05  # how often a gap this big may turn up by luck before we call it real
MAX_ROUNDS = 200
TAIL_LINES = 5

HOLDS = {"FOLLOWS", "ONLY_WHEN_BROKEN"}


class Stop(Exception):
    """A problem that stops the check."""


def stop_tree(proc: subprocess.Popen) -> None:
    """End the run and anything it started."""
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()


@contextlib.contextmanager
def variable(name: str | None, value: str):
    """Set (or, for an empty value, unset) one variable for a run, then put it back."""
    if not name:
        yield
        return
    before = os.environ.get(name)
    try:
        if value:
            os.environ[name] = value
        else:
            os.environ.pop(name, None)
        yield
    finally:
        if before is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = before


def run_once(argv: list[str], cwd: str | None, timeout: float) -> dict:
    # Output goes to a file, not a pipe, so a leftover child can't hold us up.
    with tempfile.TemporaryFile() as sink:
        try:
            proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                    stdout=sink, stderr=subprocess.STDOUT,
                                    start_new_session=os.name == "posix")
        except OSError as err:
            raise Stop(f"could not start {argv[0]}: {err.strerror or err}")
        code = None
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        finally:
            if code is None:
                stop_tree(proc)
        sink.seek(0)
        text = sink.read().decode(errors="replace")
    return {"exit": code, "text": text}


def side(value: str, args) -> tuple[list[str], str | None]:
    """The argv and folder for one side."""
    if args.env:
        return args.repro, None
    if args.as_dir:
        if not os.path.isdir(value):
            raise Stop(f"not a folder: {value}")
        return args.repro, value
    return [part.replace("{}", value) for part in args.repro], None


def classify(result: dict, pattern, hang: bool, any_exit: bool) -> str:
    """seen, clear, or other (it broke in a way that says nothing either way)."""
    if result["exit"] is None:
        return "seen" if hang else "other"
    if hang:
        return "clear" if result["exit"] == 0 or any_exit else "other"
    if pattern is None:
        return "seen" if result["exit"] != 0 else "clear"
    if pattern.search(result["text"]):
        return "seen"
    return "clear" if result["exit"] == 0 or any_exit else "other"


def luck(more: int, fewer: int, rounds: int) -> float:
    """Chance of a gap at least this big if the switch did nothing
    (Fisher's exact test, one-sided, same number of rounds on each side)."""
    total = more + fewer
    ways = sum(math.comb(rounds, k) * math.comb(rounds, total - k)
               for k in range(more, min(rounds, total) + 1))
    return ways / math.comb(2 * rounds, total)


def rounds_needed(more: int, fewer: int, rounds: int) -> int | None:
    """Rounds at which the rates seen so far would stop looking like luck."""
    for n in range(rounds + 1, MAX_ROUNDS + 1):
        if luck(more * n // rounds, math.ceil(fewer * n / rounds), n) <= CHANCE:
            return n
    return None


def judge_trial(tally: dict, rounds: int) -> tuple[str, str]:
    on, off = tally["with"], tally["without"]
    if on["other"] or off["other"]:
        return ("DIFFERENT_FAILURE", "At least one run broke in another way or ran out of time, so it can't show "
                "whether the symptom was there. Fix the repro or the switch, then run again.")
    w, wo = on["seen"], off["seen"]
    if not w and not wo:
        return ("NOT_REPRODUCED", "The symptom never showed up on either side. This repro can't tell you anything "
                "yet: make it show the symptom first.")
    if w == wo == rounds:
        return ("NO_EFFECT", "The symptom is there with and without the suspect. It is not the cause, "
                "or not the only one. Drop it and undo any fix built on it.")
    if w > wo and luck(w, wo, rounds) <= CHANCE:
        if not wo:
            return ("FOLLOWS", "The symptom comes with the suspect and goes away without it.")
        return ("PARTLY", "The suspect makes the symptom more common, but it still happens without it. "
                "Something else causes it too.")
    if wo > w and luck(wo, w, rounds) <= CHANCE:
        return "BACKWARDS", "The symptom is more common without the suspect. Check that the sides aren't swapped."
    why = "The gap between the two sides is small enough to be luck."
    if w > wo:
        need = rounds_needed(w, wo, rounds)
        why += f" If these rates hold, try --rounds {need}." if need else " Find a repro that fails more often."
    else:
        why += " So far nothing points at the suspect."
    return "NOT_ENOUGH_RUNS", why


def judge_clue(tally: dict, _rounds: int) -> tuple[str, str]:
    bad, good = tally["broken"], tally["working"]
    if bad["other"] or good["other"]:
        return ("DIFFERENT_FAILURE", "The probe itself failed or ran out of time on at least one run, "
                "so a missing clue means nothing. Fix the probe.")
    if bad["seen"] and good["seen"]:
        return "ORDINARY", "The same thing shows up where everything works. It is not a clue; let it go."
    if bad["seen"]:
        return "ONLY_WHEN_BROKEN", "The working case doesn't have it. Still only a clue: put it on trial next."
    if good["seen"]:
        return "ONLY_WHEN_WORKING", "The broken case is missing something the working one has. Look into that."
    return "NOT_SEEN", "The probe found it in neither case. Check the pattern against the real output."


def check(args) -> int:
    first, second = args.labels
    values = {first: args.first, second: args.second}
    if args.env and args.as_dir:
        raise Stop("use --env or --as-dir, not both")
    if not (args.env or args.as_dir) and not any("{}" in part for part in args.repro):
        raise Stop("nothing would differ between the sides: put {} in the repro, or use --env NAME or --as-dir")
    if args.first == args.second:
        raise Stop(f"--{first} and --{second} are the same value")
    if not 1 <= args.rounds <= MAX_ROUNDS:
        raise Stop(f"--rounds must be between 1 and {MAX_ROUNDS}")
    if args.timeout <= 0:
        raise Stop("--timeout must be more than 0")
    try:
        pattern = re.compile(args.pattern, re.MULTILINE) if args.pattern is not None else None
    except re.error as err:
        raise Stop(f"bad pattern: {err}")
    hang = getattr(args, "hang", False)
    if hang and pattern:
        raise Stop("use --symptom or --hang, not both")

    sides = {label: side(value, args) for label, value in values.items()}
    tally = {label: {"seen": 0, "clear": 0, "other": 0} for label in args.labels}
    samples: dict[str, dict[str, list[str]]] = {label: {} for label in args.labels}
    for number in range(args.rounds):
        # Swap who goes first each round, so a warm cache can't favour one side.
        order = args.labels if number % 2 == 0 else args.labels[::-1]
        for label in order:
            with variable(args.env, values[label]):
                result = run_once(*sides[label], args.timeout)
            kind = classify(result, pattern, hang, args.any_exit)
            tally[label][kind] += 1
            tail = result["text"].rstrip().splitlines()[-TAIL_LINES:]
            if result["exit"] is None:
                tail.append(f"(stopped after {args.timeout:g}s)")
            samples[label].setdefault(kind, tail)

    name, why = args.judge(tally, args.rounds)
    if args.json:
        print(json.dumps({"verdict": name, "why": why, "rounds": args.rounds, "values": values,
                          "tally": tally, "samples": samples}, indent=2))
        return 0 if name in HOLDS else 1

    what = "clue" if args.mode == "clue" else "symptom"
    for label in args.labels:
        count = tally[label]
        extra = f", {count['other']} broke another way" if count["other"] else ""
        print(f"{label:>8} ({values[label] or 'unset'}): {what} in {count['seen']} of {args.rounds} runs{extra}")
        for kind, tail in samples[label].items():
            for line in tail:
                print(f"           {kind} | {line}")
    print(f"\nVerdict: {name}\n{why}")
    if args.mode == "trial" and pattern is None and not hang:
        print("Any failing exit counted as the symptom. Name it with --symptom to rule out other failures.")
    return 0 if name in HOLDS else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cause.py", description=(__doc__ or "").split("\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)

    trial = sub.add_parser("trial", help="does the symptom follow the suspect?")
    trial.add_argument("--with", dest="first", required=True, metavar="VALUE", help="suspect in place")
    trial.add_argument("--without", dest="second", required=True, metavar="VALUE", help="suspect gone")
    trial.add_argument("--symptom", dest="pattern", metavar="REGEX",
                       help="text that shows the symptom (default: any failing exit)")
    trial.add_argument("--hang", action="store_true", help="the symptom is running past --timeout")
    trial.set_defaults(labels=("with", "without"), judge=judge_trial, rounds=5)

    clue = sub.add_parser("clue", help="is this odd thing also there when it works?")
    clue.add_argument("--broken", dest="first", required=True, metavar="VALUE")
    clue.add_argument("--working", dest="second", required=True, metavar="VALUE")
    clue.add_argument("--finding", dest="pattern", required=True, metavar="REGEX", help="text that shows the clue")
    clue.set_defaults(labels=("broken", "working"), judge=judge_clue, rounds=1)

    for p in (trial, clue):
        p.add_argument("--env", metavar="NAME", help="put the values in this variable (empty value: unset)")
        p.add_argument("--as-dir", action="store_true", help="the values are folders to run in")
        p.add_argument("--rounds", type=int, help="runs per side")
        p.add_argument("--timeout", type=float, default=120, help="seconds per run (default 120)")
        p.add_argument("--any-exit", action="store_true", help="a failing exit without the text is still a clean run")
        p.add_argument("--json", action="store_true")
    return parser


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cut = argv.index("--") if "--" in argv else len(argv)
    args = build_parser().parse_args(argv[:cut])
    args.repro = argv[cut + 1:]
    try:
        if not args.repro:
            raise Stop("give the repro after --, for example: -- node repro.js {}")
        return check(args)
    except Stop as err:
        print(f"cause-check: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
