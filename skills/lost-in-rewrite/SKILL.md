---
name: lost-in-rewrite
description: Find what a rewrite or port left behind and account for each item. Use when moving code to a new framework or language, replacing a module, or asked whether a migration is complete.
license: MIT
metadata:
  author: satnoodle
---

# lost-in-rewrite 🧳

A rewrite usually looks finished before it is. The new page loads, the tests pass, and the export button from the old one is simply not there. Nobody decided to drop it. In [one case study](https://arxiv.org/pdf/2608.28972) of an agent moving a legacy system, 100 of 331 checked rules and operations were missing or wrong, and most of those were just missing. This skill lists what the old code had that the new code never mentions, and the work isn't done until each item is moved, or dropped for a reason the user has seen.

## In real life

**Without it:** you ask your agent to move an old report page to your new framework. It says the page is done, and it looks right. Three weeks later someone in finance asks where "Export to CSV" went, and you find that the 40-page limit and the audit record are gone too.

**With it:** before it says "done", the agent compares the two versions and finds that nothing in the new page mentions the export button, the page limit or the audit table. It adds the first two, and tells you it left the audit record out and why, so you decide.

## When to use

- Porting a page, service or script to another framework or language.
- Replacing a module or file with a new version, including a rewrite in place.
- Someone asks "did we lose anything?" or "is the migration complete?".

## When not to use

- A small edit or a refactor with good tests. Run the tests.
- Proving that two versions compute the same result. Run both on the same inputs and compare. This skill finds missing things, not wrong ones.
- The old code is gone and isn't in git.

## Steps

1. **Read the old code first.** Before you write anything, list what it does that a search won't see: emails sent, rows filtered out, checks on a form, the order of steps, what happens on failure. Follow its imports and includes one level, because neighbours such as an import job or a notification are the easiest to lose.
2. **Write the new version.**
3. **List what's missing.** Run the helper in this skill's `scripts/` folder. Pass every old file involved, and every new file:
   ```bash
   python <this-skill>/scripts/leftovers.py list --old legacy/report.jsp --new src/report/
   ```
   For a rewrite in place, read the old version from git with `--ref main`. It looks for these, and ignores comments on both sides, so a leftover `TODO: export` doesn't count:

   | Kind | Example |
   |---|---|
   | `route` | `/api/reports/export` |
   | `setting` | an environment variable the old code read |
   | `flag` | `--dry-run` |
   | `table` | `audit_log` in a SQL string |
   | `text` | "Too many pages, narrow your search" |
   | `limit` | the 40 in `if (page > 40)` |
   | `name` | a function or class |
   | `word` | `keydown`, a form field, a status |

4. **Answer each one.** Save the template, then replace every `?`. Add a `+` line for each behaviour from step 1:
   ```bash
   python <this-skill>/scripts/leftovers.py list --old legacy/report.jsp --new src/report/ --template > .git/leftovers.txt
   ```
   ```text
   dae0a0e moved: src/report/csv.ts:12 | route: /api/reports/export (legacy/report.jsp:12)
   3a4067d dropped: the new API writes the audit row | table: audit_log (legacy/report.jsp:15)
   + moved: src/report/notify.ts | the approver gets an email
   ```
   Open the new file before you write `moved:`. If the thing isn't there, build it; don't explain it away. Renamed functions are normal and quick to answer. Texts, routes, tables and limits deserve a real look.
5. **Check the answers:**
   ```bash
   python <this-skill>/scripts/leftovers.py check .git/leftovers.txt --old legacy/report.jsp --new src/report/
   ```

   | Verdict | Meaning | Do this |
   |---|---|---|
   | `UNEXPLAINED` | Something has no answer, or `moved:` names a file that isn't in the new code | Build it or answer it |
   | `ASK_ABOUT_DROPS` | Everything is answered, and some of it was dropped | Show the user the drops and wait for a yes |
   | `ACCOUNTED_FOR` | Nothing missing without a home | Report |

6. **Report** in this shape:
   ```text
   Rewrite: legacy/report.jsp to src/report/
   Tracked 64, moved 9 under new names, added after the check: CSV export, 40-page limit
   Left out, needs your OK: audit_log row (the new API writes it)
   Not checked by running: the approver email
   ```

## Scripts

| Usage | What it does | Exit codes |
|---|---|---|
| `scripts/leftovers.py list` | Lists what the new code never mentions. `--template` prints notes to fill in, `--json` for machines | 0 listed, 2 error |
| `scripts/leftovers.py check NOTES` | Compares again and checks the notes | 0 all answered, 1 unexplained, 2 error |

The helper only reads files and git. It never runs the code it compares.

## Limits

- It matches words, not behaviour. A button that is there but does nothing counts as found, so still try the new version.
- It reads common string, comment and function styles with patterns, not a real parser. Expect some noise, and some misses in unusual languages.
- A common word or number can match somewhere unrelated in a big new folder. Pass the files that replace the old ones, not the whole repo.

## Never

- Say a port is complete while the verdict is `UNEXPLAINED`.
- Mark something `dropped:` without telling the user.
- Mention the old thing in the new code just to make the list shorter.
