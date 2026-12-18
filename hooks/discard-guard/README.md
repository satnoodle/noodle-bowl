# discard-guard 🧺

Stops your coding agent from quietly throwing away edits that git has no copy of: checking files out over local changes, `git restore`, forced switches, dropped stashes, force-deleted branches and worktrees. Everything else runs as usual.

## In real life

**Without it:** halfway through a refactor, a test breaks. The agent decides to "start clean" and runs `git checkout -- .`. Two hours of your uncommitted edits are gone, there is nothing in the reflog to get back, and the agent starts rebuilding them from memory.

**With it:** the hook sees a command that would overwrite uncommitted files, stops it before it runs, and tells the agent to stash a copy first or ask you. Your edits are still there.

## What it blocks

| Rule id | Blocks | Example |
|---|---|---|
| `checkout-paths` | `git checkout` onto files: anything after `--`, `.`, a glob, or an argument that is an existing path | `git checkout -- .` |
| `restore-worktree` | `git restore` on the working tree. `--staged` alone only unstages and is fine | `git restore src/app.py` |
| `force-switch` | `git checkout` or `git switch` with `--force`, `-f` or `--discard-changes` | `git switch --discard-changes main` |
| `stash-drop` | `git stash drop` and `git stash clear` | `git stash clear` |
| `branch-force-delete` | `git branch -D` or `--delete --force`. Plain `-d` refuses unmerged work and is fine | `git branch -D feat/old` |
| `worktree-force-remove` | `git worktree remove --force` | `git worktree remove -f ../wt` |
| `rm-force` | `git rm --force` without `--cached` | `git rm -f src/app.py` |

When it blocks, the agent sees why and what to do instead, for example: `discard-guard blocked this command (checkout-paths): git checkout onto file paths overwrites their uncommitted edits with no undo. Save a copy first with git stash push -- <paths> (or commit to a branch), or ask the user.`

It leaves `git reset --hard` and `git clean` to [`shell-guard`](../shell-guard/README.md). Use both for full cover.

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Bash` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `Bash` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` | `.github/hooks/discard-guard.json` | [`copilot.json`](copilot.json) |

One script, [`discard-guard.py`](discard-guard.py), serves all three. It reads either payload shape and answers each agent the way it expects: exit code 2 with the reason on stderr for Claude Code and Codex, a `permissionDecision: "deny"` JSON for Copilot. It needs Python 3.8 or later and nothing else.

## Install

Read [`discard-guard.py`](discard-guard.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/discard-guard/discard-guard.py -o .agents/hooks/discard-guard.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/discard-guard/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/discard-guard/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/discard-guard/copilot.json -o .github/hooks/discard-guard.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

For every repo on your machine instead of one, point the user-level config (`~/.claude/settings.json`, `~/.codex/hooks.json`, `~/.copilot/hooks/`) at an absolute path to the script.

## Turn a rule off

Set `DISCARD_GUARD_ALLOW` to a comma-separated list of rule ids, for example `DISCARD_GUARD_ALLOW=stash-drop,branch-force-delete`, in the shell you start the agent from. The agent can't set it for itself. To drop the hook, delete its entry from the config file.

## Safety

- The script reads the tool call from stdin and prints a decision. It never runs the command it checks, starts no processes, makes no network calls and never opens a file.
- To tell `git checkout notes.txt` (a file) from `git checkout main` (a branch), it asks the operating system whether that path exists under the call's working directory. That is a metadata lookup; the file is not read.
- It fails open: input it can't parse, a tool that isn't a shell, or any error inside the script lets the call through untouched.
- It is a guardrail, not a sandbox. Keep committing small and often, and pair it with your code review.

## Limits

- It reads the command text, so a git call hidden inside a script, an alias, `bash -c` or another language's git library gets through.
- A bare `git checkout name` passes when `name` is not a path that exists right now, so it can't catch a file that is spelled differently from what is on disk.
- It doesn't look at `git status`, so it also blocks these commands on a clean tree, where they would be harmless. Run them yourself, or allow the rule for that session.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"git checkout -- ."}}' | python3 .agents/hooks/discard-guard.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests are in [`tests/discard-guard`](../../tests/discard-guard/test_discard_guard.py).
