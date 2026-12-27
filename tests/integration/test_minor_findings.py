#!/usr/bin/env python3
"""Follow minor findings from review-code's rendered summary through resolve-review's round.py and the next review.

Usage: python3 tests/integration/test_minor_findings.py
Inputs: local fixture compositions; no forge access.
Exit 0 on success, 1 on test failure.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "skills/review-code/scripts"), str(ROOT / "skills/resolve-review/scripts"), str(ROOT / "tests/review-code")]

import forge_packet
import render_review
import review_fixtures as fixtures
import round as addressing

NAMES = ("queue/label", "docs/scope")


def published(*names, priority="P3"):
    """The review body review-code publishes for an approved review with these optional findings."""
    value = fixtures.base_composition()
    value["findings"] = [fixtures.consider(id=name, title=f"Fix {name}", priority=priority) for name in names]
    value["questions"], value["observations"] = [], []
    value["summary"]["status"] = "Approved"
    payload, violations = render_review.compose(value)
    assert payload is not None, violations
    batch = render_review.emit_batch(payload, "APPROVE")
    return batch["body"], batch["comments"]


class MinorFindings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.reviews, self.comments = [], []

    def review(self, body, hour):
        self.reviews.append({"id": hour, "user": {"login": "app[bot]", "type": "Bot"}, "body": body,
                             "submitted_at": f"2026-09-01T{hour:02}:00:00Z"})

    def answer(self, dispositions, hour):
        trailers = [f"<!-- reply to={name} disposition={value} head=abc1234 -->" for name, value in dispositions.items()]
        stamp = f"2026-09-01T{hour:02}:00:00Z"
        self.comments.append({"id": hour, "body": "\n".join(["**Addressed** at `abc1234`.", "", *trailers, f"<!-- addressed head={'a' * 40} -->"]),
                              "created_at": stamp, "updated_at": stamp})

    def pending(self):
        for name, rows in (("reviews", self.reviews), ("general-comments", self.comments)):
            (self.directory / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
        return addressing.pending_minor(self.directory)

    def next_review_sees(self):
        packet = {"reviews": [{"id": str(row["id"]), "author": "app", "body": row["body"], "submitted_at": row["submitted_at"]} for row in self.reviews],
                  "pr_comments": [{"id": str(row["id"]), "body": row["body"], "created_at": row["created_at"]} for row in self.comments],
                  "threads": []}
        return forge_packet.minor_ids(packet), forge_packet.minor_lines(packet, str(self.reviews[-1]["id"]))

    def test_an_approved_review_with_only_minor_findings_gets_one_round(self):
        body, comments = published(*NAMES)
        self.assertEqual(comments, [])
        self.review(body, 1)
        self.assertEqual(self.pending(), list(NAMES), "the ledger is not empty, so a round runs")
        self.answer({NAMES[0]: "implemented"}, 2)
        self.assertEqual(self.pending(), [NAMES[1]], "a missing disposition is visible")
        self.comments.clear()
        self.answer({NAMES[0]: "implemented", NAMES[1]: "declined"}, 2)
        self.assertEqual(self.pending(), [], "one summary answers every id, so nothing starts another round")
        self.assertEqual(self.next_review_sees(), (set(NAMES), [
            "minor-finding id=queue/label disposition=implemented comment=2", "minor-finding id=docs/scope disposition=declined comment=2"]))

        self.review(published()[0], 3)
        self.assertEqual(self.pending(), [], "settled findings stay out of the next summary")
        self.review(published(NAMES[0])[0], 4)
        self.assertEqual(self.pending(), [NAMES[0]], "a failed fix shown again needs a new disposition")

    def test_a_promoted_finding_leaves_the_minor_ledger(self):
        self.review(published(*NAMES)[0], 1)
        body, comments = published(NAMES[0], priority="P2")
        self.review(body, 2)
        self.assertEqual((self.pending(), len(comments)), ([], 1))


if __name__ == "__main__":
    unittest.main()
