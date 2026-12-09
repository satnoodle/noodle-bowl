---
name: rule-triage
description: Shrink a bloated AGENTS.md, CLAUDE.md or .github/copilot-instructions.md by sorting every rule into enforce (move it to a hook, linter or CI check), keep (with a one-line reason) or cut (duplicate, dead path, vague). Use when an agent keeps ignoring rules, the rules file keeps growing, or someone asks to clean up, audit or trim their agent rules file.
license: MIT
metadata:
  author: satnoodle
---

# rule-triage ✂️

Rules files only grow. Old rules stay because nobody remembers why they were added, and the agent forgets prose rules once its context fills up. This skill gives every rule one of three fates:

| Fate | When | What happens |
|---|---|---|
| **Enforce** | A tool can check it every time (formatting, "run tests before commit", "never touch this file", "never run that command") | Move it to a formatter, linter, pre-commit hook, CI step or agent hook, then delete the prose |
| **Keep** | It needs judgment and still matters | Keep it, with a one-line reason (its receipt) |
| **Cut** | Duplicate, points at a path that no longer exists, or too vague to check | Delete it, or rewrite it so it is concrete |

## In real life

**Without it:** your `CLAUDE.md` has grown to 300 lines over six months. The agent still forgets to run the formatter, two rules say the same thing, and nobody remembers why "never touch `legacy/`" is there.

**With it:** the agent sorts every rule into enforce, keep or cut. "Run the formatter" becomes a check that runs every time, so it no longer needs to be a rule. The repeats and dead rules go, and you're left with a short file you can actually read.

## When to use

- An agent keeps ignoring rules in `AGENTS.md`, `CLAUDE.md` or `.github/copilot-instructions.md`.
- The rules file has grown past what anyone reads, or nobody remembers why a rule exists.
- Someone asks to clean up, audit or trim their agent rules.

## When not to use

- Writing a rules file from scratch. Start from a short template instead.
- Rules that are a legal or compliance requirement. Keep those as written and ask before touching them.

## Steps

1. **Scan.** Run the helper bundled in this skill's `scripts/` folder from the target repo's root. It reads the first of `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md` or `.github/copilot-instructions.md` it finds (or a file you pass) and flags each bullet rule. If `CLAUDE.md` only imports `AGENTS.md` (`@AGENTS.md`), or the Copilot file is generated from it, triage `AGENTS.md` and leave the others alone:
   ```bash
   python <this-skill>/scripts/triage.py            # or: triage.py path/to/AGENTS.md --budget 100
   ```
   | Flag | Meaning |
   |---|---|
   | `DUP` | near-duplicate of an earlier rule |
   | `DEAD` | names a path that does not exist in the repo |
   | `VAGUE` | nothing an agent could check ("write clean code") |
   | `ENFORCE` | a tool could enforce it, with a suggestion of which |
   | `WHY` | a never/always rule with no reason attached |

   The flags are hints, not verdicts. Read every rule yourself, flagged or not.
2. **Decide each rule's fate** and show the user a table: line, rule, fate, and one line of reasoning. For `WHY` rules, check `git log -S "<rule text>" -- <rules file>` for the commit that added it; if you still can't find a reason, ask the user instead of guessing.
3. **Enforce.** For each rule marked Enforce, propose the smallest mechanical replacement in the tool the repo already uses:
   - formatting or style: the existing formatter or linter config
   - "before commit" or "tests must pass": a pre-commit hook or CI step
   - "never edit X" or "never run Y": an agent hook that blocks the tool call (for Claude Code, a `PreToolUse` hook in `.claude/settings.json`; for Codex or Copilot, their own hook config), or a CI check, which works whatever agent opened the PR
   Only delete the prose once the replacement exists and passes.
4. **Rewrite the file.** Keep rules grouped under their existing headings, add the receipt inline (`because ...`), and stay under the line budget (150 by default). Put the old file's line count and the new one in your summary.
5. **Re-run the helper** on the new file. Only `ENFORCE` flags for rules you deliberately kept as prose should remain.

## Rules

- Never delete a rule the user marked as important, even if flagged. Ask.
- Never add a hook or CI step that needs a secret or a paid service without asking.
- Make the change as a PR or a diff the user reviews, not a silent rewrite.
