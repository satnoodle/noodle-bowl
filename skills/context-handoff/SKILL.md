---
name: context-handoff
description: Write a short, checkable handoff (goal, state, decisions, session rules, open threads, next step) before an agent session runs out of context, and on resume check it against the repo so the new session catches new commits, branch switches and changed files before acting. Use when context is getting full, before compacting or clearing, at the end of a work session, when switching between Claude Code, Codex and Copilot, or when asked to hand off, pick up or resume work.
license: MIT
metadata:
  author: satnoodle
---

# context-handoff 🥢

Long sessions lose things. Once the context window fills, the agent compacts or you start fresh, and the rules you gave in chat, the dead ends you already tried and the reason behind a choice are the first to go. A handoff carries them over in one short file.

Most handoff notes are free text that the next session trusts blindly. This one has two halves:

| Half | Written by | Checked by |
|---|---|---|
| **Notes:** goal, state, decisions, session rules, open threads, next step | the agent, in plain words | `handoff.py lint`: every section filled, no placeholders, no secrets, 80 lines or fewer |
| **Facts:** branch, HEAD, upstream, uncommitted files | `handoff.py new`, from git | `handoff.py check`: on resume, reports what moved since |

The file lives at `.handoff/HANDOFF.md` by default, a plain Markdown file any agent can read, and is kept out of commits through `.git/info/exclude`.

## In real life

**Without it:** you spend an afternoon chasing a bug with your agent. The chat gets too long, so you start fresh the next morning, and the new session tries the fix you already ruled out and edits the database code you said not to touch.

**With it:** before you stop, the agent writes a one-page note: what's done, what failed and why, the rules you gave it, and the next step. The next morning the new session reads it, notices a teammate pushed two commits overnight, and picks up in the right place.

## When to use

- The session is long or the context is filling up, and you want to compact, clear or stop.
- You're ending the day, or moving the same task to another agent (Claude Code to Codex, Copilot to Claude Code) or another machine.
- Someone says "hand this off", "write a handoff", "pick up where we left off" or "resume from the handoff".

## When not to use

- Rules that should hold in every session. Put them in `AGENTS.md` or `CLAUDE.md`, or better, in a hook or CI check (see the `rule-triage` skill).
- A plan or spec for other people to review. Write a real doc or an issue.
- A one-step task that will finish in this session.

## Instructions

### Write a handoff

1. **Snapshot.** From the repo root, run the helper in this skill's `scripts/` folder. It writes the skeleton with the git facts filled in and refuses to overwrite a handoff that is still there:
   ```bash
   python <this-skill>/scripts/handoff.py new --goal "Add retry to the upload client"
   ```
   Use `--file` for another path, and `--force` to archive the old handoff under `.handoff/archive/` and start over.
2. **Fill every section** in your own words, replacing each `TODO:` line:
   - **Goal:** what done looks like.
   - **State:** what works, what is half-done, what is broken. Name files and the command that proves it, such as `npm test -- upload` failing on one case.
   - **Decisions:** each choice and why, including approaches you tried and dropped, so the next session doesn't retry them.
   - **Session rules:** every constraint the user gave in chat this session ("don't touch the migrations", "keep the public API"). These vanish first when context is compacted.
   - **Open threads:** questions waiting on someone, risks, flaky things.
   - **Next step:** the one action to take first, concrete enough to start without asking.
   Link to files, PRs and issues by path or URL instead of pasting them. Mark anything you didn't verify as `(unverified)`. Write `none` for an empty section.
3. **Lint** until it passes, then tell the user the file path and the next step:
   ```bash
   python <this-skill>/scripts/handoff.py lint
   ```

### Resume from a handoff

1. **Read** `.handoff/HANDOFF.md` in full before anything else.
2. **Check** it against the repo:
   ```bash
   python <this-skill>/scripts/handoff.py check        # or --json
   ```
   Exit code 0 means nothing moved. On 1, read each `DRIFT` line: run the `git log` it prints for new commits, and re-read any file that changed or went missing.
3. **Report** to the user in three lines: the goal, what drifted (or "nothing moved"), and the next step you are about to take. Follow the session rules as if the user had just said them.
4. **Continue**, and write a fresh handoff (`new --force`) before this session ends too.

## Scripts

| Command | What it does | Exit codes |
|---|---|---|
| `scripts/handoff.py new` | Writes the skeleton with git facts, keeps `.handoff/` out of commits | 0 written, 1 a handoff already exists |
| `scripts/handoff.py lint` | Checks sections, placeholders, secrets and the line budget (`--max-lines`) | 0 ready, 1 problems |
| `scripts/handoff.py check` | Compares the facts with the repo now (`--json` for machines) | 0 nothing moved, 1 drift |

Python 3 standard library and `git` only. Every command takes `--file`; 2 means bad usage or a missing file.

## Examples

```text
$ python scripts/handoff.py check
INFO  written 14.2 hours ago
DRIFT 2 new commit(s) since the handoff; read them: git log 3f9c2a1b7d40..HEAD
DRIFT newly uncommitted: src/upload.py
```

The new session reads those two commits and the diff of `src/upload.py`, then tells the user what changed before taking the handoff's next step.

## Never

- Paste secrets, tokens or `.env` values into a handoff. Say where they live instead. `lint` fails on common key formats.
- Commit the handoff, or put personal notes in it that a teammate shouldn't read.
- Act on a handoff's state while `check` reports drift you haven't looked at.
- Let a handoff grow into a transcript. If it doesn't fit in 80 lines, link out.
