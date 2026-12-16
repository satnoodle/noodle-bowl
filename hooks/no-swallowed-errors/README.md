# no-swallowed-errors 🙈

Stops your coding agent from making an error go away by catching it and doing nothing. It refuses an edit that adds an `except: pass`, an empty `catch {}` block, a `.catch(() => {})`, a Go `_ = err` and their cousins. Code that already did this never blocks, and docs and examples are left alone.

## In real life

**Without it:** a sync job keeps crashing on one bad row. The agent wraps the save in `try: ... except Exception: pass`, the job goes green and the agent reports it fixed. A week later you find out half the rows never saved, and nothing ever logged why.

**With it:** the hook stops that edit and tells the agent to catch only the error it expects and log, return or re-raise it, or to stop and ask you. The real bug gets found now, not from missing data next week.

## What it blocks

An edit that adds more of one of these to a file than it had before:

| Language | Blocks | Example |
|---|---|---|
| Python | A bare `except:` or `except Exception:` (or `BaseException`) whose only body is `pass`, `...` or `continue` | `except Exception: pass` |
| Python | `suppress(Exception)` | `with suppress(Exception):` |
| JavaScript, TypeScript, Java, Kotlin, C#, PHP, Swift, Dart, Scala and more | A `catch` block with nothing but whitespace or comments in it | `catch (e) { /* ignore */ }` |
| JavaScript and TypeScript | A promise `.catch()` that drops the error | `.catch(() => {})`, `.catch(() => null)` |
| Go | Assigning `err` to the blank identifier, or an empty `if err != nil` block | `_ = err` |
| Rust | A match arm that does nothing with an error | `Err(_) => {}` |
| Ruby | A `rescue` with an empty body, and the `rescue nil` modifier | `value = fetch rescue nil` |

A narrow catch, such as `except KeyError: pass`, is a choice rather than a swallow, so Python's rule only fires on the catch-everything forms. Files under `docs`, `examples`, `samples`, `fixtures` or `testdata` folders, and file types not listed above, aren't checked.

When it blocks, the agent sees which file and what to do, for example: `no-swallowed-errors blocked an edit to src/sync.py: it adds an except that only passes, which hides the failure. Handle it: catch only the error you expect, and log it with context, return it or re-raise it. If ignoring it really is right, stop and ask the user.`

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Edit`, `Write`, `MultiEdit` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `apply_patch` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` on its edit and create tools | `.github/hooks/no-swallowed-errors.json` | [`copilot.json`](copilot.json) |

One script, [`no-swallowed-errors.py`](no-swallowed-errors.py), serves all three. For an edit it counts each pattern in the old and new text. For a whole-file write it compares against the file on disk. For a Codex patch it rebuilds the old and new text of every file from the patch, context lines included. It needs Python 3.8 or later and nothing else.

## Install

Read [`no-swallowed-errors.py`](no-swallowed-errors.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/no-swallowed-errors/no-swallowed-errors.py -o .agents/hooks/no-swallowed-errors.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/no-swallowed-errors/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/no-swallowed-errors/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/no-swallowed-errors/copilot.json -o .github/hooks/no-swallowed-errors.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

To turn it off for one session, start your agent with `NO_SWALLOWED_ERRORS_OFF=1` in its environment. The agent can't set that for itself. To keep a deliberate swallow, make the edit yourself: only the agent's edits are checked.

## Safety

- The script reads the pending edit from stdin and, for a whole-file write, the first 1 MB of the file being replaced. It writes nothing, starts no processes and makes no network calls.
- It fails open: input it can't parse, a tool that isn't an edit, or any error inside the script lets the call through untouched.
- It is a guardrail, not a sandbox. It sees the agent's edit tools, not shell commands such as `sed -i` or `cat > file`. Pair it with your linter, CI and code review.

## Limits

- It matches patterns, so a swallow written another way gets through: a catch that only returns a default value, a log line at debug level, Swift's `try?`, Rust's `.ok()` or `let _ =`, or shell's `|| true`.
- Counting is per file, so an edit that removes one swallow and adds another in the same file passes.
- Only what the agent's edit adds is checked. Swallows already in your code, and your own edits, are never flagged.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

```bash
echo '{"tool_name":"Edit","tool_input":{"file_path":"src/api.ts","old_string":"load();","new_string":"try { load(); } catch (e) {}"}}' | python3 .agents/hooks/no-swallowed-errors.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests are in [`tests/no-swallowed-errors`](../../tests/no-swallowed-errors/test_no_swallowed_errors.py).
