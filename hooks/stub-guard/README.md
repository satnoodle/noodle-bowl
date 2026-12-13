# stub-guard 🚧

Stops your coding agent from handing you a placeholder and calling it done. It refuses an edit that adds a "not implemented" body, a comment standing in for real code, a "placeholder for now" admission or a made-up API key to a source file. Stubs that were already there never block, and tests, mocks, examples and docs are left alone.

## In real life

**Without it:** you ask for a payment endpoint. The agent writes the route, puts `# TODO: implement real charge` above `return {"ok": True}` and reports success. Or it rewrites a long file as `// ... rest of the code unchanged`, and the code that comment stood for is gone.

**With it:** the hook catches the placeholder before the edit lands and tells the agent to write the real code, or to stop and tell you what it couldn't build. You hear about the gap now, not in production.

## What it blocks

An edit to a source file that adds more of one of these than the file had before:

| Kind | Examples |
|---|---|
| "Not implemented" bodies | `raise NotImplementedError`, `todo!()`, `unimplemented!()`, Kotlin `TODO()`, `throw new NotImplementedException()`, `throw new Error("not implemented")`, `panic("not implemented")` |
| Comments standing in for code | `// ... rest of the code unchanged`, `# ... existing code ...`, `// rest of the class stays the same` |
| Comments admitting a stand-in | `# TODO: implement`, `// placeholder implementation`, `# mock data for now`, `// In a real app this would ...` |
| Made-up credentials | `"your-api-key-here"`, `"<your-token>"`, `"sk-xxxxxxxx"`, `"changeme"`, `"replace-me"` |

A `NotImplementedError` within a few lines of `abstract` (such as under `@abstractmethod`) is allowed, because that is how Python spells an abstract method.

Source files are the usual code extensions (Python, JavaScript and TypeScript, Go, Rust, Java, Kotlin, C#, Ruby, PHP, Swift, C and C++, Dart, Elixir, Lua, Vue, Svelte and more). Skipped: test files (`test_*.py`, `*_test.go`, `*.spec.ts`, `*Test.java` and so on) and anything under a `test`, `tests`, `spec`, `fixtures`, `mocks`, `__mocks__`, `stubs`, `examples`, `samples` or `docs` folder. Config and Markdown files aren't checked, so `.env.example` can keep its sample values.

When it blocks, the agent sees which file and what to do, for example: `stub-guard blocked an edit to src/pay.py: it adds a comment that says the code is a stand-in. Write the real code, or stop and tell the user what you couldn't build and why.`

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Edit`, `Write`, `MultiEdit` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `apply_patch` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` on its edit and create tools | `.github/hooks/stub-guard.json` | [`copilot.json`](copilot.json) |

One script, [`stub-guard.py`](stub-guard.py), serves all three. For an edit it compares the old and new text. For a whole-file write it compares against the file on disk. For a Codex patch it compares the removed and added lines of every file. It needs Python 3.8 or later and nothing else.

## Install

Read [`stub-guard.py`](stub-guard.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/stub-guard/stub-guard.py -o .agents/hooks/stub-guard.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/stub-guard/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/stub-guard/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/stub-guard/copilot.json -o .github/hooks/stub-guard.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

To turn it off for one session, for example while you sketch an interface on purpose, start your agent with `STUB_GUARD_OFF=1` in its environment. The agent can't set that for itself.

## Safety

- The script reads the pending edit from stdin and, for a whole-file write, the first 1 MB of the file being replaced. It writes nothing, starts no processes and makes no network calls.
- It fails open: input it can't parse, a tool that isn't an edit, or any error inside the script lets the call through untouched.
- It is a guardrail, not a sandbox. It sees the agent's edit tools, not shell commands such as `sed -i` or `cat > file`. Pair it with your CI and code review.

## Limits

- It matches patterns, so a stub written some other way (an empty function body, a hard-coded `return True`, a mock without a comment) gets through, and a comment that merely mentions `NotImplementedError` in prose counts as one.
- Only what the agent's edit adds is checked. Placeholders already in your code, and your own edits, are never flagged.
- It only knows the made-up credential shapes above. It is not a secret scanner: real keys need one of those.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

```bash
echo '{"tool_name":"Edit","tool_input":{"file_path":"src/pay.py","old_string":"return gateway.charge(card)","new_string":"raise NotImplementedError"}}' | python3 .agents/hooks/stub-guard.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests are in [`tests/stub-guard`](../../tests/stub-guard/test_stub_guard.py).
