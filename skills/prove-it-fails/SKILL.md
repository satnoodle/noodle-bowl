---
name: prove-it-fails
description: Prove a bug fix is real by running its tests with the fix set aside, where they must fail, and with it back, where they must pass. Use before saying a bug is fixed or when a new test might pass either way.
license: MIT
metadata:
  author: satnoodle
---

# prove-it-fails 🧪

A test written alongside a fix often passes whether the fix is there or not: it checks the wrong value, mocks away the bug, or never reaches the broken line. Green CI then proves nothing. This skill runs the new tests twice, once with the fix and once with only the fix set aside, and reports one verdict. "Done" means the tests fail without the fix, for the right reason, and pass with it.

## In real life

**Without it:** you ask your agent to fix a rounding bug in invoices. It changes the code, adds a test, and says "fixed, all tests pass". A week later the bug is back. The test only checked that the total wasn't empty, so it would have passed before the fix too.

**With it:** before saying "fixed", the agent puts the old invoice code back for a moment and runs the new test. It still passes, so the agent knows the test is useless, rewrites it to check the exact total, and shows you both runs: red without the fix, green with it.

## When to use

- You're about to tell someone a bug is fixed and the change adds or edits a test.
- Someone asks "does this test actually catch the bug?", "would this have failed before?" or "prove the fix".
- Reviewing a PR whose test might pass with or without the change.

## When not to use

- Refactors, renames and formatting. The tests should pass both ways; that's the point.
- A brand-new feature with no old behaviour to compare against. Without the code the test can only fail on a missing name, which proves nothing.
- Flaky or slow suites. Find a single test that shows the bug first; this runs the test twice.
- No git repo, or the fix and its test live in the same file (the helper can't split them).

## Steps

1. **Narrow the test.** Pick the smallest test run that covers the bug: one file or one test name, such as `pytest tests/test_invoice.py -k rounding` or `npm test -- invoice`. Never the whole suite.
2. **Check the split.** From the repo root, run the helper bundled in this skill's `scripts/` folder. It compares the working tree, staged changes and new files with `--base` (default `HEAD`; use `main` or `origin/main` once the work is committed) and sorts every changed path into tests or fix:
   ```bash
   python <this-skill>/scripts/prove.py plan                    # or: --base origin/main
   ```
   If a fixture, snapshot or test helper landed under **Fix**, or your tests live somewhere unusual, list the test paths yourself with `--tests 'checks/*' 'src/**/*_check.py'`. Anything not matched counts as the fix.
3. **Run both sides.** Put the test run after `--`:
   ```bash
   python <this-skill>/scripts/prove.py run -- pytest tests/test_invoice.py -k rounding
   ```
   The helper runs the tests with the fix, backs up every fix file under `.git/`, puts each one back to how it was at the base, runs the tests again, then restores every file and checks it byte for byte. It never touches the git index, stash or branches. Add `--json` for machines and `--timeout` to cap each run (600 seconds by default).
4. **Act on the verdict:**

   | Verdict | Meaning | Do this |
   |---|---|---|
   | `PROVEN` | Fails without the fix, passes with it | Report it |
   | `PASSES_WITHOUT_FIX` | The test can't see the bug | Change the **test** so it checks the behaviour that was wrong, then run again. Don't touch the fix to make this pass |
   | `RED_FOR_WRONG_REASON` | Without the fix it fails on an import, a missing name or no tests at all | Point the test at an existing entry point so it reaches the buggy line, then run again |
   | `FAILS_WITH_FIX` | The fix doesn't work yet | Finish the fix; the red run is skipped |
   | `PROVEN_WITH_TIMEOUT` | Without the fix it hangs | Fine if the bug is a hang; otherwise treat as wrong reason |

   Read the red run's last lines yourself even on `PROVEN`: the failure should be the assertion about the bug, not something unrelated.
5. **Report** in this shape, with the real output:
   ```
   Proof: tests/test_invoice.py -k rounding
   Without the fix: FAIL  (assert 10.01 == 10.00)
   With the fix:    pass  (1 passed)
   Fix files set aside: src/invoice.py
   ```
6. **If a run was interrupted** (killed, timed out at the shell, machine slept), put the fix back before anything else:
   ```bash
   python <this-skill>/scripts/prove.py restore
   ```
   `run` refuses to start while an earlier run's backup is still there.

## Scripts

| Usage | What it does | Exit codes |
|---|---|---|
| `scripts/prove.py plan` | Lists which changed files count as tests and which as the fix | 0 ready, 1 tests or fix missing, 2 error |
| `scripts/prove.py run -- <tests>` | Runs with and without the fix, restores, prints the verdict | 0 proven, 1 not proven, 2 could not check |
| `scripts/prove.py restore` | Puts fix files back after an interrupted run | 0 restored or nothing to do, 2 error |

Each file it swaps gets a modification time a couple of seconds ahead, so Python bytecode, `make` and other build caches rebuild instead of reusing the wrong version.

## Never

- Edit the fix to turn a `PASSES_WITHOUT_FIX` verdict into `PROVEN`. The test is what's wrong.
- Report `PROVEN` without showing the red run's failure line.
- Run it on the whole suite, or with a test run that deploys, migrates a real database or calls paid services.
- Leave the repo with the fix set aside. If anything went wrong, run `restore` and check `git status`.
