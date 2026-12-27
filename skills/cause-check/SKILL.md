---
name: cause-check
description: Test a suspected root cause by running the same repro with it and without it. Use before saying the root cause is found, before building a fix on a guess, or when earlier fixes didn't help.
license: MIT
metadata:
  author: satnoodle
---

# cause-check 🔀

Agents like to announce a root cause after reading some code. The story fits, so they build a fix on it, the bug stays, and the next story starts. This skill makes a suspect earn the title: run one repro several times with the suspect in place and with it gone, change nothing else, and see whether the symptom follows. "Found" means it came and went with the suspect.

## In real life

**Without it:** checkout sometimes charges the wrong total. Your agent reads the code, says "root cause found: the price cache", and spends an hour rewriting the cache. The wrong totals keep coming, because the cache had nothing to do with it.

**With it:** before touching anything, the agent runs the same checkout ten times with the cache on and ten with it off. The wrong total shows up on both sides, so the cache is off the list after a minute. The next suspect, a rounding step, fails every time it's in and never when it's out. That's the one it fixes.

## When to use

- You're about to write "root cause", "the problem is" or "this is caused by".
- A fix went in and the bug is still there.
- Something in a log or a process list looks odd and you're about to chase it.
- Someone asks "are you sure?" or "how do you know that's the cause?".

## When not to use

- The error names the cause and one look confirms it, such as a typo or a missing file.
- The fix and its test are written and you want to know whether the test catches the bug. That's a different check: set the fix aside and run the test.
- The suspect can't be switched safely: production data, a paid service, a deploy. Say it's a guess, and what would settle it.

## Steps

1. **Get a repro that shows the symptom.** One small run that fails the way the person described, not just any failure. If each run leaves something behind (a cache, a row, a file), have the repro clean up first.
2. **Name one suspect and its switch.** Finish this sentence: "If X is the cause, the symptom goes away when I ___." Pick the smallest switch and change nothing else with it.

   | Switch | How to pass it |
   |---|---|
   | A flag, input or version | Put `{}` in the repro where the value goes |
   | An environment variable | `--env NAME`; an empty value unsets it |
   | A line of code | `--as-dir` with two folders: your checkout, and a `git worktree` with only that line changed |

3. **Odd finding? Look where it works first.** Run the same probe on a broken case and a working one:
   ```bash
   python <this-skill>/scripts/cause.py clue --broken orders.db --working fresh.db \
     --finding 'journal_mode=delete' -- python probe.py {}
   ```
   `ORDINARY` means the working case has it too. Stop chasing it.
4. **Run the trial.** Name the symptom so another failure can't pass for it:
   ```bash
   python <this-skill>/scripts/cause.py trial --env PRICE_CACHE --with on --without off \
     --symptom 'total .* expected' --rounds 5 -- node repro/checkout.js
   ```
   A value that starts with a dash needs an equals sign: `--with=--cache`.
5. **Act on the verdict:**

   | Verdict | Meaning | Do this |
   |---|---|---|
   | `FOLLOWS` | Comes with the suspect, gone without it | Fix it. Ask once more why the suspect is there: the deeper cause may be one step up |
   | `PARTLY` | More common with it, still happens without it | There's a second cause. Say so and keep looking |
   | `NO_EFFECT` | There on both sides every time | Drop the suspect and undo anything you built on it |
   | `NOT_REPRODUCED` | Never showed up on either side | The repro can't fail yet. Back to step 1 |
   | `DIFFERENT_FAILURE` | A run broke another way or ran out of time | Fix the repro or the switch. A crash is not the symptom going away |
   | `NOT_ENOUGH_RUNS` | The gap could be luck | Use the `--rounds` it suggests |
   | `BACKWARDS` | More common without the suspect | Check the sides aren't swapped |

6. **Report** in this shape, with the real counts:
   ```
   Cause: rounding each line before the sum (checkout.js:41)
   With it: wrong total in 5 of 5 runs. Without it: 0 of 5.
   Ruled out: price cache (5 of 5 both ways)
   ```
   No trial yet? Write "I think" and say which run would settle it.

## Scripts

| Usage | What it does | Exit codes |
|---|---|---|
| `scripts/cause.py trial` | Runs the repro on both sides, taking turns at going first, and gives a verdict (5 rounds by default) | 0 follows, 1 any other verdict, 2 could not run |
| `scripts/cause.py clue` | Looks for a finding in a broken and a working case (1 round by default) | 0 only in the broken case, 1 any other verdict, 2 could not run |

Both take `--timeout` (120 seconds a run by default) and `--json`. For a bug that hangs, use `--hang` with a short `--timeout`. If your repro exits with an error even when all is well, add `--any-exit`. The helper edits no files itself, but it does run your repro many times.

With three or more rounds, all on one side and none on the other counts as a real gap. For a bug that comes and goes, it uses Fisher's exact test at 5%, so about one trial in twenty of a harmless suspect can still look guilty. Test ten suspects and expect a false lead.

## Never

- Say "root cause found" on a verdict other than `FOLLOWS`, or without the counts.
- Change two things in one switch. If the symptom goes away you won't know which did it.
- Leave a suspect's fix in the code after `NO_EFFECT`.
- Run it on a repro that deploys, sends messages, spends money or writes to real data.
