---
name: pr-autopsy
description: Diagnose a failed GitHub Actions run on a pull request, name the root cause in one sentence, and push or propose the smallest fix. Use when a PR's CI is red, a user pastes a failed run link, or asks "why did CI fail?".
license: MIT
metadata:
  author: satnoodle
---

# pr-autopsy 🩻

Red build → one-sentence cause → smallest fix. No guessing, no "flaky" without proof.

## In real life

**Without it:** your pull request shows a red X. You open the log, scroll through two thousand lines, and twenty minutes later find out one test broke because you renamed a function.

**With it:** you ask "why did CI fail?" and get one sentence back: the test in `tests/test_upload.py` still calls the old name. The agent fixes that one line, pushes, and the check turns green.

## When to use

- A pull request's CI run is red and you want the cause, not a log dump.
- Someone pastes a failed Actions run link or asks "why did CI fail?".

## When not to use

- CI is still running, or it passed. Wait for a finished, failed run.
- The failure is on a fork's branch you can't push to. Diagnose only, then hand the verdict back.
- The run isn't on GitHub Actions. The helper only reads Actions logs.

## Inputs

Any one of: a PR URL/number, an Actions run URL/id, or "the current branch". Requires the `gh` CLI signed in.

## Steps

1. **Collect the evidence.** Run the helper, which finds the latest failed run and prints only the failing steps' log tail plus error lines:
   ```bash
   bash scripts/autopsy.sh <owner/repo> <pr-number | run-id>
   ```
   If the helper isn't available, use `gh run list --branch <head>` then `gh run view <id> --log-failed`.
2. **Find the first real error.** Later errors are usually fallout. Look for the earliest of: assertion failure, compiler/type error, missing module, non-zero exit with a message, timeout, out-of-memory.
3. **Classify** it as one of:
   | Class | Signal |
   |---|---|
   | `code` | test/type/lint error pointing at a file in the diff |
   | `deps` | resolver error, missing package, lockfile drift |
   | `env` | missing secret/variable, wrong runtime version, permissions |
   | `infra` | runner lost, network/registry 5xx, quota |
   | `flaky` | only if the same job passed on the same commit, or on a re-run |
4. **Check it's this PR's.** Compare with the latest run on the base branch. If base is red with the same error, say so: the fix belongs elsewhere.
5. **Write the verdict** in exactly this shape:
   ```
   🩻 Cause (<class>): <one sentence naming the file/line or setting>
   Evidence: <the 1–3 log lines that prove it>
   Fix: <the smallest change, as a diff or a setting to flip>
   Confidence: high | medium | low
   ```
6. **Act on confidence.**
   - `high` and class `code` or `deps`: reproduce locally if possible, apply the fix on the PR branch, run the failing check, push.
   - Anything else: post the verdict to the user (not as a PR comment unless asked) and stop.

## Never

- Skip, disable, quarantine or delete a test to go green.
- Push an empty commit or close/reopen a PR to re-trigger CI.
- Re-run a job more than once to "check for flakes".
- Push to a branch you don't own or to a fork's branch.
