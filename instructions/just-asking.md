# just-asking

<!-- drop-in: .claude/rules/just-asking.md -->

Rules that make a coding agent answer a question before it does anything about it. You ask "why is this cached twice?" because you want to know. The agent hears a complaint, removes one of the caches, runs the tests and commits. These rules teach it to tell a question from a request, to look things up without changing them, and to offer the fix instead of making it.

## In real life

**Without it:** you're reading the new rate limiter and ask, "why is the limit 50 and not 100?" The agent takes that as a hint, changes it to 100, updates two tests and commits. The 50 was there because a partner's API cuts you off above it. You wanted to know that, and now it's gone.

**With it:** the agent says "Because the partner API rejects more than 60 calls a minute; it's noted in `limits.ts:12`." It adds, "I can make it configurable if you like." Nothing has changed on disk, and the next move is yours.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/just-asking.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/just-asking.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent (Copilot code review skips it, see below) |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
excludeAgent: "code-review"
---
```

`excludeAgent: "code-review"` leaves Copilot's reviewer out, because it doesn't take requests. Use one location per agent, so the same rules don't load twice.

## The rules

```markdown
## Questions and requests

- Before your first tool call, decide what the latest message is: a question, a request, or both. Judge the message itself. Earlier approvals don't carry over to it.
- A question asks for information: "why does this retry?", "is that safe?", "what would it take to drop Redis?", "how can this be fixed?". Answer it. Don't edit files, install anything, commit, push or change any setting.
- A request can be worded as a question: "can you rename this?", "could you fix the typo?", "why don't you add a test?". When the natural reply is "sure" and then doing it, do it.
- If the message has both, answer the question first, then do only the part that was requested. If the answer could change whether the request still makes sense, stop after the answer.
- If you truly can't tell, treat it as a question: answer it, and end with one line offering the change. A wrong answer costs one more message; a wrong edit has to be found and undone.
- To answer, you may read files, search, and run commands that change nothing. If you can only find out by running something that writes, deploys or costs money, say so and ask.
- Put the answer in the first sentence. Then give the evidence, such as a file and line. If you don't know, say that and say how you would find out.
- "Why did you do it that way?" asks for your reason. Give it. Don't apologise and undo the work, and don't defend it if it was wrong: say so and offer the fix.
- If a question arrives in the middle of a task, answer it before your next edit. Then carry on with the task, unless the question casts doubt on what you are about to do; in that case wait.
- If you find a bug while answering, report it with its file and line. Finding it isn't permission to fix it.
```

## Why each rule is there

- **Judge this message alone.** A run of "yes, go ahead" teaches the agent that every message is a go-ahead. The slip tends to come right after such a run.
- **"Can you" still means "please".** A blunt "never act on a question mark" would make the agent annoying in a new way. The test is what a helpful colleague would do on hearing it.
- **Lean towards answering.** The two mistakes don't cost the same, so a tie goes to the cheap one.
- **Looking is allowed.** A good answer often needs a search or a log. The line is drawn at changing things, not at using tools.
- **"Why" is not "undo".** Agents often read a request for reasons as disapproval and reverse a decision that was fine.
- **Report the bug, don't fix it.** You may already know about it, or want it in a separate change.

## Does it matter?

People keep reporting it. In one [Claude Code issue](https://github.com/anthropics/claude-code/issues/79669), a clarifying question in the middle of a run of approved tasks was answered with a finished, committed change. In [another](https://github.com/anthropics/claude-code/issues/106062), "how can this be fixed?" led to an attempted edit, a commit and a push. Neither report says how often it happens, and these rules haven't been measured.

## Limits

These are instructions, so an agent can still slip. One [report](https://github.com/anthropics/claude-code/issues/99086) describes it happening with a one-line rule against it already loaded. The rules above are more specific, which may help, but they can't guarantee it. When a stray edit would really hurt, change the mode as well:

| Agent | For questions, use |
|---|---|
| Claude Code | Plan mode: start the message with `/plan`, or press `Shift+Tab` until it shows. It holds back file edits until you approve; shell commands can still change files in some setups. |
| Codex CLI | Read Only, picked from `/permissions`. |
| Copilot in your editor | Ask in the chat mode picker, instead of Agent. |

If the agent has already made the change, ask your question again before you undo anything. The answer may tell you whether to keep it.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Claude Code permission modes](https://code.claude.com/docs/en/permission-modes), [Codex commands](https://developers.openai.com/codex/cli/slash-commands), [Copilot chat modes](https://docs.github.com/en/copilot/how-tos/chat-with-copilot/chat-in-ide), [Copilot path-specific instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [AGENTS.md](https://agents.md).
