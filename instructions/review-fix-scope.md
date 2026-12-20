# review-fix-scope

<!-- drop-in: .claude/rules/review-fix-scope.md -->

Rules for how a coding agent acts on review comments, from a person or from an AI reviewer. Agents tend to treat every comment as an order and every order as a reason to touch more code: a note about one null check turns into new validation layers, a rewritten helper and a renamed module. Correct code gets worse, and the next review round has more to read. These rules keep each fix as small as the comment that asked for it, let the agent push back on findings it doesn't believe, and end every round with a plain list of what changed and what didn't.

## In real life

**Without it:** an AI reviewer leaves nine comments on your parser PR. Your agent "addresses all feedback": it adds input checks for formats you never accept, wraps three functions in retries, and rewrites the tokenizer "for clarity". The diff triples, a valid file now gets rejected, and the next review round finds twelve new things to say.

**With it:** the agent fixes the two real bugs with a few lines each, answers one comment with "skipped: this input can't reach here, `load()` checks it first", asks you about a naming question, and posts a short list: 2 fixed, 1 skipped with a reason, 6 left for you. The diff stays small enough to read.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/review-fix-scope.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/review-fix-scope.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent (Copilot code review skips it, see below) |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
excludeAgent: "code-review"
---
```

`excludeAgent: "code-review"` keeps these rules away from Copilot when it is the reviewer. They are for the agent that acts on a review, not the one that writes it.

## The rules

```markdown
## Acting on review comments

- Treat each review comment, from a person or a bot, as a claim to check, not an order. Read the code it points at and decide whether it is right before you change anything.
- Fix only what the comment names. One comment, one small change, in the lines it points at. Don't rename, reformat, restructure or "clean up" nearby code on the way.
- If you aren't confident a finding is real, don't fix it. Skip it and say why in one line ("skipped: `parse()` only gets input that `load()` has already checked"). A skipped finding costs a reply; a wrong fix costs a regression.
- Don't add validation, retries, fallbacks or error handling for inputs or states that can't happen in this code. If a reviewer says "what if X is null" and X can't be null here, say where that is guaranteed instead of adding a check.
- When a comment asks for a bigger change (a redesign, a new abstraction, a different library), don't start it. Reply that it is out of scope for this PR and leave the decision to a person.
- When two comments conflict, or a comment conflicts with the original task, follow the task and ask about the conflict.
- Run the tests after the fixes. If a fix breaks a test that passed before, revert that fix and report it rather than changing the test.
- Finish each review round with a list: every comment, marked fixed (with the file and line), skipped (with the reason) or left for a person. Don't reply "addressed all feedback".
- Never resolve a review thread you didn't fix, and never resolve a person's thread at all. Let them close it.
```

## Why each rule is there

- **Check before fixing.** AI reviewers are often right about the problem and wrong about how bad it is, or about whether it can happen. An agent that fixes everything ships the reviewer's mistakes too.
- **One comment, one change.** A detailed comment tempts the agent to rewrite the whole area. Small fixes are easy to check; large ones hide new bugs.
- **Permission to skip.** Agents rarely skip a finding unless told they may. Letting them skip the ones they doubt cuts most of the fixes that break working code.
- **No guards for the impossible.** Extra checks look safe, but they reject valid input, add branches nobody tests, and invite the next review round to comment on them.
- **Big asks go to a person.** A redesign hidden inside "addressing feedback" is a new PR nobody agreed to.
- **The list.** "Addressed all feedback" can't be checked. A list with reasons can, and it shows the reviewer which comments still need them.

## Limits

These are instructions, so an agent can still over-fix, mostly when a reviewer's comment includes a full code suggestion. Keep review rounds short, ask for one round of fixes at a time, and check the diff size between rounds: a fix round that is bigger than the original change is a sign the rules were ignored.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Copilot path-specific instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [AGENTS.md](https://agents.md).
