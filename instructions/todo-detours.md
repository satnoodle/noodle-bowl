# todo-detours

<!-- drop-in: .claude/rules/todo-detours.md -->

Rules for what a coding agent does when it reads an old `TODO`, `FIXME` or ticket number on the way to something else. To a person it's scenery. To an agent it can look like work, so it opens the ticket, reads the history and sometimes "fixes" code you never mentioned. These rules keep such notes as background, keep the warnings inside them, and give the agent one place to mention what it saw: a short list at the end.

## In real life

**Without it:** you ask for a one-line change to the upload size limit. The file has `// TODO(#412): drop this once the new encoder ships`. The agent goes looking for #412, decides the encoder has shipped, and rewrites the encoding path. The ticket was closed two years ago as "won't do", and you now have forty lines to review for a one-line ask.

**With it:** the agent changes the limit and stops. Its reply ends with "Seen, not touched: `upload.ts:88` TODO for #412, about removing the old encoder." You decide if that's worth a task.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/todo-detours.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/todo-detours.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent (Copilot code review skips it, see below) |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
excludeAgent: "code-review"
---
```

`excludeAgent: "code-review"` leaves Copilot's reviewer out, because the rules are for the agent writing the change. Use one location per agent, so the same rules don't load twice.

## The rules

```markdown
## Old TODOs and ticket numbers in the code

- A `TODO`, `FIXME`, `HACK` or ticket number you come across while reading is information about the code, not a request. Your task is what the user asked for.
- Don't open the ticket, search its history or start the work it describes, unless the user named it or you can't finish the task without knowing the answer. In that case look up that one thing, then go back to the task.
- Do read what the note says about the lines you are changing. "Keep this order, the driver needs it" is a constraint even when it sits behind a `TODO`. Follow it, or say why it no longer applies.
- If your change does what the note asked for, remove the note in the same change and say so. If it does only part of it, reword the note to cover what is left.
- Leave every other note as you found it. Don't delete, reword or renumber it, even if its ticket is closed: the ticket can be finished while the warning still holds.
- Don't take a note as proof of how things are now. It was true when someone wrote it. Check the code before you rely on it.
- If a note you passed looks out of date or risky, add it to the end of your reply under "Seen, not touched", with the file, the line and one sentence. Three at most. Leave the heading out if there is nothing to say.
- When the user does ask you to work through TODOs, these limits are off for the ones they named. Check that each is still wanted before you build it.
```

## Why each rule is there

- **Information, not a request.** A comment that starts with a verb reads like an instruction. Saying plainly whose instructions count settles it before the agent starts exploring.
- **One lookup, then back.** Sometimes the ticket really does hold the missing piece. The rule allows that and closes the door behind it.
- **Keep the constraint.** "Ignore TODOs" would be simpler and worse. Many of them carry the only record of why a strange line exists.
- **Clean up only your own.** A note your change has answered is wrong from that moment on. A note you walked past needs someone who knows the history.
- **Seen, not touched.** An agent with nowhere to put a finding tends to act on it. A capped list gives it somewhere to go and costs you a few seconds to read.

## Does it matter?

Google looked at how its own coding agents react to bug numbers in `TODO` and `FIXME` comments ([Agent Distraction](https://developers.googleblog.com/en/agent-distraction/), November 2026). Agents ignored the comment 94% of the time. In the other 6% they acted on the bug, mostly without being asked, and about four in ten of those unprompted detours led to a bug that was already closed. Sessions with a detour took 70% more steps and 77% more tokens. So it's rare per comment and expensive when it happens, which adds up in a codebase full of old notes. The study measured the problem, not these rules.

## Limits

These are instructions, so an agent can still wander off, mostly when the note sits right next to the line it is editing. The lasting fix is fewer dead notes: have a person check old ones against their tickets now and then, and write warnings as `NOTE:` or `WARNING:` so that `TODO` only ever means work.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Copilot path-specific instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [AGENTS.md](https://agents.md).
