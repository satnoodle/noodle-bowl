#!/usr/bin/env python3
"""Turn NVIDIA SkillEvaluator Tier 1 JSON reports into a short Markdown summary.

Usage: python scripts/skill_eval_summary.py REPORTS_DIR

REPORTS_DIR holds one folder per skill, each with skillevaluator-tier1.json and,
optionally, skillevaluator-tier1.md. Prints Markdown for $GITHUB_STEP_SUMMARY.
"""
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


def main(reports_dir):
    rows, details = [], []
    for folder in sorted(p for p in Path(reports_dir).iterdir() if p.is_dir()):
        report_file = folder / "skillevaluator-tier1.json"
        if not report_file.is_file():
            rows.append(f"| `{folder.name}` | ⚠️ no report | | | | |")
            continue
        report = json.loads(report_file.read_text())
        status = report.get("overall_status", "unknown")
        sev = report.get("severity_counts", {})
        score, grade = score_of(report)
        score_cell = f"{score:g} {grade}".strip() if score is not None else "n/a"
        rows.append(
            f"| `{folder.name}` | {ICON.get(status, '❔')} {status} | {score_cell} "
            f"| {sev.get('critical', 0)} | {sev.get('high', 0)} | {sev.get('medium', 0)} |"
        )
        md = folder / "skillevaluator-tier1.md"
        if md.is_file():
            details.append(
                f"<details><summary>{folder.name}: full report</summary>\n\n"
                f"{md.read_text()}\n\n</details>"
            )

    print("## NVIDIA SkillEvaluator (Tier 1, advisory)\n")
    print("Static validation, security and quality checks. No model key, no cost. "
          "This job never blocks a merge.\n")
    print("| Skill | Tier 1 | Quality | Critical | High | Medium |")
    print("|---|---|---|---|---|---|")
    print("\n".join(rows) if rows else "| _no skills found_ | | | | | |")
    print()
    print("\n\n".join(details))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "reports")
