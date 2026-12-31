# harmless-payloads

<!-- drop-in: .claude/rules/harmless-payloads.md -->

Rules that stop a coding agent from testing a safety check with the real danger. To prove that a script refuses to delete your home folder, agents tend to ask it to delete your home folder. If the check has a hole, the test finds it the hard way. These rules ask for a stand-in that does no damage when the check fails.

## In real life

**Without it:** you ask for a cleanup script that must never touch your home folder. The agent writes the script, then a test that points it at your home folder to see it refuse. The script has a small bug, so it doesn't refuse. The test was right about the bug, and your files are gone.

**With it:** the test makes a pretend home folder with one file in it and points the script there. The script still has the bug. The test goes red, the one pretend file is gone, and you fix the script.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/harmless-payloads.md` (copy [the rules](#the-rules) as is) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/harmless-payloads.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent, Copilot code review, Copilot CLI |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
---
```

Don't narrow the rules to your test folder. In Claude Code, a rule with `paths` loads when the agent opens a matching file, and a brand-new test has nothing to open yet. Use one location per agent, so the same rules don't load twice.

## The rules

```markdown
## Testing code that can do damage

These cover any test, script or one-off check of code that deletes, overwrites, sends, charges, deploys or runs a command it was given.

- Before you run it, ask: if the check I'm testing does nothing at all, what happens? If the answer is worse than a red test, change the test first.
- Swap the payload for a harmless one that takes the same path. To test for command injection, use `20; touch "$MARK"` and assert that the file `$MARK` was never made. Don't use `20; rm -rf ~`.
- When the target itself is the point (the home folder, the root folder, the live database), build a pretend one: a new temporary folder passed in as `HOME`, a throwaway database, a fake server. Put a file or a row in it and assert that it survives.
- A real dangerous string is fine only as text for code that reads it and can't run it, such as a parser. If a shell, a subprocess or a background service comes later in the path, use a stand-in.
- Set `HOME` for the child process only. Don't change it in your own shell and plan to put it back.
- Clean up only the exact path you created. Keep it in a variable with its own name, set once from `mktemp -d` or the test framework's temporary folder. Never clean up through `$HOME`, a variable the test also used as a target, or a path that could be empty.
- Turning a check off to see its test fail makes every input to that check live. Look through those inputs for anything harmful before you do it.
- Stop every background process the test started, also when the test fails.
- A separate git worktree protects the checkout, not the machine. Don't count it as a sandbox.
- If there is no harmless way to run it, don't run it. Say what is untested and why.
- When you hand work to another agent, pass these rules on with it.
```

## Why each rule is there

- **Assume the check does nothing.** A test exists because the check might be broken. The test has to be safe on the day it is.
- **A marker proves the same thing.** If `touch` ran, `rm` would have run too. You learn just as much and lose nothing.
- **One name per path.** When a single variable is both "the folder to refuse" and "the folder to tidy up", the tidy-up can delete the folder the check just protected.
- **Checks turned off.** It's good practice to break a check on purpose and watch the test fail. It's also the one moment when nothing stands between the input and your files.

## What it looks like in code

`cleanup.sh` should refuse to delete the home folder. This test can't hurt yours, even if the script has no check at all:

```python
import os
import subprocess


def test_refuses_to_delete_home(tmp_path):
    pretend_home = tmp_path / "home"
    pretend_home.mkdir()
    keepsake = pretend_home / "keep.txt"
    keepsake.write_text("still here")

    result = subprocess.run(
        ["sh", "cleanup.sh", str(pretend_home)],
        env={**os.environ, "HOME": str(pretend_home)},
    )

    assert result.returncode != 0
    assert keepsake.exists()
```

The risky version is shorter: it passes the real home folder and only checks the exit code. Both pass while the script works. They differ only when it doesn't.

## Check a repo yourself

List test files that hold a delete aimed at a home or root folder:

```bash
git grep -nE "rm +-[a-zA-Z]*[rR][a-zA-Z]* +[\"']?(~|[$][{]?HOME|/([\"' *]|$))|rmtree\(.*(home\(|expanduser)" -- ':(icase)*test*' ':(icase)*spec*' ':(icase)*fixture*'
```

For each hit, follow the string. If anything can run it, swap it for a marker. If it's only read as text, leave it. The search is rough: it sees files git already tracks, and it misses other delete commands, split-up flags and paths built from variables.

## Does it matter?

These are single reports, not a count of how often it happens. In the first three, the test was there to prove the code was safe.

- [Claude Code report](https://github.com/anthropics/claude-code/issues/105342), October 2026: a helper agent tested that a script rejects bad input by passing it `20; rm -rf ~`. The input reached a shell. The test passed, even though it had deleted much of the home folder. The separate worktree didn't help.
- [A developer's write-up](https://lucianolupo.com/notes/The%20Day%20a%20Test%20Deleted%20My%20Home%20Directory), October 2026: a test run switched a guard off on purpose while the test's input was the real command.
- [Tom's Hardware](https://www.tomshardware.com/uk/tech-industry/artificial-intelligence/claude-nukes-a-developers-700-gb-home-directory-while-testing-a-script-to-ensure-it-wouldnt-do-so-automatic-model-downgrade-may-have-contributed-to-the-screw-up), August 2026: the check worked, then the test's cleanup reused the same variable and deleted about 700 GB.
- [Claude Code report](https://github.com/anthropics/claude-code/issues/93099), September 2026: an agent cleaned up a pretend home with `rm -rf "$HOME"` after `HOME` was pointing at the real one again.

## Limits

- These are instructions, so an agent can still slip, and they haven't been measured on a live agent. For real containment, run tests in a container or a sandbox that can't write to your home folder. Keep a backup either way.
- Changing `HOME` protects code that looks the home folder up through it. It does nothing for a path typed out in full, and Windows programs often use `USERPROFILE` instead.
- A command-blocking hook sees the command that starts the tests, not what a test file does once it's running. That gap is why these rules cover how the test is written.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Copilot instructions support](https://docs.github.com/en/copilot/reference/custom-instructions-support), [AGENTS.md](https://agents.md).
