import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "lost-in-rewrite" / "scripts"))
import leftovers  # noqa: E402

OLD = """<%-- "Ghost text here" --%>
<h1>Monthly report</h1>
<button id="exportCsv">Export to CSV</button>
<script>
// a warning "never seen this"
const MAX_ROWS = 500;
function loadRows(page) {
  if (page > 40) { alert("Too many pages, narrow your search"); return; }
  fetch("/api/reports/" + page);
}
document.addEventListener("keydown", close);
</script>
<% String q = "SELECT * FROM audit_log WHERE id = ?"; %>
"""
NEW = """// TODO: Export to CSV, audit_log, 40
export const title = "Monthly report";
export function load_rows(page) {
  return http.get(`${API}/api/reports/${page}`, 500);
}
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        self.write("old/report.jsp", OLD)
        self.write("new/report.ts", NEW)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def write(self, name, text):
        path = pathlib.Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = leftovers.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def missing(self, *extra, old="old", new="new"):
        code, out, err = self.run_it("list", "--json", "--old", old, "--new", new, *extra)
        self.assertEqual(code, 0, err)
        return {(e["kind"], e["value"]): e for e in json.loads(out)["missing"]}

    def one(self, old, new, name="a.py"):
        self.write(f"o/{name}", old)
        self.write(f"n/{name}", new)
        return set(self.missing(old="o", new="n"))

    def check(self, notes):
        self.write("notes.txt", notes)
        return self.run_it("check", "notes.txt", "--old", "old", "--new", "new")

    def answered(self, answer):
        template = self.run_it("list", "--template", "--old", "old", "--new", "new")[1]
        return template.replace(" ? |", f" {answer} |")


class ListTest(Case):
    def test_finds_what_was_lost_and_where(self):
        missing = self.missing()
        self.assertEqual(set(missing), {
            ("table", "audit_log"), ("text", "Export to CSV"), ("limit", "40"),
            ("text", "Too many pages, narrow your search"), ("word", "exportCsv"), ("word", "keydown")})
        self.assertEqual(missing["text", "Export to CSV"]["where"], "old/report.jsp:3")

    def test_same_code_has_nothing_missing(self):
        self.assertEqual(self.missing(new="old"), {})

    def test_naming_style_does_not_matter(self):
        self.assertEqual(self.one("def get_user_name(): pass\n", "def getUserName(): pass\n"), set())

    def test_route_parameters_match_across_styles(self):
        self.assertEqual(self.one('r("/users/<int:id>/edit")\n', 'r("/users/{user_id}/edit")\n'), set())
        self.assertEqual(self.one('r("/users/<int:id>/edit")\n', 'r("/users/{user_id}")\n'),
                         {("route", "/users/<int:id>/edit")})

    def test_settings_and_flags(self):
        old = 'os.environ["MAIL_HOST"]\nos.getenv("KEPT")\np.add_argument("--dry-run")\n'
        self.assertEqual(self.one(old, 'os.getenv("KEPT")\n'), {("setting", "MAIL_HOST"), ("flag", "--dry-run")})

    def test_text_with_values_filled_in(self):
        self.assertEqual(self.one('f"Hello {name}, welcome back"\n', '"Hello %s, welcome back"\n'), set())

    def test_comment_marks_inside_strings_are_kept(self):
        self.assertEqual(self.one('a = "see https://x.test/a # now"\n', "b = 2\n"),
                         {("text", "see https://x.test/a # now")})

    def test_apostrophe_in_page_text(self):
        self.assertEqual(self.one("<p>You don't have access</p>\n", "<p>Hi</p>\n", "a.html"),
                         {("text", "You don't have access")})

    def test_number_after_a_tag_is_not_a_limit(self):
        self.assertEqual(self.one("<b>03</b><i>{n > 25}</i>\n", "<b></b>\n", "a.html"), {("limit", "25")})

    def test_rewrite_in_place_reads_git(self):
        for args in (["init", "-q"], ["add", "old"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]):
            subprocess.run(["git", *args], check=True, capture_output=True)
        self.write("old/report.jsp", NEW)
        self.assertIn(("text", "Export to CSV"), self.missing("--ref", "HEAD", new="old"))
        os.chdir("old")
        self.assertIn(("text", "Export to CSV"),
                      self.missing("--ref", "HEAD", old="report.jsp", new="report.jsp"))

    def test_bad_input_is_an_error(self):
        self.assertEqual(self.run_it("list", "--old", "nope", "--new", "new")[0], 2)
        self.assertEqual(self.run_it("list", "--old", "old", "--new", "new", "--ref", "nope")[0], 2)


class CheckTest(Case):
    def test_unanswered(self):
        code, out, _ = self.check(self.answered("?"))
        self.assertEqual(code, 1)
        self.assertIn("UNEXPLAINED", out)
        self.assertEqual(self.check("")[0], 1)

    def test_moved_must_name_a_new_file(self):
        code, out, _ = self.check(self.answered("moved: new/report.ts:3"))
        self.assertEqual((code, out.split(":")[0]), (0, "ACCOUNTED_FOR"))
        code, out, _ = self.check(self.answered("moved: new/gone.ts"))
        self.assertEqual(code, 1)
        self.assertIn("'new/gone.ts' is not a file in the new code", out)

    def test_drops_are_for_the_user(self):
        code, out, _ = self.check(self.answered("dropped: not used any more"))
        self.assertEqual((code, out.split(":")[0]), (0, "ASK_ABOUT_DROPS"))
        self.assertIn("audit_log", out)
        self.assertEqual(self.check(self.answered("dropped:"))[0], 1)

    def test_hand_written_behaviour(self):
        done = self.answered("moved: new/report.ts")
        code, out, _ = self.check(done + "+ ? | the approver gets an email\n")
        self.assertEqual(code, 1)
        self.assertIn("the approver gets an email", out)

    def test_typo_in_notes(self):
        code, _, err = self.check("abc moved new/report.ts\n")
        self.assertEqual(code, 2)
        self.assertIn("notes.txt:1", err)


if __name__ == "__main__":
    unittest.main()
