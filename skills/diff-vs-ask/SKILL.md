---
name: diff-vs-ask
description: Tie every hunk of a diff to an ask and revert or flag the rest. Use before saying a task is done, before opening a PR, or when a diff looks bigger than the request.
license: MIT
metadata:
  author: satnoodle
---

# diff-vs-ask 🎯

Agents rarely stop at the ask. A one-line bug fix comes back with a renamed helper, a reformatted file, a new dependency and a "small cleanup" nobody wanted, and the reviewer has to find the real change in the noise. This skill makes the agent account for its own diff before it says "done": every hunk serves a numbered ask, or it gets reverted or called out. It also catches the opposite: an ask with no hunk at all.

## In real life

**Without it:** you ask your agent to fix the date format on the invoice page. It does, and also renames two functions, tidies the imports in five files and adds a date library. The PR is 300 lines, review takes an hour, and one of the renames breaks a script nobody tested.

**With it:** before it reports back, the agent lists your request as one ask, matches each piece of its diff to it, and finds four hunks that don't belong. It reverts three, keeps one with a reason for you to approve, and hands you a 20-line PR with a short table of what changed and why.

## When to use

- You're about to say a task is done, or about to commit, push or open a PR.
- The diff touches more files than the request suggests, or someone asks "why did this change?" or "keep it to what I asked".
- Reviewing a PR from an agent or a teammate against its issue or description.

## When not to use

- The ask itself was "clean up", "refactor" or "reformat": the whole diff is on-task by definition.
- Checking whether a test proves a fix. That's a different question from scope.
- Generated changes you can't split, such as a lockfile after an asked-for upgrade. Map them to the ask that caused them.
- No git repo, or nothing changed yet.

## Steps

1. **Write the asks.** Restate the request as short, checkable asks in the user's words, numbered `A1`, `A2` and so on. Include follow-ups from later in the chat. If an ask is unclear, say how you read it. Don't invent asks to cover work you already did.
2. **List the hunks.** From the repo, run the helper in this skill's `scripts/` folder. It compares the working tree, staged changes and new untracked files with `--base` (default `HEAD`; use `main` or `origin/main` once the work is committed):
   ```bash
   python <this-skill>/scripts/diff_vs_ask.py hunks --base origin/main
   python <this-skill>/scripts/diff_vs_ask.py hunks --base origin/main --template > .git/diff-vs-ask.txt
   ```
   Each hunk gets a 7-character id that stays the same while its content does, plus hints: `whitespace-only`, `dependencies`, `lockfile`, `ci`, `test`, `new-file`, `deleted-file`, `rename`, `binary`. The hints are where scope creep usually hides. Keep the map in `.git/` so it never gets committed.
3. **Map every hunk.** In the map file, put the asks at the top and, after each hunk id, the ask ids it serves or `off:` with a reason:
   ```text
   A1: show invoice dates as 14 Dec 2026
   A2: add a test for the new format
   d95f9e5 A1
   82390c6 A2
   af8fa77 off: editor reformatted the imports
   de1cd85 off: added a date library to do A1
   ```
   Be strict. A hunk serves an ask only if the ask would be unfinished without it. "While I was there", "for consistency" and "cleaner" are `off:`.
4. **Check it:**
   ```bash
   python <this-skill>/scripts/diff_vs_ask.py check .git/diff-vs-ask.txt --base origin/main
   ```
5. **Act on the verdict:**

   | Verdict | Meaning | Do this |
   |---|---|---|
   | `ON_TASK` | Every hunk serves an ask, every ask has a hunk | Report |
   | `OFF_TASK` | Some hunks are marked `off:` and still in the diff | Revert each one, or keep it only with a one-line reason the user must approve. Run `check` again: reverted hunks show as **Reverted** |
   | `ASK_NOT_DONE` | An ask has no hunk | Finish it, or say plainly that it's not done and why |
   | `INCOMPLETE_MAP` | A hunk isn't mapped, an id changed or the map has a typo | Run `hunks` again and fix the map |

6. **Report** in this shape, before any "done":
   ```text
   Scope: 2 asks, 4 hunks
   A1 invoice date format: src/invoice.py (2 hunks)
   A2 test: tests/test_invoice.py
   Reverted: import reformat in 3 files
   Kept, needs your OK: none
   ```

## Scripts

| Usage | What it does | Exit codes |
|---|---|---|
| `scripts/diff_vs_ask.py hunks` | Lists hunks with ids and hints. `--full` shows every line, `--json` for machines, `--template` prints a map to fill in | 0 listed, 2 error |
| `scripts/diff_vs_ask.py check MAP` | Checks the map against the current diff and prints the verdict. `--json` for machines | 0 on task, 1 not yet, 2 error |

The helper only reads git and the map file. It never stages, reverts or commits anything: reverting is your call, with `git restore -p` or an edit.

## Never

- Map a hunk to an ask just to get `ON_TASK`. If you have to argue for it, it's `off:`.
- Hide a kept off-task change in the report. Name it and ask.
- Revert something the user asked for in a later message. Add that ask instead.
- Say "done" while the verdict is `ASK_NOT_DONE`.
