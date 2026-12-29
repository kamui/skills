#!/usr/bin/env python3
"""Follow missing verification through a `finish-it` delivery in both execution modes.

Usage: python3 tests/integration/test_delivery_verification.py
Inputs: reviews rendered from local fixture compositions and the skills' instructions; no forge access.
Exit 0 on success, 1 on test failure.

Each delivery is a list of what the forge holds. The published reviews come from
review-code's own renderer, so a change to its sections or trailer fails here.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "skills/review-code/scripts"), str(ROOT / "skills/resolve-review/scripts"), str(ROOT / "tests/review-code")]

import render_review
import review_fixtures as fixtures
import round as addressing
import test_execution

HEAD, FIXED = fixtures.HEAD, "f" * 40
APP, AUTHOR, PERSON = {"login": "app[bot]", "type": "Bot"}, {"login": "author", "type": "User"}, {"login": "person", "type": "User"}
REQUIRED = fixtures.pending_work("migration-check", "a run of the migration check")
SHOWN = ["`migration-check` — Nothing has settled `migration-check`. Settled by: a run of the migration check"]
GATE = ["status Approved", "coverage complete"]
SKIPPED = dict(test_execution.SKIPPED, head=HEAD)
OPTIONAL_GAP = "The unit tests were not run; no rule requires them."


def published(status, *, missing=(), findings=(), questions=(), priors=(), checks=(), execution="none", head=HEAD, files="complete"):
    """The review body review-code publishes for this outcome."""
    value = fixtures.base_composition()
    record = fixtures.gate_composition()["record"]
    value["run"].update(head=head, execution=execution, files=files, verification="incomplete" if missing else "complete",
                        coverage="incomplete" if missing or files != "complete" else "complete")
    value["findings"], value["questions"], value["observations"] = list(findings), list(questions), []
    value["prior_items"] = list(priors)
    value["summary"].update(status=status, coverage=OPTIONAL_GAP)
    record.update(repository="acme/payments", check_evidence=list(checks), verification=fixtures.verification([], list(missing)))
    if files != "complete":
        record["files"][0] = {"path": "src/payments.ts", "state": "unreviewed", "reason": "omitted text"}
    value["record"] = record
    payload, violations = render_review.compose(value)
    assert payload is not None, violations
    return payload["summary"]["body"]


def at(hour):
    return f"2026-09-01T{hour:02}:00:00Z"


class BeforeThePullRequest(unittest.TestCase):
    def test_a_blocked_gate_opens_only_for_a_supplied_result(self):
        local = test_execution.Execution()
        local.setUp()
        self.addCleanup(local.doCleanups)

        def gate(**outcome):
            local.build("--execution", "none")
            local.finalize(record=local.record(**{k: v for k, v in outcome.items() if k != "status"}), status=outcome["status"])
            record = local.review.private / "record.json"
            head = local.review.git("rev-parse", "topic")
            shown = local.review.script(render_review.__file__, "--check", "--head", head, "--lineage", record, local.review.private)
            return shown.splitlines()[:2]

        self.assertEqual(gate(status="Incomplete", outstanding=[REQUIRED]), ["status Incomplete", "coverage incomplete"])
        supplied = {"check": "migration check", "head": "head", "outcome": "accepted", "reason": "The user's run at this head passed."}
        self.assertEqual(gate(status="Approved", checks=[supplied]), GATE)
        self.assertEqual(gate(status="Approved"), GATE, "a missing optional check does not block")

    def test_a_skipped_check_blocks_the_gate_only_when_required(self):
        local = test_execution.Execution()
        local.setUp()
        self.addCleanup(local.doCleanups)
        local.build()
        for status, missing, shown in (("Incomplete", [REQUIRED], ["status Incomplete", "coverage incomplete"]), ("Approved", [], GATE)):
            with self.subTest(status):
                local.finalize(record=local.record([test_execution.SKIPPED], missing), status=status)
                head = local.review.git("rev-parse", "topic")
                record = local.review.private / "record.json"
                checked = local.review.script(render_review.__file__, "--check", "--head", head, "--lineage", record, local.review.private)
                self.assertEqual(checked.splitlines()[:2], shown)


class Delivery(unittest.TestCase):
    """What the forge shows `finish-it` before it decides whether another round can help."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.head = HEAD
        self.forge = {name: [] for name in addressing.COLLECTIONS}

    def review(self, body, hour, user=APP):
        self.forge["reviews"].append({"id": hour, "user": user, "body": body, "submitted_at": at(hour), "html_url": f"review-{hour}"})

    def comment(self, body, hour, user=PERSON, where="general-comments", **fields):
        self.forge[where].append(dict(id=hour, user=user, body=body, created_at=at(hour), updated_at=at(hour), **fields))

    def summary(self, hour, head=HEAD):
        self.comment(f"**Addressed** at `{head[:7]}`.\n\n<!-- addressed head={head} -->", hour, AUTHOR, html_url=f"summary-{hour}")

    def thread(self, number, resolved):
        self.forge["threads"].append({"id": f"T{number}", "firstCommentId": number, "isResolved": resolved})

    def remaining(self, reviewer="app"):
        """The reviewed state, the missing verification and the kinds of other open items."""
        for name, rows in self.forge.items():
            (self.directory / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
        (self.directory / "pr.json").write_text(json.dumps({"number": 17, "headRefOid": self.head, "author": {"login": "author"}}), encoding="utf-8")
        arguments = argparse.Namespace(owner="acme", repo="payments", number=17, reviewer=reviewer)
        with mock.patch.object(addressing, "collect", return_value=self.directory), contextlib.redirect_stdout(io.StringIO()) as shown:
            addressing.remaining(arguments)
        state, missing, others = map(json.loads, shown.getvalue().splitlines())
        return state["review"], missing["missing verification"], [next(iter(item)) for item in others["other open items"]]

    def test_a_missing_optional_check_leaves_an_approval_with_nothing_open(self):
        self.review(published("Approved"), 1)
        review, missing, others = self.remaining()
        self.assertEqual((review["status"], review["execution"], missing, others), ("Approved", "none", [], []))
        self.assertIn(OPTIONAL_GAP, self.forge["reviews"][0]["body"])

    def test_missing_required_verification_can_be_the_only_obstacle(self):
        self.review(published("Incomplete", missing=[REQUIRED]), 1)
        review, missing, others = self.remaining()
        self.assertEqual((review["status"], review["head"], review["execution"]), ("Incomplete", HEAD, "none"))
        self.assertEqual((missing, others), (SHOWN, []))

    def test_a_skip_reaches_the_forge_as_a_gap_and_extends_a_delivery_only_when_required(self):
        for status, missing, shown in (("Approved", [], []), ("Incomplete", [REQUIRED], SHOWN)):
            with self.subTest(status):
                self.setUp()
                self.review(published(status, missing=missing, checks=[SKIPPED], execution="auto"), 1)
                review, verification, others = self.remaining()
                self.assertEqual((review["status"], review["execution"], verification, others), (status, "auto", shown, []))
                body = self.forge["reviews"][0]["body"]
                notice = f"- Skipped verification of {SKIPPED['unverified']}. {SKIPPED['reason']}"
                self.assertEqual(body.count(notice), 1)
                self.assertIn(notice, body.partition("**Checks:**\n")[2], "the entry rule looks under Checks")
                for private in ("make migrate", "/private/", "Configure a disposable"):
                    self.assertNotIn(private, body)

    def test_a_public_skip_notice_cannot_tell_two_similar_checks_apart(self):
        """The entry rule refreshes on an uncertain match because the notice omits the check's name and id."""
        similar = fixtures.pending_work("migration-replay", "a replay of the migration")
        self.review(published("Incomplete", missing=[REQUIRED, similar], checks=[SKIPPED], execution="auto"), 1)
        review, missing, others = self.remaining()
        self.assertEqual((review["status"], len(missing), others), ("Incomplete", 2, []))
        notices = [line for line in self.forge["reviews"][0]["body"].splitlines() if line.startswith("- Skipped verification of ")]
        self.assertEqual(len(notices), 1)
        for name in ("migration-check", "migration-replay", SKIPPED["command"]):
            self.assertNotIn(name, notices[0])

    def test_a_comment_during_an_approving_re_review_stays_visible(self):
        self.comment("Please rename the flag.", 0)
        self.review(published("Incomplete", missing=[REQUIRED], checks=[SKIPPED], execution="auto"), 1)
        self.summary(2)
        approved = published("Approved", checks=[SKIPPED], execution="auto")
        self.review(approved, 4)
        self.assertEqual(self.remaining()[1:], ([], []))
        self.comment("Please document the flag.", 3)
        review, missing, others = self.remaining()
        self.assertEqual((review["status"], missing, others), ("Approved", [], ["feedback"]))

    def test_other_work_stays_visible_beside_a_required_skip(self):
        blocked = dict(missing=[REQUIRED], checks=[SKIPPED], execution="auto")
        self.review(published("Incomplete", files="incomplete", **blocked), 1)
        self.assertEqual(self.remaining()[1:], (SHOWN, ["files not fully reviewed"]))
        ordinary = fixtures.pending_work("unit-tests", "a run of the unit tests")
        self.review(published("Incomplete", **dict(blocked, missing=[REQUIRED, ordinary])), 2)
        self.assertEqual(len(self.remaining()[1]), 2, "work nobody skipped is still listed")
        self.review(published("Incomplete", **blocked), 3)
        self.comment("Please rename the flag.", 4)
        self.assertEqual(self.remaining()[1:], (SHOWN, ["feedback"]))
        self.head = FIXED
        self.assertEqual(self.remaining()[2], ["review covers another head", "feedback"])

    def test_actionable_feedback_keeps_the_delivery_going(self):
        incomplete = published("Incomplete", missing=[REQUIRED])
        optional = published("Incomplete", missing=[REQUIRED], findings=[fixtures.consider()])
        question = published("Incomplete", missing=[REQUIRED], questions=fixtures.base_composition()["questions"])
        for body, expected in ((optional, ["finding"]), (question, ["question"]),
                               (published("Incomplete", missing=[REQUIRED], files="incomplete"), ["files not fully reviewed"])):
            with self.subTest(expected):
                self.setUp()
                self.review(body, 1)
                self.assertEqual(self.remaining()[1:], (SHOWN, expected))
        with self.subTest("a person's comment, before or after the review"):
            for hour in (1, 3):
                self.setUp()
                self.review(incomplete, 2)
                self.comment("Please rename the flag.", hour)
                self.assertEqual(self.remaining()[1:], (SHOWN, ["feedback"]))
        with self.subTest("a person's review"):
            self.setUp()
            self.review(incomplete, 1)
            self.review("Please rename the flag.", 2, PERSON)
            self.assertEqual(self.remaining()[1:], (SHOWN, ["feedback"]))
        with self.subTest("threads"):
            self.setUp()
            self.review(incomplete, 2)
            for number, resolved in ((101, False), (102, True)):
                self.forge["inline-comments"].append(dict(id=number, user=APP, body=f"Fix it.\n\n<!-- finding id=queue/{number} head={HEAD} -->",
                                                          created_at=at(1), updated_at=at(1)))
                self.thread(number, resolved)
            self.assertEqual(self.remaining()[1:], (SHOWN, ["unresolved thread"]))
            self.comment("This also breaks the export.", 3, where="inline-comments", in_reply_to_id=102)
            self.assertEqual(self.remaining()[1:], (SHOWN, ["unresolved thread", "feedback"]))

    def test_the_reviewers_own_replies_are_not_feedback(self):
        self.review(published("Incomplete", missing=[REQUIRED]), 2)
        self.comment("Still open.\n\n<!-- prior-item id=queue/label classification=fixed head=a -->", 3, APP, "inline-comments", in_reply_to_id=1)
        self.review("", 3, PERSON)
        self.assertEqual(self.remaining()[1:], (SHOWN, []))
        self.comment("The export drops the currency column.", 4, {"login": "other-reviewer[bot]", "type": "Bot"})
        self.assertEqual(self.remaining()[1:], (SHOWN, ["feedback"]), "another bot's comment may be a review")

    def test_the_authors_own_review_is_feedback_unless_the_author_is_the_reviewer(self):
        self.review(published("Incomplete", missing=[REQUIRED]), 1)
        self.comment("**Implemented**.\n\n<!-- reply to=queue/label disposition=implemented head=a -->", 2, AUTHOR, "inline-comments", in_reply_to_id=1)
        self.assertEqual(self.remaining()[1:], (SHOWN, []))
        self.review(published("Incomplete", missing=[REQUIRED], questions=fixtures.base_composition()["questions"]), 3, AUTHOR)
        self.assertEqual(self.remaining()[1:], (SHOWN, ["feedback"]))
        self.review(published("Incomplete", missing=[REQUIRED]), 4, AUTHOR)
        self.forge["reviews"] = [row for row in self.forge["reviews"] if row["user"] == AUTHOR]
        self.assertEqual(self.remaining("author")[1:], (SHOWN, []))

    def test_a_round_without_progress_leaves_the_same_verification_missing(self):
        self.comment("Please rename the flag.", 0)
        self.review(published("Incomplete", missing=[REQUIRED], findings=[fixtures.consider()]), 1)
        self.summary(2)
        self.assertIn("summary newer than the review", self.remaining()[2])
        disputed = {"id": "queue/label", "classification": "disputed", "action": "consider", "note": "Declined and it still fails."}
        self.review(published("Incomplete", missing=[REQUIRED], priors=[disputed]), 3)
        self.assertEqual(self.remaining()[1:], (SHOWN, ["prior finding"]))
        self.summary(4)
        self.review(published("Incomplete", missing=[REQUIRED]), 5)
        self.assertEqual(self.remaining()[1:], (SHOWN, []))

    def test_feedback_since_the_review_a_round_addressed_is_listed(self):
        """A round's summary can't show whether the round had already read a comment that arrived while it ran."""
        incomplete = published("Incomplete", missing=[REQUIRED])
        for user in (PERSON, {"login": "other-reviewer[bot]", "type": "Bot"}):
            with self.subTest(user["login"]):
                self.setUp()
                self.comment("Answered by the round.", 1, user)
                self.review(incomplete, 2)
                self.comment("The export drops a column.", 3, user)
                self.summary(4)
                self.review(incomplete, 5)
                self.assertEqual(self.remaining()[1:], (SHOWN, ["feedback"]))
                self.summary(6)
                self.review(incomplete, 7)
                self.assertEqual(self.remaining()[1:], (SHOWN, []), "the next round read it")

    def test_an_earlier_setting_or_head_is_visible(self):
        self.review(published("Approved", execution="auto"), 1)
        self.assertEqual(self.remaining()[0]["execution"], "auto")
        self.forge["reviews"][0]["body"] = self.forge["reviews"][0]["body"].replace(" execution=auto", "")
        self.assertEqual(self.remaining()[0]["execution"], "auto", "a review without the setting ran as auto")
        self.review(published("Incomplete", missing=[REQUIRED]), 2)
        self.assertEqual(self.remaining()[0]["execution"], "none", "the latest review decides")
        self.head = FIXED
        review, _, others = self.remaining()
        self.assertEqual((review["head"], others), (HEAD, ["review covers another head"]))

    def test_only_the_named_reviewer_can_report_missing_verification(self):
        self.review(published("Approved"), 1)
        self.review(published("Incomplete", missing=[REQUIRED]), 2, PERSON)
        review, missing, others = self.remaining("App[bot]")
        self.assertEqual((review["url"], missing, others), ("review-1", [], ["feedback"]))
        with self.assertRaisesRegex(ValueError, "nobody"):
            self.remaining("nobody")


if __name__ == "__main__":
    unittest.main()
