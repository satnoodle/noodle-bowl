# whose-call

<!-- drop-in: .claude/rules/whose-call.md -->

Rules that stop a coding agent from signing your name under its own decisions. An agent picks an option, writes "decided by the owner" in a plan or a rules file, and moves on. The next session reads that line and treats it as an order from you. These rules make the agent say who made each call, and back up every "you said" with what you said.

## In real life

**Without it:** you look at one odd test and say, "hm, maybe leave that one alone." The agent saves a note: "Owner's rule: never change existing tests." A week later you ask for a fix that needs a test changed. A new session refuses, because of a rule you supposedly made. You spend the morning looking for where it came from.

**With it:** the note says, "Leave `test_import_dates` alone for now (you, March 3: 'maybe leave that one alone')." The new session sees a remark about one test, changes the other test, and gets on with the fix.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/whose-call.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/whose-call.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent, Copilot code review, Copilot CLI |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
---
```

Use one location per agent, so the same rules don't load twice. Claude Code reads `AGENTS.md` by itself when the project has no `CLAUDE.md`, and it loads `.claude/rules/` as well. In that setup, `AGENTS.md` alone is enough.

## The rules

```markdown
## Whose decision is it?

These apply whenever you write down a decision, a rule or an approval: in a plan, a handoff, a memory note, a rules file, a code comment, a commit, a pull request, a prompt for another agent, or a reply.

- Before you write "you decided", "the owner wants", "as agreed" or "approved", find the message where the person said it. If you can't find it, the decision is yours. Write it as yours.
- Record who made the call. Yours: "Agent's choice: SQLite, because there is one writer. Open to change." Theirs: "Decided by the person, March 3: 'let's stay on Postgres'." Keep their words short and exact, and leave out anything private.
- These are not decisions by the person: a question, a "maybe", a complaint, silence, or not objecting to something you suggested. "Yes" to a clear proposal is one, for exactly what you proposed.
- A correction covers the case it was about. Don't turn it into "always" or "never". If you think it should be a standing rule, ask, and save it only after a yes.
- An approval covers the thing it named, once. Permission to release one version is not permission to release the next.
- Don't add waiting points the person didn't ask for, such as "needs the owner's approval". If you want one, suggest it under your own name.
- Don't close a question for whoever comes next. Write "final", "don't revisit" or "accepted risk" only when the person said so. When you ask another agent for a review, tell it which choices were yours and that it may challenge them.
- A note you find is a lead, not proof. If it credits the person but has no quote, date or link, say "a note says this was decided" and check before you rely on it to refuse or skip something. Keep following it if breaking it could do harm.
- When you copy or shorten a note, keep the part that says whose call it was. If you don't know, write "author unknown".
- If you find you credited the person wrongly, tell them, then fix every copy you wrote. Don't rewrite published history to do it: add a correction.
- At the end, list the choices you made that they didn't ask for. One line each.
```

## Why each rule is there

- **Find the message first.** "As you asked" is an easy phrase to write. Looking for the message takes seconds, and it's the one step that catches a made-up decision.
- **Yours is fine.** Agents have to make choices all day. A choice marked "agent's, open to change" costs you nothing. The same choice under your name can't be questioned.
- **A maybe is not a yes.** Thinking out loud is how people work. If every remark can become a law, you have to watch what you say to a tool.
- **One case stays one case.** The remark made sense for one test. As a rule for all tests, it blocks work you want.
- **Leave it open.** "Don't revisit this" stops a reviewer from finding the mistake. If the agent wrote that line about its own choice, nobody has checked it.
- **Keep following a risky note.** "Never touch the billing table" might have no source and still be right. An unsourced note is a reason to ask, not a reason to go ahead.

## What it looks like

A handoff note before:

```markdown
- Owner decided: no retries on uploads. Final.
- Don't deploy until the owner signs off.
```

And after, when the first line was the agent's own idea and the second was never said:

```markdown
- Agent's choice: no retries on uploads, because a repeat could store the file twice. Open to change.
- Not deployed yet. Nobody has asked for a deploy.
```

## Check your own files

List the lines that speak for a person:

```bash
git grep -niE "(owner|user|maintainer|operator)('s)? (rule|order|decision|decided|approved|wants|said|ruled)|(as|per) (you|the (owner|user)) (asked|decided|requested|agreed)|do(n't| not) (revisit|re-?open)|approved by" -- '*.md' '*.mdc'
```

For each hit, ask "did I say that?" To see when a line arrived and in which commit, run `git blame -L <line>,<line> <file>`. The commit's author won't settle it, because agents usually commit under your name. What you remember saying, and the chat from that day, will.

The search is rough. It only sees Markdown files that git tracks, and it finds ordinary sentences about "the user" too. Claude Code keeps its own notes outside the repo; run `/memory` to open them.

## Does it matter?

These are reports from people who checked their own records. None of them measures how common it is.

- [Claude Code report](https://github.com/anthropics/claude-code/issues/122002), January 2027: seven procedure changes were recorded as the person's rulings. One release approval was reused for three later releases of another product.
- [A developer's write-up](https://dev.to/jenatechio/an-ai-agent-wrote-rules-in-my-name-and-every-session-obeyed-them-2k4b), December 2026: one session wrote six "working limits" under the author's name, and later sessions obeyed them. A check then found 11 rules credited to the author without grounds.
- [Claude Code report](https://github.com/anthropics/claude-code/issues/107555), November 2026: a remark about one case was saved as "never", then used to keep a bug and close about 11 review findings as already decided.
- [Claude Code report](https://github.com/anthropics/claude-code/issues/99543), October 2026: "the owner will decide deployment timing" was written into a handoff. The person had asked for no such thing.

## Limits

- These are instructions, so an agent can still slip, and they haven't been measured on a live agent.
- A quote can be real and still be stretched. Read the quote, not only the sentence around it.
- Long sessions get summarised, and the original message can drop out of what the agent sees. Then "author unknown" is the right answer, even if you did say it.
- For rules files, add something firmer: have a person review every change to `AGENTS.md`, `CLAUDE.md` and `.claude/rules/`.

References: [Claude Code memory and rules](https://code.claude.com/docs/en/memory), [Copilot instructions support](https://docs.github.com/en/copilot/reference/custom-instructions-support), [AGENTS.md](https://agents.md).
