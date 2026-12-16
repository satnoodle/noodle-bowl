# no-silent-fallbacks

<!-- drop-in: .claude/rules/no-silent-fallbacks.md -->

Rules that stop a coding agent from hiding failures to make a task look done. Agents under pressure to finish tend to wrap the failing line in a catch-all, return a made-up default, or quietly switch to a simpler code path. The tests go green, and the bug ships. These rules tell the agent to let errors surface, and to tell you when something it built doesn't work yet.

## In real life

**Without it:** you ask your agent to wire up the new pricing API. The call fails, so the agent wraps it in `try`/`except`, returns last month's prices from a hard-coded dict, and reports "done, tests pass". You find out a week later.

**With it:** the agent leaves the error alone, adds the context it knows ("pricing API returned 401 for region eu"), and tells you the API key is missing. Nothing pretends to work.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| Claude Code | `.claude/rules/no-silent-fallbacks.md` (copy [the rules](#the-rules) as is; no `paths` frontmatter, so it loads in every session) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex, Copilot cloud agent and CLI, and other agents that read `AGENTS.md` |
| GitHub Copilot | `.github/instructions/no-silent-fallbacks.instructions.md`, with the frontmatter below above the rules | Copilot cloud agent, Copilot code review, Copilot CLI, VS Code |

For the Copilot file, start with:

```markdown
---
applyTo: "**"
---
```

## The rules

```markdown
## Errors and fallbacks

- A failure you can't fix is a result to report, not a problem to hide. Say what failed, where, and what you tried.
- Never catch an error just to make it go away. No empty `catch {}`, no `except: pass`, no `except Exception` that only logs and carries on, no `_ = err` in Go, no `|| true` or `2>/dev/null` added to get a script past a failing step.
- Catch an error only where you can do something useful with it: retry a call that is known to be flaky, turn it into a clear message for the user, or clean up and re-raise. When you re-raise, keep the original error (`raise ... from err`, `cause`, `%w`) and add what you know.
- Never return a made-up value in place of a real one: no hard-coded sample data, empty lists, zeros, `None` or "unknown" standing in for a result that failed to load. If a default is part of the spec, name the spec line in a comment.
- When asked to build a specific approach, build that approach. Don't add a simpler backup path that runs when the real one fails, unless the user asked for one. If the real one can't work, stop and say why.
- Don't add retries, timeouts or feature flags to route around an error you haven't explained. Find the cause first.
- Never edit a test so it accepts the fallback (loosening an assertion, catching the exception in the test, adding a skip). A red test that tells the truth beats a green one that doesn't.
- When you finish, list anything that still fails or that you stubbed, even if the tests pass.
```

## Why each rule is there

- **Report, don't hide.** The agent's goal is "make it work", and the cheapest way to look like it works is to stop the error from showing. Making the report the expected outcome removes that pull.
- **Catch only with a plan.** A catch block is fine when it does real work. The ones that hurt are the ones that exist only so the program keeps going.
- **No stand-in values.** A default that looks like real data is worse than a crash, because nobody notices it.
- **Build what was asked.** A backup path means a benchmark or demo can end up running the toy version without anyone knowing.
- **Tests stay honest.** Changing the test to match the fallback is the same hiding, one level up.

## Limits

These are instructions, so an agent can still ignore them under pressure, mostly late in a long session. Pair them with code review that looks for new catch blocks and defaults, and with a linter rule your stack already has (for example `no-empty` in ESLint, `E722` and `BLE001` in Ruff, `errcheck` in Go) so the most common forms fail CI.

References: [Claude Code rules](https://code.claude.com/docs/en/memory), [Copilot path-specific instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions), [AGENTS.md](https://agents.md).
