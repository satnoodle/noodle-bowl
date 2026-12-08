# Contributing to noodle-bowl

Thanks for adding to the bowl. Every piece here is small, copyable and checked by CI.

## Add a skill

1. Copy `template/SKILL.md` to `skills/<your-skill>/SKILL.md`.
2. Name it in lowercase with hyphens (`pr-autopsy`, not `PR_Autopsy` or `helper`). The `name` field must match the folder.
3. Write the `description` as **what it does + when to use it**, in the words people actually type. Claude reads only this line when deciding whether to load the skill, so it's the most important sentence you'll write. Example: `Diagnose a failed GitHub Actions run... Use when a PR's CI is red...`
4. Fill in `When to use`, `When not to use` and `Steps`. Keep `SKILL.md` under 500 lines; put long reference material in `references/` and link it one level deep.
5. Put helper code in `scripts/` and refer to it by a path relative to the skill folder, so it still works after someone installs the skill.
6. Put tests in `tests/<your-skill>/`, not inside the skill folder, so installs stay lean.
7. Run the checks and regenerate the README table:
   ```bash
   python scripts/validate.py
   python scripts/build_index.py
   ```
8. Add a line under `## [Unreleased]` in `CHANGELOG.md`.

Your skill gets its own page on the docs site automatically, built from its `SKILL.md`. To preview it, run `npm ci && npm run dev` in `site/`.

## Add an instruction or workflow

- Instructions go in `instructions/` as a single drop-in Markdown file, with a one-line comment at the top saying where to put it.
- Workflows go in `workflows/`, must run with only the built-in `GITHUB_TOKEN`, and get a row in `workflows/README.md`.

## Pull requests

- One skill, instruction or workflow per PR.
- Label it `skill`, `instructions` or `workflow` so release notes group it.
- CI must be green. Nothing that needs a secret or a paid service.

## Releases

Maintainers bump `version` in `.claude-plugin/marketplace.json`, move `Unreleased` notes under a new `## [x.y.z] - date` heading, merge, then push the tag `vx.y.z`. The release workflow refuses a tag that doesn't match.

## License

By contributing you agree your work is released under the MIT license.
