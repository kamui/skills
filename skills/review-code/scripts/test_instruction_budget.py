#!/usr/bin/env python3
"""Measure runtime instructions and primary paths.

Usage: python3 scripts/test_instruction_budget.py
Counts UTF-8 bytes, including expanded help/examples on representative paths: a
first review and a re-review of each target kind, pull request and local. A
local re-review continues a local prior record. Evidence and code are excluded.
The limits keep the skill small; before raising one, look for text to cut. Exit 0 within all limits,
1 over budget, 2 when an instruction or helper output cannot be read.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

SKILL = Path(__file__).resolve().parent.parent
ALWAYS_LOADED = ("SKILL.md", "references/rubric.md", "references/output.md")
# Each target kind reads its own reference and prints its own example.
TARGETS = {"pull request": ("pull-request.md", "pull-request"), "local": ("local.md", "range")}
LIMITS = {"runtime total": 37_500, "always loaded": 20_500,
          "review, pull request": 31_000, "review, local": 33_000,
          "re-review, pull request": 39_000, "re-review, local": 41_000}


def output(script, *args):
    return subprocess.run([sys.executable, str(SKILL / "scripts" / script), *args],
                          check=True, capture_output=True).stdout


def measurements():
    references = {p.name: p.read_bytes() for p in sorted((SKILL / "references").glob("*.md"))}
    skill = (SKILL / "SKILL.md").read_bytes()
    always = b"".join((SKILL / name).read_bytes() for name in ALWAYS_LOADED)
    values = {"runtime total": skill + b"".join(references.values()), "always loaded": always}
    # Every path builds context once; the rubric carries changed tests and supplied checks.
    common = always + output("review_context.py", "--help")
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
