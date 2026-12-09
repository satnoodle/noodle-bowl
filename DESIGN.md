# DESIGN.md: noodle-bowl docs site

The docs site wears the shared satnoodle look: cream paper with a dot grid, thick espresso ink, hard offset shadows and tilted stickers. The full rules (tokens, components, do and don't, accessibility) live in the satnoodle design system, `satnoodle/noodle-design`, in its `DESIGN.md` and living style guide.

## How the site uses it

- `site/src/styles/noodle-tokens.css` is a synced copy of the design tokens. Starlight loads it first (`customCss` in `site/astro.config.mjs`). **Never edit it here.** Change the tokens in the design system, run its `scripts/sync.py`, and open a PR with the new copy. CI runs `scripts/check_tokens.py`, which fails on hand edits.
- `site/src/styles/noodle.css` maps the tokens onto Starlight and styles the custom components. It uses only `var(--nd-*)` for colours, lines, radii, shadows and fonts. The `--sl-color-*` greys and accents at the top are the Starlight adapter and stay there, inside an `nd-allow-start` / `nd-allow-end` comment block.
- `site/public/favicon.svg` and `site/src/assets/bowl.svg` are synced brand assets, hashed in `noodle-design.lock.json`. The inline bowl in `Hero.astro` uses palette colours only.
- CI runs `scripts/check_design.py` (synced, never edit here). It fails on raw colours or fonts in styles, undefined tokens, blurred shadows, off-palette colours in components or SVG, and edited brand assets. Only a third-party theme adapter may sit in an `nd-allow` block, with a reason.
- Themes: Starlight sets `data-theme="dark"` or `"light"` on `<html>`, and the tokens follow it.

## Components on the site

| Here | Design system name |
|---|---|
| `.nb-btn`, `.nb-btn-hot` | button, hot button |
| `.nb-release` + `.nb-steam-dot` | kicker with live dot |
| `.nb-count`, `.nb-tag`, `.nb-chip` | sticker, chip |
| `.nb-card`, `.nb-panel` | surface card, tone card |
| `.nb-panel-n`, `.nb-kitchen li::before` | section number |
| `.nb-marquee` | ticker band |
| `.nb-bowl` | the noodle bowl |
| Starlight asides, code frames, tables | callout, code block, table |
| Header, sidebar current page | nav, current item |

## Site rules

- Yellow = skills, pink = instructions, green = workflows, everywhere: counts, panels, chips.
- Docs h2s get the red wavy underline. Every heading is weight 900.
- One hot button per view. White on red only for large or bold display text.
- Anything that loops stops under `prefers-reduced-motion`.
- The site follows the same public-safe rules as the rest of this repo.
