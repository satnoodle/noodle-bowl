# Project rules

## Style
- Use Prettier with single quotes.
- Write clean code and follow best practices.
- Always use single quotes with Prettier.

## Workflow
- Run the tests before you commit.
- Never edit `src/generated/api.ts` by hand because it is regenerated on build.
- Never run `npm publish` from a laptop.
- API handlers live in `src/handlers/` and helpers in `src/util.ts`.
- Prefer small PRs so review stays fast.

```bash
- this bullet is inside a code fence and must be ignored
```
