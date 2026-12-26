# paid-loops

<!-- drop-in: .github/instructions/paid-loops.instructions.md -->

Rules for the scripts a coding agent writes that call a paid API many times: geocode every address, summarise every ticket, generate an image per product. A loop like that can bill you for hours without looking broken. These rules make the agent write one that always ends, never pays twice for the same item, and stops when the account is refused.

## In real life

**Without it:** you ask for a script that looks up 400 shops on a maps API. One search keeps handing back a "next page" link with nothing on the page, so the script keeps asking. It's quiet, so it looks busy. By morning it has made thousands of paid calls for that one search.

**With it:** the script first prints "400 shops, at most 450 calls" and waits for you to run it with `--go`. An empty page ends that search. If something else goes wrong, it stops at 450 calls, and the results you already paid for are on disk.

## Where it goes

| Agent | File | What reads it |
|---|---|---|
| GitHub Copilot | `.github/instructions/paid-loops.instructions.md`, with the frontmatter below above [the rules](#the-rules) | Copilot cloud agent, and Copilot code review, which can then point out a loop with no limit |
| Claude Code | `.claude/rules/paid-loops.md` (copy [the rules](#the-rules) as is) | Claude Code |
| Codex and other agents | Paste [the rules](#the-rules) into `AGENTS.md` | Codex and other agents that read `AGENTS.md` |

For the Copilot file, start with this and change the folders to where your scripts live:

```markdown
---
applyTo: "scripts/**,jobs/**,batch/**,pipelines/**"
---
```

For Claude Code, leave out `paths` frontmatter. A rule with `paths` loads once Claude touches a matching file, which can be too late for a script it is writing from scratch.

## The rules

```markdown
## Scripts that call a paid API in a loop

These apply to any script that sends more than a handful of requests to a service that bills per call, token, image or minute.

- Give every run a maximum number of calls, as a constant near the top. Count every request, retries included, and stop when the count reaches it. "Until there is no more data" is not a limit.
- End a paged search when a page comes back empty or repeats a page token, even if the service offers another page.
- Without a flag such as `--go`, only print how many items are waiting and the most calls the run can make. Send nothing.
- Save each result to disk as soon as it arrives. On the next run, skip what is already saved.
- Write down each attempt before sending it, so a crash still counts. After 3 attempts, leave the item out and list it at the end. Never pick work by "has no result yet" alone: an item that always fails would be paid for on every run.
- Tell "slow down" apart from "you can't pay". On a rate limit, wait as long as the service asks, then retry. On a refused account (no balance, spending limit reached, bad key, locked), stop the whole run. The status code may not be enough, because some services send 429 for both, so read the error code in the body.
- Check the outcome, not only the exception. A job can be accepted, billed and then fail. After 3 failures in a row, stop.
- A spending limit in the code must stop the run. Switching to a cheaper model or a slower pace still spends.
- Print one line of progress at least every 25 calls, with calls made, items done and items failed. Flush it, and don't pipe the run through `tail` or anything else that holds output back until the end.
- Test the loop against a fake client before the first real call: one that never runs out of pages, one that always fails, and one that refuses the account halfway.
- When you hand over the script, say what the call limit is, and remind the user to set a hard limit with the provider too.
```

## A loop that follows them

You don't need to install this. It shows the shape in Python, with nothing but the standard library. `call_api` is yours: it raises `AccountRefused` when the service says the account can't pay.

```python
import json
import os
import sys

MAX_CALLS = 450       # hard stop for one run
MAX_ATTEMPTS = 3      # per item, across all runs
MAX_FAILS_IN_A_ROW = 3


class AccountRefused(Exception):
    """No balance, spending limit reached, bad key or locked account."""


def read_ledger(path):
    done, attempts = set(), {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                if row["event"] == "sending":
                    attempts[row["item"]] = attempts.get(row["item"], 0) + 1
                elif row["event"] == "refused":  # not the item's fault
                    attempts[row["item"]] -= 1
                elif row["event"] == "done":
                    done.add(row["item"])
    return done, attempts


def run(items, call_api, ledger="paid_calls.jsonl", go=False):
    done, attempts = read_ledger(ledger)
    left = [i for i in items if i not in done]
    todo = [i for i in left if attempts.get(i, 0) < MAX_ATTEMPTS]
    print(f"{len(todo)} to send, at most {min(len(todo), MAX_CALLS)} calls this run")
    print("given up on:", [i for i in left if i not in todo] or "none", flush=True)
    if not go:
        return "dry run"

    ok = bad = fails = 0
    with open(ledger, "a", encoding="utf-8") as fh:
        def note(event, item, **extra):
            fh.write(json.dumps({"event": event, "item": item, **extra}) + "\n")
            fh.flush()

        for calls, item in enumerate(todo):
            if calls >= MAX_CALLS:
                return "call limit"
            if calls and calls % 25 == 0:
                print(f"{calls} calls, {ok} done, {bad} failed", flush=True)
            note("sending", item)       # before the call, so a crash still counts
            try:
                result = call_api(item)  # one request; must raise if the job failed
            except AccountRefused as err:
                note("refused", item, error=str(err))
                return "account refused"
            except Exception as err:
                note("failed", item, error=str(err))
                bad += 1
                fails += 1
                if fails >= MAX_FAILS_IN_A_ROW:
                    return "too many failures in a row"
                continue
            note("done", item, result=result)
            ok += 1
            fails = 0
    return "finished"


if __name__ == "__main__":
    # replace load_items and call_api with your own
    print(run(load_items(), call_api, go="--go" in sys.argv))
```

A failed item isn't retried straight away. The next run picks it up, until it has had three attempts.

## Does it matter?

Three public reports describe the same kind of script, each with a different hole:

- [A paged search that never ended](https://github.com/anthropics/claude-code/issues/76938): 15,861 requests over about 13 hours, roughly $245 of usage, covered by promotional credits. The output went through `tail`, so nothing showed.
- [The same record billed on every run](https://github.com/anthropics/claude-code/issues/91682): failures weren't recorded, so the record was picked again each time. The spending guard moved to a cheaper tier instead of stopping. About $50.
- [A batch that kept going after the account was locked](https://github.com/anthropics/claude-code/issues/91962): 11 more items were sent, and all of them failed.

They are one-off reports. They don't show how often this happens. The example loop above is tested, but the rules haven't been measured on a live agent.

## Limits

- An agent can ignore instructions. The limit that holds is the one at the provider, so set that first. Check that it really blocks: a Google Cloud budget, for example, [only sends alerts](https://developers.google.com/maps/billing-and-pricing/manage-costs), and you cap usage with a quota.
- The rules cap calls, not money. Prices change and free tiers run out, so work out the cost from the provider's current price page before you use `--go`.
- They say nothing about whether the agent may spend at all. If it should ask you first, add that rule too.
- The example sends one request at a time. A parallel version needs one shared counter, or each worker gets its own limit.

References: [Copilot path-specific instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [Claude Code rules](https://code.claude.com/docs/en/memory), [AGENTS.md](https://agents.md), [OpenAI error codes](https://developers.openai.com/api/docs/guides/error-codes) (billing and rate limits both use 429).
