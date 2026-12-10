# keep-tests 🧪

Stops your coding agent from switching tests off to make a red run go green. It refuses an edit that adds a skip, focus or expected-failure marker to a test file, or that deletes or empties a test file. Skips that were already there never block.

## In real life

**Without it:** a test keeps failing, so the agent adds `@pytest.mark.skip` (or `it.skip`, or `t.Skip()`) and reports "all tests pass". The bug ships, and the skipped test sits there for months.

**With it:** the hook sees the new skip before the edit lands and tells the agent to fix the code or the test instead. If the test really should be skipped, the agent asks you, and you make that call.

## What it blocks

An edit to a test file that adds one of these, counted before and after the edit:

| Ecosystem | Markers |
|---|---|
| Jest, Vitest, Mocha, Jasmine, Playwright, Node test runner | `it.skip`, `test.only`, `describe.todo`, `test.skipIf`, `xit(`, `fdescribe(` and the like |
| pytest, unittest | `@pytest.mark.skip`, `skipif`, `xfail`, `pytest.skip()`, `@unittest.skip*`, `expectedFailure`, `self.skipTest()`, `raise SkipTest` |
| Go | `t.Skip()`, `t.Skipf()`, `t.SkipNow()` (and `b.` for benchmarks) |
| Rust | `#[ignore]` (in any `.rs` file, because Rust keeps unit tests next to the code) |
| JUnit, Kotlin | `@Disabled`, `@Ignore` |
| xUnit, NUnit | `[Fact(Skip = ...)]`, `[Theory(Skip = ...)]`, `[Ignore]` |
| RSpec | `xit`, `xdescribe`, `xcontext`, `fit` |
| PHPUnit | `markTestSkipped()`, `markTestIncomplete()` |

It also blocks a Codex patch that deletes a test file, and a whole-file write that empties one.

A file counts as a test when its name looks like one (`test_*.py`, `*_test.go`, `*.test.ts`, `*.spec.js`, `*_spec.rb`, `*Test.java`, `*Tests.cs` and so on) or it sits under a `test`, `tests`, `__tests__`, `spec`, `specs` or `testing` folder.

When it blocks, the agent sees which file and why, for example: `keep-tests blocked an edit to tests/test_api.py: it adds @pytest.mark.skip or xfail, which switches a test off or hides the others. Fix the code or the test so it passes, or ask the user to skip it themselves.`

## Works with

| Agent | Event | Config file | Snippet |
|---|---|---|---|
| Claude Code | `PreToolUse` on `Edit`, `Write`, `MultiEdit` | `.claude/settings.json` | [`claude.json`](claude.json) |
| OpenAI Codex | `PreToolUse` on `apply_patch` | `.codex/hooks.json` | [`codex.json`](codex.json) |
| GitHub Copilot (CLI and cloud agent) | `preToolUse` on its edit and create tools | `.github/hooks/keep-tests.json` | [`copilot.json`](copilot.json) |

One script, [`keep-tests.py`](keep-tests.py), serves all three. For an edit it compares the old and new text. For a whole-file write it compares against the file on disk. For a Codex patch it compares the removed and added lines of every file. It needs Python 3.8 or later and nothing else.

## Install

Read [`keep-tests.py`](keep-tests.py) first: a hook runs on every matching tool call. Then, from your repo root:

```bash
mkdir -p .agents/hooks
curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/keep-tests/keep-tests.py -o .agents/hooks/keep-tests.py
```

Then register it with each agent you use:

- **Claude Code:** merge [`claude.json`](claude.json) into `.claude/settings.json`. If you have no settings file yet: `mkdir -p .claude && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/keep-tests/claude.json -o .claude/settings.json`. Check it with `/hooks`.
- **Codex:** merge [`codex.json`](codex.json) into `.codex/hooks.json` (or `mkdir -p .codex && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/keep-tests/codex.json -o .codex/hooks.json`). Codex runs project hooks only in a trusted project, and asks you to review a new or changed hook in `/hooks` before it runs.
- **Copilot:** `mkdir -p .github/hooks && curl -fsSL https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/hooks/keep-tests/copilot.json -o .github/hooks/keep-tests.json`. The cloud agent reads it from the default branch. Copilot CLI also reads `.claude/settings.json`, so with both installed the check runs twice, which is harmless.

To turn it off for one session, start your agent with `KEEP_TESTS_OFF=1` in its environment. The agent can't set that for itself.

## Safety

- The script reads the pending edit from stdin and, for a whole-file write, the first 1 MB of the file being replaced. It writes nothing, starts no processes and makes no network calls.
- It fails open: input it can't parse, a tool that isn't an edit, or any error inside the script lets the call through untouched.
- It is a guardrail, not a sandbox. It sees the agent's edit tools, not shell commands such as `rm tests/test_api.py` or `sed -i`. Pair it with [shell-guard](../shell-guard/README.md) and your CI.

## Limits

- It looks for the markers above by pattern. A test switched off some other way, such as commenting it out, deleting its assertions or a config file that excludes it, gets through. Code review still matters.
- Your own edits are never checked, only the agent's.
- Copilot hooks run in Copilot CLI and the cloud agent. Other Copilot surfaces don't run hooks.
- On Windows, Claude Code runs hooks in Git Bash and Copilot uses the `powershell` command, which calls `python`. Make sure that resolves to Python 3.

## Test it

```bash
echo '{"tool_name":"Edit","tool_input":{"file_path":"tests/test_api.py","old_string":"def test_login():","new_string":"@pytest.mark.skip\ndef test_login():"}}' | python3 .agents/hooks/keep-tests.py; echo "exit $?"
```

It prints the reason and `exit 2`. The tests are in [`tests/keep-tests`](../../tests/keep-tests/test_keep_tests.py).
