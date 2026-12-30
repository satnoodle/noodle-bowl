# sourced-numbers

<!-- drop-in: .claude/rules/sourced-numbers.md -->

Rules that make a coding agent say where a number came from. Agents are quick to write `timeout=30`, `MAX_RESULTS = 100` or "list at most three". Those look like decisions, but often nobody decided them. These rules ask for a source behind every limit. When there isn't one, the agent has to say it's guessing.

## In real life

**Without it:** you ask for an export of your customer list. The agent adds `LIMIT 1000` to the query "to be safe" and doesn't mention it. It works in testing, because you have 200 customers. A year later you have 1,400, and 400 of them are missing from a file that looks complete.

**With it:** the agent exports everyone, because nothing you gave it calls for a limit. If the query does need one, it tells you: "I capped this at 1,000 rows. That's a guess, not a measurement. If there are more, the export stops with an error."

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/sourced-numbers.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/sourced-numbers.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent, Copilot code review, Copilot CLI |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
---
```

Use one location per agent, so the same rules don't load twice.

## The rules

```markdown
## Numbers that decide something

These cover any number that changes what happens: limits, timeouts, retries, thresholds, tolerances, batch sizes, cache lifetimes, "at most N" in a prompt or a rule. They don't cover plain arithmetic, indexes, test inputs or layout values.

- Before you write one, name its source. Good sources: the person asked for it, a spec or a provider's documented limit, a value this project already uses for the same thing, or a measurement you ran. "It's a common default" and "it felt safe" are not sources.
- No source? First try to do without the number. Process every row, or state the goal in words: "keep it to one phone screen", not "at most five lines".
- If the code can't work without one, choose a value and mark it as a guess where it is defined, with what would settle it: `# guess: no timing data yet, set from p99 once we have it`.
- Put the source in the same place when there is one: `# provider rejects batches over 500`. Add a link if you have it.
- Reuse the project's existing value by reference. Don't type a second copy that can drift.
- A limit that drops, cuts or skips anything must say so when it is hit: an error, a log line or a "showing N of M". Never return a shortened result that looks complete.
- When someone gives you a goal, don't swap it for a number without telling them. The goal is what they agreed to.
- Don't change an existing limit just to make an error or a failing check go away. Find out what set it first.
- Never invent the evidence. Don't write "measured", "tested" or "recommended" next to a number unless you can point to the run or the page.
- When you finish, list each new or changed limit with its value and its source. Put the guesses first.
```

## Why each rule is there

- **Do without it first.** An unneeded limit is worse than an odd-looking one. It does nothing until the day there's one item too many.
- **Mark the guess in the code.** The chat is gone next month. The comment is still there when someone wonders whether 30 seconds is safe to change.
- **Say when it's hit.** A wrong limit that raises an error gets fixed the same day. A wrong limit that trims quietly can go unnoticed for years.
- **Keep the goal.** "Short enough to read on a phone" can be checked by looking at a phone. "Five lines" can be met by five very long lines.
- **Guesses first.** You can check two guesses in a minute. You won't find them yourself in a long diff.

## What it looks like in code

```python
# Before: three decisions, no reasons, and a result that hides what it cut
def recent_orders(db):
    return db.query("SELECT * FROM orders ORDER BY created DESC LIMIT 1000", timeout=30)

# After: one limit has a source, one is an honest guess, and hitting the cap is loud
MAX_ROWS = 50_000     # the finance import rejects files over 50,000 rows (their upload guide)
QUERY_TIMEOUT_S = 30  # guess: no timing data yet, set it from the slowest real run

def recent_orders(db):
    rows = db.query(
        "SELECT * FROM orders ORDER BY created DESC LIMIT ?",
        MAX_ROWS + 1,
        timeout=QUERY_TIMEOUT_S,
    )
    if len(rows) > MAX_ROWS:
        raise ValueError(f"more than {MAX_ROWS} orders; split the export by date")
    return rows
```

## Check a change yourself

List the added lines that look like a limit:

```bash
git diff HEAD | grep -niE '^\+.*(limit|max|min_|timeout|retr(y|ies)|threshold|at most|no more than|ttl|batch)[^0-9]*[0-9]'
```

For each hit, ask "why this number?" If neither the line nor the agent can answer, it's a guess. The search is rough. It misses limits spelled out as words ("at most three") or named something else, and new files don't show up until you `git add` them.

## Does it matter?

There are reports, but no count of how often it happens.

- One [Claude Code report](https://github.com/anthropics/claude-code/issues/121394) follows several made-up caps in instructions the agent wrote. Asked why "at most three", it answered, "There is no special reason for three." The report also points out the quiet damage: a fourth item gets dropped because the rule said three.
- [Another report](https://github.com/anthropics/claude-code/issues/121101), filed the same week, is about an invented load threshold that the agent passed on to its helper agents.

## Limits

- These are instructions, so an agent can still slip, and they haven't been measured on a live agent.
- A named source can be wrong or out of date. The rules make a number easy to check. They don't check it for you.
- Small scripts don't need this much care. If the comments get noisy, narrow the first paragraph of the rules to the folders where a wrong limit would hurt.
- A linter's magic-number rule does a different job. It asks for a name, and `MAX_ROWS = 1000` passes. These rules ask for a reason.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Copilot instructions support](https://docs.github.com/en/copilot/reference/custom-instructions-support), [AGENTS.md](https://agents.md).
