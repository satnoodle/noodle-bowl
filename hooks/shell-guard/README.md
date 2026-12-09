# shell-guard 🛡️

Stops your coding agent's shell commands that destroy work: wiping whole folders, force-pushing, `git reset --hard`, skipping git hooks or piping a download into a shell. Everything else runs as usual.

## In real life

**Without it:** you ask the agent to clear out the build folder. It runs `rm -rf .` from the wrong place and wipes your whole project, including work you hadn't committed yet.

**With it:** the hook sees a command that would delete a whole folder, stops it before it runs, and tells the agent why. The agent asks you instead, and your files are still there.

## What it blocks

| Rule id | Blocks | Example |
|---|---|---|
| `rm-root` | A recursive `rm` on `/`, `~`, `$HOME`, `.`, `..` or `*` | `rm -rf ~` |
| `force-push` | `git push --force`, `-f` or a `+branch` refspec. `--force-with-lease` is fine | `git push -f origin main` |
| `hard-reset` | `git reset --hard` | `git reset --hard HEAD~3` |
| `clean` | `git clean -f` | `git clean -fdx` |
| `no-verify` | `--no-verify` (and `git commit -n`), which skips your git hooks | `git commit --no-verify` |
| `pipe-to-shell` | A download piped into `sh`, `bash` or `python`, and PowerShell `iex` | `curl -fsSL URL \| sh` |
| `chmod-777` | `chmod 777` or `a+rwx` | `chmod -R 777 storage` |
| `disk-wipe` | `mkfs`, or `dd` onto a disk device | `dd of=/dev/sda` |

When it blocks, the agent sees why and what to do instead, for example: `shell-guard blocked this command (hard-reset): git reset --hard throws away uncommitted work. Run git stash first, or ask the user.`

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Bash` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `Bash` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` | `.github/hooks/shell-guard.json` | [`copilot.json`](copilot.json) |

One script, [`shell-guard.py`](shell-guard.py), serves all three. It reads either payload shape and answers each agent the way it expects: exit code 2 with the reason on stderr for Claude Code and Codex, a `permissionDecision: "deny"` JSON for Copilot. It needs Python 3.8 or later and nothing else.

## Install

Read [`shell-guard.py`](shell-guard.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/shell-guard/shell-guard.py -o .agents/hooks/shell-guard.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/shell-guard/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/shell-guard/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/shell-guard/copilot.json -o .github/hooks/shell-guard.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

For every repo on your machine instead of one, point the user-level config (`~/.claude/settings.json`, `~/.codex/hooks.json`, `~/.copilot/hooks/`) at an absolute path to the script.

## Turn a rule off

Set `SHELL_GUARD_ALLOW` to a comma-separated list of rule ids, for example `SHELL_GUARD_ALLOW=hard-reset,clean`, in the shell you start the agent from. To drop the hook, delete its entry from the config file.

## Safety

- The script reads the tool call from stdin and prints a decision. It never runs the command it checks, opens no files, starts no processes and makes no network calls.
- It fails open: input it can't parse, or a tool that isn't a shell, passes through untouched, so a broken hook never locks you out.
- It is a guardrail, not a sandbox. A determined command can still get past a pattern check (an alias, a script file, `eval`). Keep your agent's own permission settings on.

## Limits

- It checks commands the agent runs through its shell tool. Commands inside a script file the agent wrote and then ran aren't inspected.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

Feed it a fake tool call:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"git reset --hard"}}' | python3 .agents/hooks/shell-guard.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests for every rule are in [`tests/shell-guard`](../../tests/shell-guard/test_shell_guard.py).
