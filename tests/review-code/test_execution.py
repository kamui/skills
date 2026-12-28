#!/usr/bin/env python3
"""Drive `execution=auto|none` through a store build, the finalizer and a follow-up at the same or a later head.

Usage: python3 tests/review-code/test_execution.py
Inputs: disposable Git repositories and synthetic packets; no forge access.
Exit 0: checks pass; 1: assertion failure.
"""
from __future__ import annotations

import json
import unittest

import test_candidates as tc
from test_render_review import packet

RULES = "## Inspection only\n"
SAID = "This review ran no project code."
RAN = {"ran_at_head": "python3 -m unittest", "result": "exit 0"}
SKIPPED = {"check": "migration", "head": "head", "outcome": "skipped", "command": "make migrate DB=/private/db",
           "unverified": "migration rollback", "reason": "Setup needs a live database.",
           "rerun": "Configure a disposable database in /private/config first."}
REVIEWED = [{"path": path, "state": "reviewed"} for path in ("cart.py", "notes.md", "old.py")]


class Execution(unittest.TestCase):
    def setUp(self):
        self.review = tc.Candidates()
        self.review.setUp()
        self.addCleanup(self.review.tearDown)

    def build(self, *extra):
        printed = self.review.build(*extra)
        return printed, json.loads(self.review.store.read_text(encoding="utf-8"))["context"]["execution"]

    def record(self, checks=(), outstanding=(), files="all-reviewed"):
        return {"repository": "acme/cart", "requirements": [], "files": files, "check_evidence": list(checks),
                "verification": {"tasks": [], "outstanding": list(outstanding)}}

    def finalize(self, *extra, record=None, **changes):
        if not self.review.lists():
            for letter in "AB":
                self.review.record(letter, "none | the diff and its callers", reader=True)
        return self.review.finalize({}, *extra, record=record or self.record(), **changes)

    def saved(self):
        return json.loads((self.review.private / "record.json").read_text(encoding="utf-8"))

    def test_only_none_prints_the_rules(self):
        plain, default = self.build("--brief", "A")
        auto, chosen = self.build("--brief", "A", "--execution", "auto")
        self.assertEqual((default, chosen), ("auto", "auto"))
        self.assertEqual(plain.replace("private-1", "private-2"), auto)
        self.assertNotIn(RULES, plain)
        none, setting = self.build("--brief", "A", "--execution", "none")
        self.assertEqual(setting, "none")
        self.assertLess(none.index(RULES), none.index("## Brief A"))
        rules = tc.rc.inspection_only({"execution": "none"})
        self.assertEqual(none.replace(rules, "").replace("private-3", "private-1"), plain)

    def test_tightening_repeats_the_rules_only_for_none(self):
        for setting in ("auto", "none"):
            with self.subTest(setting):
                self.build("--execution", setting)
                self.review.record("A", tc.line(), reader=True)
                reply = self.review.record("B", "none | the callers", reader=True)
                self.assertNotIn(RULES, reply)
                shown = self.review.step("--candidates")
                self.assertIn("## Tighten\n", shown)
                self.assertEqual(RULES in shown[shown.index("## Tighten\n"):], setting == "none")

    def test_the_setting_belongs_to_the_store_build(self):
        self.build("--execution", "none")
        refused = self.review.step("--candidates", "--execution", "auto", code=2)
        self.assertIn("Use --execution only with --store", refused)
        saved = json.loads(self.review.store.read_text(encoding="utf-8"))
        saved["context"]["execution"] = "sometimes"
        self.review.store.write_text(json.dumps(saved), encoding="utf-8")
        self.assertIn("invalid stored execution setting", self.review.step("--next", code=2))

    def test_the_record_and_report_carry_the_setting(self):
        for setting in ("auto", "none"):
            with self.subTest(setting):
                self.build("--execution", setting)
                self.finalize()
                record = self.saved()
                self.assertEqual(record["run"]["execution"], setting)
                self.assertIn(f" execution={setting} ", record["summary"]["trailer"])
                for name in ("payload.json", "batch.json", "report.md"):
                    self.assertEqual(SAID in (self.review.private / name).read_text(encoding="utf-8"), setting == "none", name)

    def test_the_reviewer_cannot_change_the_stored_setting(self):
        self.build("--execution", "none")
        refused = self.finalize(run={"issues": [], "specs": [], "execution": "auto"}, code=1)
        self.assertIn('`execution="auto"` conflicts with "none" from the store', refused)

    def test_a_store_without_the_setting_is_auto(self):
        self.build()
        saved = json.loads(self.review.store.read_text(encoding="utf-8"))
        del saved["context"]["execution"]
        self.review.store.write_text(json.dumps(saved), encoding="utf-8")
        self.finalize(record=self.record([RAN]))
        self.assertEqual(self.saved()["run"]["execution"], "auto")

    def test_none_records_supplied_results_but_no_run_of_its_own(self):
        self.build("--execution", "none")
        for check in (RAN, *({"check": "make test", "head": head, "outcome": "reviewer-executed", "reason": "exit 0"}
                             for head in ("head", "merge-base"))):
            with self.subTest(check):
                self.assertIn("record only supplied check results", self.finalize(record=self.record([check]), code=1))
        supplied = {"check": "make test", "head": "head", "outcome": "accepted", "reason": "The caller's run at this head passed."}
        self.finalize(record=self.record([supplied]))
        self.build("--execution", "auto")
        self.finalize(record=self.record([RAN]))

    def test_only_required_work_without_evidence_is_incomplete(self):
        required = {"id": "migration-check", "claim": "The issue requires a passing migration check.", "settled_by": "A run of the check."}
        self.build("--execution", "none")
        self.assertIn("status Approved\ncoverage complete", self.finalize())
        self.assertIn("status-consistency", self.finalize(record=self.record(outstanding=[required]), code=1))
        self.assertIn("status Incomplete\ncoverage incomplete", self.finalize(record=self.record(outstanding=[required]), status="Incomplete"))
        self.assertIn("`migration-check`", self.saved()["summary"]["body"])

    def test_skips_publish_only_the_gap_and_reason_and_block_only_required_work(self):
        required = {"id": "migration", "claim": "Rollback needs verification.", "settled_by": "Evidence of a clean rollback."}
        for gaps, status, coverage in (([], "Approved", "complete"), ([required], "Incomplete", "incomplete")):
            with self.subTest(status):
                self.build()
                record = self.record([RAN, SKIPPED], gaps)
                if gaps:
                    self.assertIn("status-consistency", self.finalize(record=record, code=1))
                self.assertIn(f"status {status}\ncoverage {coverage}", self.finalize(record=record, status=status))
                saved = self.saved()
                self.assertEqual(saved["record"]["check_evidence"][1], dict(SKIPPED, head=saved["run"]["head"]))
                report = (self.review.private / "report.md").read_text(encoding="utf-8")
                section = report.split("## ⚠️ Skipped verification\n", 1)[1].split("\n## ", 1)[0]
                for key in ("command", "reason", "unverified", "rerun"):
                    self.assertIn(SKIPPED[key], section)
                for name in ("batch.json", "payload.json"):
                    body = json.loads((self.review.private / name).read_text(encoding="utf-8"))
                    public = json.dumps(body)
                    self.assertIn(SKIPPED["unverified"], public)
                    self.assertIn(SKIPPED["reason"], public)
                    self.assertEqual(required["settled_by"] in public, bool(gaps))
                    for private in ("make migrate", "/private/", "Configure a disposable"):
                        self.assertNotIn(private, public)

    def test_each_distinct_skip_notice_appears_once_alongside_other_checks(self):
        self.build()
        notice = f"Skipped verification of {SKIPPED['unverified']}. {SKIPPED['reason']}"
        other = "The migration tests passed with `make test-local` and `make tests`."
        summary = {"status": "Approved", "intent": "Change f0.", "issue_fit": "Matches.", "coverage": "Full diff.",
                   "check_details": [other, notice]}
        checks = [dict(SKIPPED, command="make migrate"), dict(SKIPPED, command="make migrate-all", unverified="migration rollback."),
                  dict(SKIPPED, command="make test", unverified="live migration")]
        self.finalize(record=self.record(checks), summary=summary)
        body = self.saved()["summary"]["body"]
        self.assertEqual(body.count(notice), 1)
        self.assertNotIn("migration rollback..", body)
        self.assertEqual(body.count("Skipped verification of live migration."), 1)
        self.assertIn(other, body)
        self.assertEqual(len(self.saved()["record"]["check_evidence"]), 3)

    def test_only_the_recorded_narrower_run_can_quote_a_skipped_multiword_command(self):
        self.build()
        checks = [dict(SKIPPED, command="pnpm test"), {"ran_at_head": "pnpm test -- unit", "result": "exit 0"}]
        passed = "`pnpm test -- unit` passed."
        summary = {"status": "Approved", "intent": "Change f0.", "issue_fit": "Matches.", "coverage": "Full diff.",
                   "check_details": [passed]}
        self.finalize(record=self.record(checks), summary=summary)
        self.assertIn(passed, self.saved()["summary"]["body"])
        for copy in ("`pnpm test`", "`pnpm test -- other`", "pnpm test"):
            with self.subTest(copy):
                summary["check_details"] = [f"{passed} Skipped {copy}."]
                error = self.finalize(record=self.record(checks), summary=summary, code=1)
                self.assertIn("private `command`", error)

    def test_skipped_commands_and_rerun_advice_cannot_be_copied_into_public_text(self):
        self.build()
        for key in ("command", "rerun"):
            copy = f"See `{SKIPPED[key]}`."
            for field in ("reason", "unverified", "check_details", "settled_by"):
                with self.subTest(key=key, field=field):
                    check = dict(SKIPPED)
                    gaps, details = [], []
                    if field == "settled_by":
                        gaps.append({"id": "migration", "claim": "Rollback needs verification.", "settled_by": copy})
                    elif field == "check_details":
                        details.append(copy)
                    else:
                        check[field] = copy
                    summary = {"status": "Incomplete" if gaps else "Approved", "intent": "Change f0.",
                               "issue_fit": "Matches.", "coverage": "Full diff.", "check_details": details}
                    error = self.finalize(record=self.record([check], gaps), summary=summary, code=1)
                    self.assertIn(f"private `{key}`", error)
                    self.assertNotIn(SKIPPED[key], error)
                    for name in ("batch.json", "payload.json"):
                        self.assertFalse((self.review.private / name).exists())

    def test_skip_privacy_allows_anchors_coverage_paths_warnings_and_narrower_tests(self):
        self.build()
        self.review.record("A", tc.line(fix="Do not run this hook."), reader=True)
        self.review.record("B", "none | the callers", reader=True)
        files = [dict(row, state="unreviewed") if row["path"] == "notes.md" else row for row in REVIEWED]
        checks = [dict(SKIPPED, command=name, rerun="Do not run") for name in ("cart.py", "notes.md", "pytest")]
        checks.append({"ran_at_head": "pytest tests/unit", "result": "exit 0"})
        record = self.record(checks, files=files)
        summary = {"status": "Incomplete", "intent": "Change f0.", "issue_fit": "Matches.", "coverage": "Partial diff.",
                   "check_details": ["`pytest tests/unit` passed."]}
        decisions = {"A1": {"keep": "P3 consider bug normal"}}
        self.review.finalize(decisions, record=record, summary=summary)
        body = self.saved()["summary"]["body"]
        for public in ("cart.py:7", "`notes.md`", "Do not run this hook", "`pytest tests/unit` passed."):
            self.assertIn(public, body)
        summary["check_details"].append("Skipped `pytest`.")
        error = self.review.finalize(decisions, record=record, summary=summary, code=1)
        self.assertIn("summary.check_details: check-evidence:", error)

    def test_skips_need_complete_details_and_cannot_settle_prior_work(self):
        self.build()
        for key in ("command", "reason", "unverified", "rerun"):
            with self.subTest(key):
                check = {k: v for k, v in SKIPPED.items() if k != key}
                self.assertIn(f"`{key}` is required", self.finalize(record=self.record([check]), code=1))
        gap = {"id": "migration", "claim": "Rollback needs verification.", "settled_by": "Evidence of a clean rollback."}
        self.finalize(record=self.record(outstanding=[gap]), status="Incomplete")
        prior = self.review.private / "record.json"
        self.build()
        refused = self.finalize("--prior-record", prior, record=self.record([SKIPPED]), code=1)
        self.assertIn("drops `migration`", refused)

    # --- a follow-up at the same or a later head ---------------------------------

    def follow_up(self, setting, delta, *extra, prior="topic", code=0):
        """Review `topic` again after a review of `prior`, from its delta or in full."""
        prior = self.review.git("rev-parse", prior)
        self.build("--execution", setting, "--prior-head", prior, "--base-ref", "main")
        run = {"specs": [], **({} if "--packet" in extra else {"issues": []}), **({"prior_head": prior} if delta else {})}
        return self.finalize(*extra, run=run, record=self.record(files=REVIEWED), code=code)

    def test_a_local_follow_up_under_another_setting_reviews_the_full_diff(self):
        for before, after in (("auto", "none"), ("none", "auto"), (None, "none")):
            with self.subTest(before=before, after=after):
                self.build(*(["--execution", before] if before else []))
                self.finalize()
                path = self.review.private / "record.json"
                if before is None:
                    record = self.saved()
                    del record["run"]["execution"]
                    path.write_text(json.dumps(record), encoding="utf-8")
                prior = ("--prior-record", path)
                refused = self.follow_up(after, True, *prior, code=1)
                self.assertIn(f"used `execution={before or 'auto'}` and this run uses `{after}`, so review the full diff", refused)
                self.follow_up(after, False, *prior)
                self.follow_up(before or "auto", True, *prior)

    def test_a_local_follow_up_after_fixes_needs_the_same_setting_for_a_delta(self):
        self.build("--execution", "none")
        self.finalize()
        prior = ("--prior-record", self.review.private / "record.json")
        reviewed = self.review.git("rev-parse", "topic")
        self.review.commit({"notes.md": "fixed notes\n"}, "Fix")
        self.assertIn("so review the full diff", self.follow_up("auto", True, *prior, prior=reviewed, code=1))
        self.follow_up("auto", False, *prior, prior=reviewed)
        self.follow_up("none", True, *prior, prior=reviewed)

    def test_a_pull_request_follow_up_under_another_setting_reviews_the_full_diff(self):
        head, base = self.review.git("rev-parse", "topic"), self.review.git("rev-parse", "main")

        def saved(*reviews):
            value = packet({})
            value["pr"].update(head_sha=head, base_sha=base)
            value["reviews"] = [{"id": str(n), "author": author, "submitted_at": f"2026-09-01T0{n}:00:00Z",
                                 "body": f"<!-- review-run head={at} workflow={tc.rr.WORKFLOW}{setting} -->"}
                                for n, (author, at, setting) in enumerate(reviews, 1)]
            path = self.review.root / "packet.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            return "--packet", path

        def refused(setting, *reviews):
            return "so review the full diff" in self.follow_up(setting, True, *saved(*reviews), code=1)

        none, auto = " execution=none", " execution=auto"
        self.assertTrue(refused("none", ("bot", head, auto)))
        self.assertTrue(refused("none", ("bot", head, "")))
        self.assertTrue(refused("auto", ("bot", head, none)))
        self.assertTrue(refused("none", ("bot", head, none), ("bot", head, auto)), "the latest review decides")
        self.follow_up("none", False, *saved(("bot", head, auto)))
        for reviews in ([("bot", head, none)], [("bot", base, auto)], [("bot", head, none), ("person", head, auto)]):
            self.follow_up("none", True, *saved(*reviews))

        reviewed, base = head, self.review.git("rev-parse", "main")
        self.review.commit({"notes.md": "fixed notes\n"}, "Fix")
        head = self.review.git("rev-parse", "topic")
        after = saved(("bot", reviewed, none))
        self.assertIn("so review the full diff", self.follow_up("auto", True, *after, prior=reviewed, code=1))
        self.follow_up("auto", False, *after, prior=reviewed)
        self.follow_up("none", True, *after, prior=reviewed)


if __name__ == "__main__":
    unittest.main()
