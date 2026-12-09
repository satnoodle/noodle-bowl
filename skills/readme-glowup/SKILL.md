---
name: readme-glowup
description: Rewrite the first screen of a README with a one-line hook, demo GIF slot, 3-command quickstart checked against the repo. Use when asked to improve, polish or rewrite a README.
license: MIT
metadata:
  author: satnoodle
---

# readme-glowup ✨

Most visitors decide in the first screen of a README and never scroll. This skill rebuilds that first screen (title, hook, demo, quickstart), moves everything else below it untouched, and proves the change with a score from 0 to 100.

What makes it different from "write me a nice README":

- **Measured.** A bundled helper scores the first screen before and after, so the gain is a number, not a vibe.
- **Nothing invented.** Every quickstart command is checked against the target repo's own manifests (npm, Python, Cargo, Make) and files. No made-up stats, badges, benchmarks or quotes.
- **Nothing lost.** It only reorders and tightens the top. Every section below the fold stays.

## In real life

**Without it:** someone lands on your project, sees three paragraphs about the architecture and a row of twelve badges, and leaves without learning what it does.

**With it:** the top of the page says what the project does in one sentence, shows a short demo, and gives three commands that really work in your repo. A score shows the change, for example 35 out of 100 before and 90 after.

## When to use

- "Make my README better", "polish the README", "punch up the intro", "rewrite the README so people get it".
- A repo gets visits but few stars, installs or issues, and the README opens with a wall of text or badges.
- Before a launch post, so the link lands on a page that converts.

## When not to use

- Writing full docs, an API reference or a tutorial. This skill only works on the first screen.
- Generating a README from nothing for an empty repo. Write a first draft, then glow it up.
- Visual banners, logos or themed SVG headers. This skill leaves art to you and only reserves a slot for a demo.

## Inputs

The README path (by default the README in the target repo's root) and read access to the repo. Python 3.9 or newer for the helper. No network needed.

## Steps

1. **Score it.** From the repo root, run the helper in this skill's `scripts/` folder and keep the output as the "before":
   ```bash
   python <this-skill>/scripts/fold_check.py README.md        # --fold 30 --min 80 --json
   ```
   | Check | Points | Passes when |
   |---|---|---|
   | `TITLE` | 20 | the README opens with an H1 |
   | `HOOK` | 20 | one sentence of 25 words or fewer sits right under the title |
   | `DEMO` | 20 | a GIF, screenshot or video sits above the fold (10 for a `glowup:demo` slot) |
   | `QUICKSTART` | 20 | a shell block with 1 to 3 commands sits above the fold |
   | `REAL` | 10 | every quickstart command names a script, target, package or file the repo has |
   | `CALM` | 10 | 4 badges or fewer, and no paragraph over 60 words, above the fold |
2. **Learn the project from the repo, not the old README.** Read the manifest (npm, Python, Cargo or Go), the entry point, the CLI help if there is one, and the examples or tests. Note: what it does, who it is for, and the one thing it does that the obvious alternative doesn't.
3. **Write the hook.** One sentence, 25 words or fewer: *what it is* + *for whom* + *the payoff*. Lead with the user's pain or gain, not the tech stack. Write three options and pick the most concrete. Bad: "A modern, blazing-fast framework for building things." Good: "Turn any folder of Markdown into a searchable docs site in one command."
4. **Build the quickstart.** At most three commands, copy-pasteable, in a `bash` block: install, run, see a result. Take each command from the repo (a real `scripts` entry, `make` target, package name or file), never from memory. If the project needs more than three steps, keep the first three that reach a visible result and link the rest.
5. **Place the demo.** If the repo already has a GIF, screenshot or video, put it straight under the hook. If not, add a slot the author can fill, so the score shows it is still missing:
   ```html
   <!-- glowup:demo: record 5 to 10 seconds of the quickstart's last command, save it as a GIF in the repo, then replace this comment with an image link to it -->
   ```
   For a CLI, suggest a recorder that scripts the session (such as a terminal recorder with a tape file) so the GIF can be re-made after changes. For a UI, one screenshot of the main screen beats a feature list.
6. **Rebuild the first screen** in this order, then everything else below it in its original order:
   1. `# Name`
   2. the hook
   3. the demo (or its slot)
   4. `## Quickstart` with the block from step 4
   5. at most 4 badges (build status, version, license); move the rest below the fold
   6. `## Why` with 3 bullets, each a concrete benefit, before the old sections
   Keep the author's voice and any required notices (license, security, code of conduct).
7. **Score it again** and fix what is still red. `REAL` must pass: a quickstart that fails on the first try costs more trust than no quickstart.
8. **Report** in exactly this shape, then show the diff for review:
   ```
   ✨ README glow-up: <before>/100 → <after>/100
   Hook: <the new sentence>
   Quickstart: <n> command(s), checked against <files>
   Demo: <present | slot added at line N>
   Moved below the fold: <sections or badges>
   Still to do: <what only the author can do, such as recording the GIF>
   ```

## Never

- Invent a command, flag, package name, star count, user count, benchmark, testimonial or badge. If you can't verify it from the repo, leave it out and say so.
- Delete a section, license, credit or security notice. Move it below the fold instead.
- Embed a remote image or tracker the author didn't already have.
- Commit or push the rewrite without the user's review. Hand over a diff or a pull request.
