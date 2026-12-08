#!/usr/bin/env python3
"""Gate PRs on NVIDIA SkillEvaluator Tier 1 reports and summarise them in Markdown.

Usage: python scripts/skill_eval_summary.py REPORTS_DIR [--min-score N]

REPORTS_DIR holds one folder per skill, each with skillevaluator-tier1.json and,
optionally, skillevaluator-tier1.md. Prints Markdown for $GITHUB_STEP_SUMMARY and
exits 1 if any skill fails: no report, a Tier 1 status other than passed, a quality
score below N, or any critical or high finding.
"""
import argparse
import json
import sys
from pathlib import Path

ICON = {"passed": "✅", "failed": "❌", "incomplete": "⚠️"}


def score_of(report):
    for result in report.get("results", []):
        quality = result.get("quality")
        if isinstance(quality, dict):
            for key in ("overall_score", "score", "total_score"):
                if isinstance(quality.get(key), (int, float)):
                    return quality[key], quality.get("grade", "")
            for skill in quality.get("skills", []) or []:
                if isinstance(skill, dict) and "score" in skill:
                    return skill["score"], skill.get("grade", "")
    return None, ""


def problems_of(report, min_score):
    """Return the reasons a skill's report fails the gate (empty when it passes)."""
    problems = []
    status = report.get("overall_status", "unknown")
    if status != "passed":
        problems.append(f"Tier 1 {status}")
    score, _ = score_of(report)
    if score is None:
        problems.append("no quality score")
    elif score < min_score:
        problems.append(f"quality {score:g} < {min_score:g}")
    sev = report.get("severity_counts", {})
    for level in ("critical", "high"):
        if sev.get(level, 0):
            problems.append(f"{sev[level]} {level} finding(s)")
    return problems


def evaluate(reports_dir, min_score):
    """Return (markdown, failed_skill_names)."""
    rows, details, failed = [], [], []
    for folder in sorted(p for p in Path(reports_dir).iterdir() if p.is_dir()):
        report_file = folder / "skillevaluator-tier1.json"
        if not report_file.is_file():
            rows.append(f"| `{folder.name}` | ❌ | ⚠️ no report | | | | | no report |")
            failed.append(folder.name)
            continue
        report = json.loads(report_file.read_text())
        status = report.get("overall_status", "unknown")
        sev = report.get("severity_counts", {})
        score, grade = score_of(report)
        score_cell = f"{score:g} {grade}".strip() if score is not None else "n/a"
        problems = problems_of(report, min_score)
        if problems:
            failed.append(folder.name)
        rows.append(
            f"| `{folder.name}` | {'❌' if problems else '✅'} | {ICON.get(status, '❔')} {status} "
            f"| {score_cell} | {sev.get('critical', 0)} | {sev.get('high', 0)} "
            f"| {sev.get('medium', 0)} | {'; '.join(problems)} |"
        )
        md = folder / "skillevaluator-tier1.md"
        if md.is_file():
            details.append(
                f"<details><summary>{folder.name}: full report</summary>\n\n"
                f"{md.read_text()}\n\n</details>"
            )

    out = [
        f"## NVIDIA SkillEvaluator (Tier 1, minimum score {min_score:g})\n",
        "Static validation, security and quality checks. No model key, no cost. "
        f"A skill fails if Tier 1 doesn't pass, its quality score is below {min_score:g}, "
        "or it has any critical or high finding. Any failing skill blocks the merge.\n",
        "| Skill | Gate | Tier 1 | Quality | Critical | High | Medium | Why it failed |",
        "|---|---|---|---|---|---|---|---|",
        "\n".join(rows) if rows else "| _no skills found_ | | | | | | | |",
        "",
        "\n\n".join(details),
    ]
    return "\n".join(out), failed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("reports_dir", nargs="?", default="reports")
    parser.add_argument("--min-score", type=float, default=80)
    args = parser.parse_args(argv)
    markdown, failed = evaluate(args.reports_dir, args.min_score)
    print(markdown)
    for name in failed:
        print(f"::error title=SkillEvaluator::{name} failed the Tier 1 gate", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
