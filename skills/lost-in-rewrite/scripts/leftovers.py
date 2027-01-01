#!/usr/bin/env python3
"""List what old code had that its rewrite never mentions, and check that each one is explained.

    leftovers.py list  --old legacy/report.jsp --new src/report/
    leftovers.py list  --old src/report.py --new src/report.py --ref main --template
    leftovers.py check NOTES --old legacy/report.jsp --new src/report/

Reads files (and git, with --ref). Never writes, and never runs the code it reads.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", "target", "__pycache__", ".venv", "venv"}
SKIP_EXT = {".md", ".lock", ".map", ".svg", ".png", ".jpg", ".gif", ".ico", ".pdf", ".zip", ".jar", ".pyc"}
HASH_EXT = {".py", ".rb", ".sh", ".pl", ".r", ".ex", ".exs", ".yml", ".yaml", ".toml"}
MARKUP_EXT = {".html", ".htm", ".jsp", ".jspx", ".php", ".erb", ".cshtml", ".aspx", ".vue", ".svelte", ".jsx", ".tsx", ".xml", ".hbs", ".ejs"}
MAX_BYTES = 2_000_000

STRING = (r'"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|`(?:\\.|[^`\\])*`'
          r'|"(?:\\.|[^"\\\n])*"|(?<![A-Za-z0-9_])[rbfuRBFU]{0,2}\'(?:\\.|[^\'\\\n])*\'')
COMMENTS = {
    "hash": r"(?<![^\s;])\#[^\n]*",
    "sql": r"--[^\n]*|/\*.*?\*/",
    "slash": r"/\*.*?\*/|(?<!:)//[^\n]*|<!--.*?-->|<%--.*?--%>",
}
NAMES = [
    re.compile(r"\b(?:def|function|func|fn|sub|class|interface|struct)\s+(?:\([^)\n]*\)\s*)?([A-Za-z_]\w*)"),
    re.compile(r"\b(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?(?:function\b|\([^)\n]*\)\s*=>|\w+\s*=>)"),
    re.compile(r"\b(?:public|private|protected|internal)\s+(?:[\w<>\[\],.?]+\s+)+([A-Za-z_]\w*)\s*\("),
]
SETTING = re.compile(r"""(?:process\.env\.|import\.meta\.env\.|getenv\(\s*["']|environ(?:\.get\(|\[)\s*["']|ENV(?:\.fetch\(|\[)\s*["']|process\.env\[\s*["'])([A-Za-z_]\w*)""")
LIMIT = re.compile(r"(?:[<>]=?|[=!]==?|\b[A-Z][A-Z0-9_]{2,}\s*[:=])\s*(\d[\d_]*(?:\.\d+)?)\b")
TABLE = re.compile(r"\b(?:from|join|into|update)\s+[\"`\[]?([A-Za-z_][\w.]*)", re.I)
SQL = re.compile(r"^\s*(?:select|insert|update|delete|merge|with)\s.*\b(?:from|into|set|select)\b", re.I | re.S)
HOLE = re.compile(r"\$\{[^}]*\}|\{\{[^}]*\}\}|\{[^}]*\}|<%.*?%>|%[sd]|#\{[^}]*\}")
HOST = re.compile(r"^(?:\$\{[^}]*\}|\{[^}]*\}|https?://[^/\s]+)(?=/)")
ORDER = ["route", "setting", "flag", "table", "text", "limit", "name", "word"]


def squash(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def words(text):
    return " ".join(re.findall(r"\w+", text.lower()))


def route_key(text):
    parts = text.split("?")[0].rstrip("/").split("/")
    return "/".join("*" if re.search(r"[:{<\[$*]", part) else part.lower() for part in parts)


def read_files(paths, ref=None):
    """Yield (path, text) for each source file under paths, from disk or from a git ref."""
    for given in paths:
        if ref:
            listing = git("ls-tree", "-r", "-z", "--name-only", ref, "--", given)
            names = [name for name in listing.split("\0") if name]
        else:
            root = pathlib.Path(given)
            if not root.exists():
                raise SystemExit2(f"no such path: {given}")
            names = [str(p) for p in sorted(root.rglob("*")) if p.is_file()] if root.is_dir() else [given]
        if not names:
            raise SystemExit2(f"nothing to read at {given}" + (f" in {ref}" if ref else ""))
        for name in names:
            path = pathlib.PurePath(name)
            inside = path.relative_to(given).parts if name != given else ()
            if path.suffix.lower() in SKIP_EXT or SKIP_DIRS & set(inside):
                continue
            data = git("show", f"{ref}:./{name}", raw=True) if ref else pathlib.Path(name).read_bytes()
            if b"\0" in data[:8000] or len(data) > MAX_BYTES:
                print(f"skipped (binary or too big): {name}", file=sys.stderr)
                continue
            yield name, data.decode("utf-8", "replace")


class SystemExit2(Exception):
    """A usage problem: reported on stderr with exit code 2."""


def git(*args, raw=False):
    done = subprocess.run(["git", *args], capture_output=True)
    if done.returncode:
        raise SystemExit2(done.stderr.decode("utf-8", "replace").strip() or "git failed")
    return done.stdout if raw else done.stdout.decode("utf-8", "replace")


def split_source(name, text):
    """Return (code without comments, [(offset, string)]), keeping offsets so line numbers hold."""
    ext = pathlib.PurePath(name).suffix.lower()
    style = "hash" if ext in HASH_EXT else "sql" if ext == ".sql" else "slash"
    strings = []

    def visit(match):
        if match.lastgroup == "comment":
            return re.sub(r"[^\n]", " ", match.group())
        body = re.sub(r"^[rbfuRBFU]{0,2}(\"\"\"|'''|[\"'`])", "", match.group())
        strings.append((match.start(), re.sub(r"(\"\"\"|'''|[\"'`])$", "", body)))
        return match.group()

    code = re.sub(f"(?P<string>{STRING})|(?P<comment>{COMMENTS[style]})", visit, text, flags=re.S)
    if ext in MARKUP_EXT:
        strings += [(m.start(1), m.group(1)) for m in re.finditer(r">([^<>{}]*[A-Za-z][^<>{}]*)<", code)]
    elif ext == ".sql":
        strings.append((0, code))
    return code, strings


def classify(text):
    """Turn one string into (kind, value) pairs."""
    text = HOST.sub("", text.strip())
    if SQL.search(text):
        return [("table", table) for table in TABLE.findall(text)]
    if re.match(r"^/[\w/:{}<>\[\]$.*?=&-]*[A-Za-z]", text) and " " not in text:
        return [("route", text)]
    if re.match(r"^--[a-z][\w-]+$", text):
        return [("flag", text)]
    if re.search(r"[A-Za-z]{2}.*\s.*[A-Za-z]", text, re.S):
        return [("text", " ".join(text.split()))]
    if re.match(r"^[A-Za-z][\w.:-]{2,}$", text):
        return [("word", text)]
    return []


def inventory(files):
    """Everything worth tracking in the old code, once each: {id: entry}."""
    found = {}
    for name, source in files:
        code, strings = split_source(name, source)
        hits = [(at, kind, value) for at, text in strings for kind, value in classify(text)]
        hits += [(m.start(1), "setting", m.group(1)) for m in SETTING.finditer(code)]
        markup = pathlib.PurePath(name).suffix.lower() in MARKUP_EXT
        hits += [(m.start(1), "limit", m.group(1)) for m in LIMIT.finditer(code) if m.group(1) not in ("0", "1")
                 and not (markup and code[m.start(1) - 1] == ">")]  # <b>03</b> is not a comparison
        hits += [(m.start(1), "name", m.group(1)) for rx in NAMES for m in rx.finditer(code)]
        settings = {value for _, kind, value in hits if kind == "setting"}
        for at, kind, value in sorted(hits):
            if kind == "word" and value in settings:
                continue
            key = route_key(value) if kind == "route" else words(value) if kind == "text" else squash(value)
            ident = hashlib.sha256(f"{kind}:{key}".encode()).hexdigest()[:7]
            line = source.count("\n", 0, at) + 1
            found.setdefault(ident, {"id": ident, "kind": kind, "value": value, "where": f"{name}:{line}"})
    return found


class NewCode:
    """What the rewrite mentions outside its comments."""

    def __init__(self, files):
        self.names, code_parts, self.routes = [], [], set()
        for name, source in files:
            code, strings = split_source(name, source)
            self.names.append(name)
            code_parts.append(code)
            paths = [HOST.sub("", s.strip()) for _, s in strings]
            self.routes |= {route_key(s) for s in paths if s.startswith("/")}
        code = "\n".join(code_parts)
        self.tokens = {squash(t) for t in re.findall(r"[A-Za-z_][\w.:-]*", code)}
        self.tokens |= {squash(t) for t in re.findall(r"\w+", code)}
        self.text = f" {words(code)} "

    def has(self, entry):
        kind, value = entry["kind"], entry["value"]
        if kind == "route":
            key = route_key(value)  # "/users/" + id in the old code is "/users/*" in the new
            return key in self.routes or (value.endswith("/") and key + "/*" in self.routes)
        if kind == "text":
            pieces = [words(piece) for piece in HOLE.split(value)]
            return all(f" {piece} " in self.text for piece in pieces if piece)
        if kind == "limit":
            return f" {words(value)} " in self.text or squash(value) in self.tokens
        return squash(value) in self.tokens


def missing_entries(args):
    old = inventory(read_files(args.old, args.ref))
    new = NewCode(read_files(args.new))
    missing = [entry for entry in old.values() if not new.has(entry)]
    missing.sort(key=lambda e: ORDER.index(e["kind"]))
    return old, new, missing


NOTE = re.compile(r"^(?P<id>\+|[0-9a-f]{7})\s+(?P<mark>\?|moved:|dropped:)\s*(?P<detail>[^|]*)\|\s*(?P<what>.+)$")


def read_notes(path):
    notes, extra = {}, []
    for number, line in enumerate(pathlib.Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        match = NOTE.match(line.strip())
        if not match:
            raise SystemExit2(f"{path}:{number}: expected '<id or +> <? | moved: where | dropped: why> | what it is'")
        note = {key: value.strip() for key, value in match.groupdict().items()}
        if note["id"] == "+":
            extra.append(note)
        else:
            notes[note["id"]] = note
    return notes, extra


def cmd_list(args):
    old, _, missing = missing_entries(args)
    if args.json:
        print(json.dumps({"tracked": len(old), "missing": missing}, indent=2))
        return 0
    if args.template:
        print("# Replace each ? with 'moved: path/in/new/code' or 'dropped: why'.")
        print("# Add a '+' line for anything the old code did that a search can't see.")
        for e in missing:
            print(f"{e['id']} ? | {e['kind']}: {e['value']} ({e['where']})")
        return 0
    print(f"{len(old)} things found in the old code, {len(missing)} not mentioned in the new code")
    for e in missing:
        print(f"  {e['id']}  {e['kind']:<8} {e['value'][:90]}  {e['where']}")
    return 0


def cmd_check(args):
    old, new, missing = missing_entries(args)
    notes, extra = read_notes(args.notes)
    rows = [(f"{e['kind']}: {e['value']} ({e['where']})", notes.get(e["id"])) for e in missing]
    rows += [(note["what"], note) for note in extra]
    open_rows, dropped, moved = [], [], []
    for what, note in rows:
        if not note or note["mark"] == "?" or not note["detail"]:
            open_rows.append(f"{what}: no answer yet")
        elif note["mark"] == "dropped:":
            dropped.append(f"{what}: {note['detail']}")
        else:
            target = re.sub(r":\d+$", "", note["detail"].split()[0])
            if pathlib.PurePath(target) in map(pathlib.PurePath, new.names):
                moved.append(f"{what}: {note['detail']}")
            else:
                open_rows.append(f"{what}: '{target}' is not a file in the new code")
    verdict = "UNEXPLAINED" if open_rows else "ASK_ABOUT_DROPS" if dropped else "ACCOUNTED_FOR"
    if args.json:
        print(json.dumps({"verdict": verdict, "tracked": len(old), "unexplained": open_rows,
                          "dropped": dropped, "moved": moved}, indent=2))
    else:
        print(f"{verdict}: {len(old)} tracked, {len(open_rows)} unexplained, {len(dropped)} dropped, {len(moved)} moved")
        for title, lines in (("Unexplained", open_rows), ("Dropped", dropped), ("Moved", moved)):
            for line in lines:
                print(f"  {title}: {line}")
    return 1 if open_rows else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode, run in (("list", cmd_list), ("check", cmd_check)):
        p = sub.add_parser(mode)
        if mode == "check":
            p.add_argument("notes", help="the filled-in template")
        else:
            p.add_argument("--template", action="store_true", help="print notes to fill in")
        p.add_argument("--old", nargs="+", required=True, help="files or folders being replaced")
        p.add_argument("--new", nargs="+", required=True, help="files or folders that replace them")
        p.add_argument("--ref", help="read --old from this git ref, for a rewrite done in place")
        p.add_argument("--json", action="store_true")
        p.set_defaults(run=run)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (SystemExit2, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
