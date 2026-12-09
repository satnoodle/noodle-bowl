# protect-files 🔒

Keeps your coding agent's edit tools off files it should never hand-edit: secrets like `.env` and keys, lockfiles your package manager owns, and anything inside `.git/`. Add your own paths in a `.protected-paths` file.

## In real life

**Without it:** the agent is fixing a login bug and decides to tidy up your `.env` file, overwriting your real keys. Or it edits a lockfile by hand and installs break for everyone on the team.

**With it:** the hook stops any edit to `.env`, lockfiles or `.git/` and tells the agent the file is protected. The agent finds another way or asks you first.

## What it protects

| Files | Why |
|---|---|
| `.env`, `.env.*` (but not `.env.example`, `.env.sample`, `.env.template`, `.env.dist`) | They hold secrets |
| `*.pem`, `*.key`, `*.p12`, `id_rsa*`, `id_ed25519*` | Keys and certificates |
| `.git/` | Git owns it |
| `package-lock.json`, `npm-shrinkwrap.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `Cargo.lock`, `poetry.lock`, `uv.lock`, `Pipfile.lock`, `Gemfile.lock`, `composer.lock`, `go.sum` | The package manager writes them. The block message names the command to run instead |

When it blocks, the agent sees which file and why, for example: `protect-files blocked an edit to yarn.lock: yarn writes it: run yarn install. Leave it alone, or ask the user to change it.`

### Add your own

Create `.protected-paths` in your repo root, one glob per line. A line ending in `/` protects a whole folder. Lines starting with `#` are comments.

```text
# generated code
src/generated/
# applied migrations never change
migrations/*.sql
CHANGELOG.md
```

A glob without a `/` matches the file name anywhere in the repo. A glob with a `/` matches the path from the repo root.

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Edit`, `Write`, `MultiEdit`, `NotebookEdit` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `apply_patch` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` on its edit and create tools | `.github/hooks/protect-files.json` | [`copilot.json`](copilot.json) |

One script, [`protect-files.py`](protect-files.py), serves all three. For a Codex patch it checks every file the patch adds, updates, deletes or moves. It needs Python 3.8 or later and nothing else.

## Install

Read [`protect-files.py`](protect-files.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/protect-files/protect-files.py -o .agents/hooks/protect-files.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/protect-files/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/protect-files/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/protect-files/copilot.json -o .github/hooks/protect-files.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

## Safety

- The script reads the pending edit from stdin and, if it exists, your `.protected-paths` file. It writes nothing, starts no processes and makes no network calls.
- It fails open: input it can't parse, or a tool that isn't an edit, passes through untouched.
- It is a guardrail, not a sandbox. It sees the agent's edit tools, not shell commands such as `echo x > .env`. Pair it with [shell-guard](../shell-guard/README.md) and your agent's own permission settings.

## Limits

- Only edits made through the agent's file tools are checked. Your own edits, and package managers updating lockfiles, are never blocked.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

```bash
echo '{"tool_name":"Write","tool_input":{"file_path":".env"}}' | python3 .agents/hooks/protect-files.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests are in [`tests/protect-files`](../../tests/protect-files/test_protect_files.py).
