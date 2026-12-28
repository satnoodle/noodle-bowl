# gone-means-gone

<!-- drop-in: .claude/rules/gone-means-gone.md -->

Rules that make a coding agent delete what you asked it to delete. Agents lean towards adding. Ask one to drop a rule and it may write the opposite rule. Ask it to drop a feature and you can get a comment saying the feature is gone, plus a test to prove it. These rules make deletion the default, and make every line that replaces it earn its place.

## In real life

**Without it:** your `AGENTS.md` says "never touch the `legacy/` folder". The folder was deleted last month, so you ask the agent to drop that rule. It writes, "The `legacy/` folder no longer exists. Edit files anywhere in the repo." You wanted one line fewer. You got a different line, and it now tells every future session it may edit anything.

**With it:** the line is deleted and nothing takes its place. The agent says, "Removed the `legacy/` rule. Added nothing. The changelog still mentions the folder, and I left that alone."

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/gone-means-gone.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/gone-means-gone.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent, Copilot code review |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
---
```

Use one location per agent, so the same rules don't load twice.

## The rules

```markdown
## Removing things

- When asked to remove, drop or retire something, delete it. A reader who never saw the old version shouldn't be able to tell it was there.
- Make the deletion on its own first, then read the result. Add a new line only to fix something the deletion broke: a sentence that lost its subject, a list that now skips a step, a call with nothing behind it.
- Removing a rule doesn't create its opposite. Deleting "never do X" is not permission to write "do X", and deleting a step is not a reason to write "don't do that step". Delete the line and stop.
- Leave no note about the removal in code, docs or rules files: no "removed", "no longer", "used to" or "as of March". The commit message is where that goes.
- Don't comment code out, rename it to `_old` or switch it off behind a flag. Git keeps the old version.
- Delete the tests that covered only the removed thing. Don't replace them with a test that it's gone, unless its absence is a promise in itself: an admin route that must return 404, a password that must never reach the log.
- Then search for its name, and delete what existed only for it: imports, helpers, config keys, environment variables, dependencies, docs. Leave anything something else still uses.
- Leave records alone: changelogs, release notes, decision records and migrations that have already run. If the project keeps a changelog, the removal gets a normal entry there.
- If people outside this repo may rely on it, such as a public API, a command-line flag or stored data, say so before you delete. A deprecation notice they need to read is not clutter.
- "Replace X with Y" is not a removal. Write Y, and don't mention X.
- When you finish, say what you deleted, quote any line you added and why, and list the mentions you left on purpose.
```

## Why each rule is there

- **Delete first, read second.** Writing the replacement and the deletion in one edit is how the extra line gets in. Once the file is read without it, there's usually nothing left to fix.
- **No opposite rule.** "Never X" and "always X" are both orders. Someone who drops a rule usually wants no order at all.
- **No notes about the past.** "We no longer use Redis" makes the next reader, human or agent, think about Redis. In a rules file, that line loads in every session.
- **No test that it's gone.** Such a test only fails when somebody brings the thing back on purpose. A security promise is different, because there an accident is what you're guarding against.
- **Follow the name, then stop.** A half removal leaves dead settings behind. An eager one breaks the code next door.
- **Quote what you added.** A removal should add close to nothing, so it takes you seconds to check.

## Check a removal yourself

Before you commit, list the added lines that talk about the past:

```bash
git diff HEAD | grep -niE '^\+.*(no longer|removed|used to|previously|formerly|deprecated)'
```

No output is good news. A hit isn't always wrong: "used to" also turns up in "used to sign tokens", and a changelog entry is fine. New files don't show up until you `git add` them.

## Does it matter?

It's reported, but nobody seems to have counted how often it happens.

- One [Claude Code report](https://github.com/anthropics/claude-code/issues/120792) lists five cases in two weeks. In one, "never move a task that has subtasks" was no longer wanted and came back as an instruction to move them. The person who reported it wants plain deletion to be the default too.
- Other projects are clearing up the leftovers. One [pull request](https://github.com/arthexis/arthexis/pull/76) removes tests that only checked that deleted features stayed deleted, and bans new ones. In [another repo](https://github.com/yastman/rag/issues/3484), a comment and a test table still called two modules live after they had been deleted.
- Rules files rarely shrink by themselves. [A study of 1,867 repos](https://arxiv.org/abs/2608.11095) found that the number of instructions in a file grows by 226% over its life.

## Limits

These are instructions, so an agent can still slip, and they haven't been measured. The person behind that Claude Code report already had written guidance loaded about keeping rules current, and it happened anyway. The rules above are more specific, which may help.

They cover how to remove something, not whether you should. If you don't know why a line is there, find out first: `git log -S"the exact text" -- path/to/file` shows the commits that added or removed it.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Copilot path-specific instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [AGENTS.md](https://agents.md).
