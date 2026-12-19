# hang-guard ⏳

Stops your coding agent from starting shell commands that never finish: test runners in watch mode, dev servers in the foreground, `tail -f`, editors and interactive git. The agent gets told how to run the same thing so it ends, and your session keeps moving.

## In real life

**Without it:** you ask the agent to check that the page still loads. It runs `npm run dev`, the server starts, and the agent sits waiting for a command that will never exit. Ten minutes later the tool call times out and the agent has learned nothing.

**With it:** the hook sees a foreground dev server, stops it before it starts, and tells the agent to run it in the background with a log file or under `timeout`. The agent does that, checks the page, and carries on.

## What it blocks

| Rule id | Blocks | Example | Runs fine instead |
|---|---|---|---|
| `watch` | Test runners, compilers and bundlers in watch mode, and watchers like `nodemon`, `cargo watch`, `ptw` | `vitest --watch`, `tsc -w`, `npm run test:watch` | `vitest run`, `tsc -p .` |
| `server` | Dev servers in the foreground: `npm run dev` / `start` / `serve` / `preview` (and pnpm, yarn, bun), `next dev`, `vite`, `manage.py runserver`, `python -m http.server`, `uvicorn`, `rails s`, `php artisan serve`, `docker compose up`, `kubectl port-forward` and more | `npm run dev` | `npm run dev > dev.log 2>&1 &`, `timeout 20 npm run dev`, `docker compose up -d` |
| `follow` | Following a log | `tail -f app.log`, `docker logs -f api` | `tail -n 100 app.log` |
| `editor` | Editors and full-screen tools that need a terminal | `vim`, `nano`, `top`, `watch` | `cat`, `sed -n`, the agent's edit tool |
| `git-editor` | Git commands that open an editor | `git commit`, `git commit --amend`, `git rebase -i`, `git tag -a v1` | `git commit -m "..."`, `--no-edit`, `GIT_SEQUENCE_EDITOR=...` |
| `git-interactive` | Interactive staging and reverting | `git add -p`, `git checkout -p` | `git add <file>` |

A command is left alone when it already can't hang: it ends in `&`, it's wrapped in `timeout`, it sets `GIT_EDITOR` or `core.editor`, or the agent ran it with its tool's own background option (Claude Code's `run_in_background`). Pagers such as `less` and `man` are left alone too, because with no terminal they print and exit.

When it blocks, the agent sees why and what to do instead, for example: `hang-guard blocked this command (follow): following a log never exits. Read the last lines instead (tail -n 100, logs --tail 100).`

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Bash` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `Bash` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` | `.github/hooks/hang-guard.json` | [`copilot.json`](copilot.json) |

One script, [`hang-guard.py`](hang-guard.py), serves all three. It reads either payload shape and answers each agent the way it expects: exit code 2 with the reason on stderr for Claude Code and Codex, a `permissionDecision: "deny"` JSON for Copilot. It needs Python 3.8 or later and nothing else.

## Install

Read [`hang-guard.py`](hang-guard.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/hang-guard/hang-guard.py -o .agents/hooks/hang-guard.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/hang-guard/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/hang-guard/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/hang-guard/copilot.json -o .github/hooks/hang-guard.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

For every repo on your machine instead of one, point the user-level config (`~/.claude/settings.json`, `~/.codex/hooks.json`, `~/.copilot/hooks/`) at an absolute path to the script.

It pairs well with [`shell-guard`](../shell-guard/README.md): both watch the shell tool, one for commands that destroy work, this one for commands that never end.

## Turn a rule off

Set `HANG_GUARD_ALLOW` to a comma-separated list of rule ids, for example `HANG_GUARD_ALLOW=server,follow`, in the shell you start the agent from. To drop the hook, delete its entry from the config file.

## Safety

- The script reads the tool call from stdin and prints a decision. It never runs the command it checks, opens no files, starts no processes and makes no network calls.
- It fails open: input it can't parse, a tool that isn't a shell, or any error inside the check passes the call through untouched, so a broken hook never locks you out.
- It finishes in a few milliseconds. The config snippets give it a 10 second timeout.

## Limits

- It knows common tools by name. A custom script that starts a server (`node server.js`, `./run.sh`, `make serve`) or an `npm run` script with an unusual name isn't caught. Add `&` or `timeout` habits to your rules file for those.
- It reads flags in the usual order. A flag placed before a subcommand (`flask --debug run`) can slip past.
- It checks commands the agent runs through its shell tool, not commands inside a script file the agent wrote and then ran.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

Feed it a fake tool call:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"npm run dev"}}' | python3 .agents/hooks/hang-guard.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests for every rule, in both payload shapes, are in [`tests/hang-guard`](../../tests/hang-guard/test_hang_guard.py).
