"""Keep every agent's instruction file in step with AGENTS.md.

AGENTS.md is the single source of truth. Each tool finds it differently:

- Codex and most Copilot agent surfaces read AGENTS.md as is.
- Claude Code reads CLAUDE.md, which only imports it (`@AGENTS.md`).
- Copilot Chat in JetBrains, Visual Studio, Xcode and on github.com, and
  Copilot code review in some IDEs, read only .github/copilot-instructions.md,
  so that file is generated here as a copy.

    python scripts/sync_agent_files.py          # rewrite generated files
    python scripts/sync_agent_files.py --check  # CI: fail if anything drifted

Standard library only, so it runs on a bare Python.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"
CLAUDE = ROOT / "CLAUDE.md"
COPILOT = ROOT / ".github" / "copilot-instructions.md"
CODEX_LIMIT = 32 * 1024  # Codex's default project_doc_max_bytes
HEADER = ("<!-- Generated from AGENTS.md by scripts/sync_agent_files.py. "
          "Don't edit this file: edit AGENTS.md, then run the script. -->\n\n")
LINK = re.compile(r"(\]\()([^)\s]+)(\))")


def copilot_text(source):
    """AGENTS.md with relative links rebased from the repo root to .github/."""

    def rebase(m):
        target = m.group(2)
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith(("#", "/")):
            return m.group(0)
        return f"{m.group(1)}../{target}{m.group(3)}"

    return HEADER + LINK.sub(rebase, source)


def main(argv):
    check = "--check" in argv
    errors = []
    if not AGENTS.is_file():
        print("::error file=AGENTS.md::AGENTS.md is missing; it is the source of truth for every agent")
        return 1
    source = AGENTS.read_text(encoding="utf-8")

    size = len(source.encode("utf-8"))
    if size > CODEX_LIMIT:
        errors.append(f"::error file=AGENTS.md::AGENTS.md is {size} bytes; Codex reads only the first "
                      f"{CODEX_LIMIT} by default, so trim it")

    if not CLAUDE.is_file() or not re.search(r"^@AGENTS\.md\s*$", CLAUDE.read_text(encoding="utf-8"), re.M):
        errors.append("::error file=CLAUDE.md::CLAUDE.md must import AGENTS.md with a line that is just "
                      "'@AGENTS.md', so Claude Code reads the same rules")

    want = copilot_text(source)
    have = COPILOT.read_text(encoding="utf-8") if COPILOT.is_file() else None
    if have != want:
        if check:
            errors.append("::error file=.github/copilot-instructions.md::out of date with AGENTS.md, "
                          "run: python scripts/sync_agent_files.py")
        else:
            COPILOT.parent.mkdir(parents=True, exist_ok=True)
            COPILOT.write_text(want, encoding="utf-8")
            print("wrote .github/copilot-instructions.md")

    for e in errors:
        print(e)
    print(f"agent instruction files: {'FAIL' if errors else 'ok'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
