# bulk-edit-guard 🧹

Stops your coding agent from rewriting files in bulk from the shell: `sed -i` over a wildcard, an inline script that loops through a folder and saves over everything it finds, or a command that empties a file before reading it. Edits to files the agent names go through as usual.

## In real life

**Without it:** you ask the agent to rename a setting. It runs one quick find-and-replace over the whole `src` folder. The word also appears in forty other places, so forty files change, and some of them break. You find out when you read the diff, if you read all of it.

**With it:** the hook stops the command before it runs and tells the agent to list the matches first. The agent looks at the list, sees that three files hold the setting, and edits those three. The diff is short enough to check.

## What it blocks

| Rule id | Blocks | Example | Runs fine instead |
|---|---|---|---|
| `bulk-inplace` | An in-place edit (`sed -i`, `perl -pi`, `ruby -pi`, `gawk -i inplace`) over a wildcard, a command's output, `xargs`, `find -exec`, `fd -x`, a loop over any of those, or more than 5 named files. Also the PowerShell version: `Get-ChildItem`, a loop, `Get-Content`, `Set-Content` | `grep -rl old src \| xargs sed -i 's/old/new/'` | `grep -rn old src`, then `sed -i 's/old/new/' src/a.ts src/b.ts` |
| `script-rewrite` | Inline Python, Node or Ruby (`-c`, `-e` or a heredoc) that lists a folder and writes back to the same files it reads | `python3 -c "for p in Path('src').rglob('*.py'): p.write_text(p.read_text()...)"` | The same script printing its plan, or a script you keep in the repo |
| `self-overwrite` | Sending a command's output to the file it reads. The file is emptied first, so there is nothing left to read. Also `open(p, "w").write(open(p).read())` in inline Python | `sort names.txt > names.txt` | `sort names.txt > names.new && mv names.new names.txt` |

Left alone: an edit that keeps a backup (`sed -i.bak`), files under `/tmp`, formatters and codemod tools (`prettier --write`, `eslint --fix`), and scripts saved in a file.

When it blocks, the agent sees why and what to do instead, for example: `bulk-edit-guard blocked this command (self-overwrite): this empties the file before reading it, so its contents are lost. Read it first, write the result to a new file, check that, then move it into place.`

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Bash` and `PowerShell` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `Bash` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` | `.github/hooks/bulk-edit-guard.json` | [`copilot.json`](copilot.json) |

One script, [`bulk-edit-guard.py`](bulk-edit-guard.py), serves all three. It reads either payload shape and answers each agent the way it expects: exit code 2 with the reason on stderr for Claude Code and Codex, a `permissionDecision: "deny"` JSON for Copilot. It needs Python 3.8 or later and nothing else.

## Install

Read [`bulk-edit-guard.py`](bulk-edit-guard.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/bulk-edit-guard/bulk-edit-guard.py -o .agents/hooks/bulk-edit-guard.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json`. Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** copy [`copilot.json`](copilot.json) to `.github/hooks/bulk-edit-guard.json`. The cloud agent reads it from the default branch.

It pairs well with [`shell-guard`](../shell-guard/README.md), which blocks commands that delete work outright.

## Turn a rule off

When you do want a sweep, run it yourself, or set `BULK_EDIT_GUARD_ALLOW` to a comma-separated list of rule ids, for example `BULK_EDIT_GUARD_ALLOW=bulk-inplace`, in the shell you start the agent from. To drop the hook, delete its entry from the config file.

## Safety

- The script reads the tool call from stdin and prints a decision. It never runs the command or code it checks, opens no files, starts no processes and makes no network calls.
- It fails open: input it can't parse, a tool that isn't a shell, a command over 50,000 characters, or any error inside the check passes the call through untouched, so a broken hook never locks you out.
- It finishes in a fraction of a second. The config snippets give it a 10 second timeout.

## Limits

- It is a guardrail, not a sandbox. A script file the agent wrote and then ran, `bash -c "..."`, or a tool it doesn't know can still rewrite many files.
- It judges the command, not the disk. `sed -i ... src/*.ts` is blocked even when only one file matches, and a variable holding a long list of files isn't noticed.
- `script-rewrite` looks for the same variable being read and written. A script that uses two names for one path slips past.
- PowerShell gets one rule, for the folder loop. The rest of the checks read Bash-style commands.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.

## Test it

Feed it a fake tool call:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"sort a.txt > a.txt"}}' | python3 .agents/hooks/bulk-edit-guard.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests for every rule, in both payload shapes, are in [`tests/bulk-edit-guard`](../../tests/bulk-edit-guard/test_bulk_edit_guard.py).
