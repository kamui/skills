#!/usr/bin/env python3
"""Measure runtime instructions and primary paths.

Usage: python3 tests/review-code/test_instruction_budget.py
Counts UTF-8 bytes, including expanded help/examples on representative paths: an
explicit local range review (`SKILL.md`, then the search text its scripts print, with the rules
`execution=none` adds measured apart), a full first review and re-review
of each target kind (pull request and local). Evidence and code are excluded.
The limits keep the skill small; before raising one, look for text to cut. Exit 0
within all limits, 1 over budget, 2 when an instruction or helper output cannot be read.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[2] / "skills" / "review-code"
CORE_AND_REFS = ("SKILL.md", "references/review-evidence.md", "references/output.md")
TARGETS = {"pull request": ("pull-request.md", "pull-request"), "local": ("local.md", "range")}
LIMITS = {
    "runtime total": 37_300,
    "explicit local range": 12_600,
    "explicit local range + search text": 18_500,
    "explicit local range + search text, none": 19_200,
    "core + evidence + output": 18_300,
    "review, pull request": 27_300,
    "review, local": 28_100,
    "re-review, pull request": 33_700,
    "re-review, local": 34_500,
}


def output(script, *args):
    return subprocess.run([sys.executable, str(SKILL / "scripts" / script), *args],
                          check=True, capture_output=True).stdout


def measurements():
    references = {p.name: p.read_bytes() for p in sorted((SKILL / "references").glob("*.md"))}
    skill = (SKILL / "SKILL.md").read_bytes()
    core_refs = b"".join((SKILL / name).read_bytes() for name in CORE_AND_REFS)
    search, marker, inspection = references["search-briefs.md"].partition(b"\n## Inspection only\n")
    values = {
        "runtime total": skill + b"".join(references.values()),
        "explicit local range": skill,
        "explicit local range + search text": skill + search,
        "explicit local range + search text, none": skill + search + marker + inspection,
        "core + evidence + output": core_refs,
    }
    common = core_refs + output("review_context.py", "--help")
    for kind, (reference, example) in TARGETS.items():
        review = common + references[reference] + output("render_review.py", "--example", example)
        values[f"review, {kind}"] = review
        values[f"re-review, {kind}"] = review + references["prior-state.md"]
    return values


def main():
    try:
        values = measurements()
    except (OSError, KeyError, subprocess.CalledProcessError) as error:
        print(f"test_instruction_budget: {error}", file=sys.stderr)
        return 2
    failed = False
    for name, limit in LIMITS.items():
        content = values[name]
        print(f"{name}: {len(content):,} / {limit:,} bytes; {len(content.split()):,} words")
        failed |= len(content) > limit
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
