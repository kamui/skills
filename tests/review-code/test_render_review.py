#!/usr/bin/env python3
"""Exercise render_review.py through its CLI: records, reports, derivation, staging, --check and prior records.

Usage: python3 tests/review-code/test_render_review.py
Inputs: synthetic stores and packets, disposable Git repositories, the composition fixtures,
and an injected failure or interruption for each write step; no forge access.
Exit 0: all checks pass; 1: a check fails; 2: a subprocess cannot run.

Every successful fixture must write a record carrying the payload it validated, a batch
equal to that payload's projection, and a report carrying the summary body, each line
comment's full body, every ledger row, and each drafted reply exactly once. Every failure must leave no report and no consumable output, and a retry must
restore the clean run's bytes. The prior-record fixtures cover each refusal of the
one-hop check, a two-hop lineage that proves an open blocker again at each head, a prior
written while verifiers ruled on findings, settled premises a follow-up carries, a gap
tied to no file that only a task or a check settles, and a sibling fork that only the
caller's lineage check can reject.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[2] / "skills" / "review-code"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import forge_packet
import render_review as rr
import review_context as rc
import review_fixtures as fixtures

RENDER = SCRIPTS / "render_review.py"
HEAD, MERGE_BASE = fixtures.HEAD, fixtures.MERGE_BASE
TREE = "e" * 40
DELETED = "src/legacy-queue.ts"
MANIFEST = [{"path": "src/payments.ts", "status": "M"}, {"path": "src/retry-policy.ts", "status": "M"},
            {"path": "src/queue.ts", "status": "M"}, {"path": "docs/notes.md", "status": "M"}]
OUTPUTS = ("record.json", "payload.json", "batch.json")

# A subprocess that runs the finalizer with one injected fault: `write` fails staging the report, `promote` fails
# promoting it, `interrupt` raises KeyboardInterrupt there, and `kill` exits without cleanup there.
INJECT = r"""
import os, pathlib, sys
sys.path.insert(0, sys.argv[1])
import render_review
fault, sys.argv = sys.argv[2], ["render_review.py", *sys.argv[3:]]
real_replace, real_write = os.replace, pathlib.Path.write_bytes
def replace(src, dst):
    if str(dst).endswith("report.md"):
        if fault == "promote":
            raise PermissionError(13, "injected promotion failure", str(dst))
        if fault == "interrupt":
            raise KeyboardInterrupt
        if fault == "kill":
            os._exit(137)
    return real_replace(src, dst)
def write_bytes(self, data):
    if fault == "write" and self.name == "report.md.part":
        raise OSError(28, "injected write failure", str(self))
    return real_write(self, data)
os.replace, pathlib.Path.write_bytes = replace, write_bytes
sys.exit(render_review.main())
"""


def run(args, cwd=SKILL, stdin=None, env=None):
    return subprocess.run([sys.executable, *map(str, args)], cwd=cwd, input=stdin, capture_output=True, text=True, encoding="utf-8",
                          env=env)


def packet(threads):
    """A normalized packet pinning the fixture pull request, with the named threads."""
    return {"schema": "forge-packet/1", "repository_url": fixtures.REPO,
            "pr": {"title": "Retry charges", "body": "Closes #123.\n", "state": "OPEN", "merged": False, "base_ref": "main",
                   "base_sha": fixtures.BASE, "head_sha": HEAD, "repository_url": fixtures.REPO},
            "threads": [{"id": node, "is_resolved": False, "comments": [{"id": str(c), "body": "..."} for c in comments]}
                        for node, comments in threads.items()],
            "fingerprint": {"pr": {"title": "Retry charges", "body": "Closes #123.\n"},
                            "issues": [{"coordinate": "acme/payments#123", "title": "Retries", "body": "Reuse one key.",
                                        "comments": []}]}}


class Finalize(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.count = 0

    def tearDown(self):
        self.temp.cleanup()

    # --- fixtures -------------------------------------------------------------

    def directory(self, name="run"):
        self.count += 1
        private = self.root / f"{name}-{self.count}"
        private.mkdir()
        return private

    def store(self, private, manifest=None, snapshot=False):
        context = {"head": HEAD, "merge_base": MERGE_BASE, "manifest": copy.deepcopy(manifest or MANIFEST)}
        if snapshot:
            context["snapshot"] = {"head": HEAD, "tree": TREE}
        path = private / f"review-context-{HEAD}.json"
        path.write_text(json.dumps({"format": rc.STORE_FORMAT, "context": context}), encoding="utf-8")
        return path

    def composition(self, private, store, kind="pull-request"):
        value = fixtures.gate_composition()
        if kind == "pull-request":
            value["run"] = fixtures.base_composition()["run"]
        elif kind == "worktree":
            value["run"].update(target_kind="worktree", tree=TREE)
            value["run"].pop("target")
        value["record"]["paths"] = {"private_dir": str(private), "store": str(store), "composition": str(private / "composition.json"),
                                    "skill_root": str(SKILL)}
        return value

    def write(self, private, composition):
        (private / "composition.json").write_text(json.dumps(composition), encoding="utf-8")

    def finalize(self, private, store, *extra):
        return run([RENDER, "--store", store, *extra, private])

    def check(self, private, *extra):
        return run([RENDER, "--check", *extra, private])

    def consumables(self, private):
        return sorted(name for name in (*OUTPUTS, "report.md") if (private / name).exists())

    def succeeded(self, private, store, *extra, composition=None):
        """Finalize, then assert the record, payload, batch and report agree and --check reads the same lines."""
        result = self.finalize(private, store, *extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = (private / "report.md").read_text(encoding="utf-8")
        record = json.loads((private / "record.json").read_text(encoding="utf-8"))
        payload = json.loads((private / "payload.json").read_text(encoding="utf-8"))
        batch = json.loads((private / "batch.json").read_text(encoding="utf-8"))
        self.assertEqual(rr.validate(payload), [])
        self.assertEqual(batch, rr.emit_batch(payload))
        self.assertEqual((record["summary"], record["items"]), (payload["summary"], payload["items"]))
        self.assertEqual((record["schema"], record["workflow"]), (rr.RECORD_SCHEMA, rr.WORKFLOW))
        finalization = record["finalization"]
        self.assertEqual((finalization["protocol"], finalization["report"]), (rr.FINALIZATION_PROTOCOL, str(private / "report.md")))
        self.assertEqual(json.loads((private / "composition.json").read_text(encoding="utf-8")), composition,
                         "the reviewer's composition is never rewritten")
        self.assert_complete(report, payload, record, finalization["replies"])
        self.assertEqual(sorted(p.name for p in private.glob("*.part")), [])
        checked = self.check(private)
        self.assertEqual((checked.returncode, checked.stdout), (0, result.stdout))
        self.assertEqual(result.stdout.splitlines()[0], f"status {record['status']}")
        self.assertTrue(result.stdout.endswith(f"report {private / 'report.md'}\n"), result.stdout)
        return report, record

    def assert_complete(self, report, payload, record, replies):
        body = payload["summary"]["body"]
        self.assertEqual(report.count(body.rstrip("\n")), 1, "the summary body appears once")
        for item in payload["items"]:
            minor = item.get("priority") == "P3"
            prose = item["markdown"].removeprefix("**[P3] [consider] ")
            self.assertEqual(report.count(prose), 1, item.get("id", prose))
            if item["type"] != "observation":
                self.assertEqual(report.count(item["trailer"]), 1, item["id"])
                if item["anchor"]["type"] == "line" and not minor:
                    self.assertIn(f"### `{item['id']}`\n\n{item['markdown']}\n\n{item['trailer']}", report)
        accounting = record["record"]
        self.assertIn(f"- Repository: `{accounting['repository']}`", report.split("## Run", 1)[1])
        for row in accounting["requirements"]:
            self.assertIn(f"- `{row['source']}` ({row['class']}): {row['disposition']}. {row['evidence']}", report)
        for row in accounting["files"]:
            self.assertIn(f"- `{row['path']}`: {row['state']}", report)
        for row in accounting["check_evidence"]:
            self.assertIn(f"- `{row['check']}` at `{row['head']}`: {row['outcome']}", report)
        verification = accounting["verification"]
        for task in verification["tasks"]:
            self.assertIn(f"`{task['id']}`", report.split("## Verification", 1)[1])
        for item in verification["outstanding"]:
            self.assertIn(f"- Outstanding `{item['id']}`: {item['claim']} Settled by: {item['settled_by']}", report)
        for reply in replies:
            if reply["body"] is not None:
                self.assertEqual(report.count(reply["body"]), 1, reply["id"])
        for key, value in accounting["paths"].items():
            self.assertIn(f"`{value}`", report.split("## Artifacts", 1)[1], key)

    # --- targets and report contents --------------------------------------------

    def test_every_target_writes_the_one_record_shape(self):
        for kind in ("pull-request", "range", "worktree"):
            with self.subTest(kind=kind):
                private = self.directory(kind)
                store = self.store(private, snapshot=kind == "worktree")
                composition = self.composition(private, store, kind)
                self.write(private, composition)
                _report, record = self.succeeded(private, store, composition=composition)
                self.assertEqual((record["lineage"], record["prior_record"]), ([], None))
                self.assertEqual(record["run"]["target_kind"], kind)
                self.assertEqual(record["run"]["packet_context"], fixtures.CONTEXT if kind == "pull-request" else "none")
                self.assertEqual(record["run"]["supplied_inputs"], "no" if kind == "pull-request" else "yes")
                self.assertNotIn("profile", record)
                self.assertFalse((private / "fragments.md").exists() or (private / "addenda").exists())

    def test_clean_finding_question_observation_and_incomplete_reports(self):
        private = self.directory("clean")
        store = self.store(private)
        clean = self.composition(private, store)
        clean.update(findings=[], questions=[], observations=[])
        clean["summary"]["status"] = "Approved"
        clean["record"]["verification"] = fixtures.verification([])
        self.write(private, clean)
        report, _ = self.succeeded(private, store, composition=clean)
        self.assertNotIn("## Line comments", report)
        self.assertIn("## Verification\n\nNone recorded.", report)

        private = self.directory("items")
        store = self.store(private)
        items = self.composition(private, store)
        items["questions"][0]["anchor"] = {"type": "line", "path": "src/queue.ts", "start_line": 5, "end_line": 5, "side": "RIGHT"}
        self.write(private, items)
        report, _ = self.succeeded(private, store, composition=items)
        section = report.split("## Line comments", 1)[1].split("\n## ", 1)[0]
        self.assertIn("### `payments/retry-idempotency`", section)
        self.assertIn("### `queue/retry-order`", section)

        private = self.directory("incomplete")
        store = self.store(private)
        incomplete = self.composition(private, store)
        incomplete.update(findings=[], observations=[])
        incomplete["run"].update(files="incomplete", verification="incomplete", coverage="incomplete")
        incomplete["summary"]["status"] = "Incomplete"
        incomplete["record"]["files"][2].update(state="unreviewed", reason="Diff chunk missing.")
        incomplete["record"]["verification"] = fixtures.verification(
            [], outstanding=[fixtures.pending_work("premise-1", "a run on the target platform")])
        self.write(private, incomplete)
        report, _ = self.succeeded(private, store, composition=incomplete)
        self.assertIn("- `src/queue.ts`: unreviewed", report)

    def test_coverage_gaps_come_from_unreviewed_files(self):
        private = self.directory("gaps")
        store = self.store(private)
        value = self.composition(private, store)
        value["run"].pop("files")
        value["run"].pop("coverage")
        files = value["record"]["files"]
        files[1]["state"] = "unreviewed"
        files[2].update(state="unreviewed", reason="Diff chunk missing.")
        paths = [files[1]["path"], files[2]["path"]]
        self.write(private, value)
        _, record = self.succeeded(private, store, composition=value)
        self.assertEqual(record["run"]["coverage"], "incomplete")
        self.assertEqual(record["status"], "Changes Requested")
        body = record["summary"]["body"]
        gaps = body.split("## Coverage gaps\n\n")[1].split("\n\n")[0]
        self.assertEqual(gaps, "- `src/retry-policy.ts`\n- `src/queue.ts` — Diff chunk missing.")

        # A matching copy cannot change the order or suppress the explanation.
        value["summary"]["coverage_gaps"] = paths[::-1]
        self.write(private, value)
        _, explicit = self.succeeded(private, store, composition=value)
        self.assertEqual(explicit["summary"], record["summary"])
        for bad in ([], paths[:1], paths * 2, [paths[0], "other.ts"], paths + ["docs/notes.md"],
                    [paths[0], "src/payments.ts"], ["a gap"], [None]):
            with self.subTest(gaps=bad):
                value["summary"]["coverage_gaps"] = bad
                self.write(private, value)
                result = self.finalize(private, store)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("summary.coverage_gaps: coverage-gaps", result.stdout)
                self.assertEqual(self.consumables(private), [])
        del value["summary"]["coverage_gaps"]
        for bad_reason in (["text"], "two\nlines", "Read failed.\r- other.ts"):
            with self.subTest(reason=bad_reason):
                files[2]["reason"] = bad_reason
                self.write(private, value)
                result = self.finalize(private, store)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("record.files[2]: schema", result.stdout)
                self.assertEqual(self.consumables(private), [])

    def test_every_anchor_form_carries_each_body_once(self):
        private = self.directory("anchors")
        store = self.store(private, MANIFEST + [{"path": DELETED, "status": "D"}])
        composition = self.composition(private, store)
        line = fixtures.finding()
        span = fixtures.consider(id="payments/retry-span", anchor={"type": "line", "path": "src/payments.ts", "start_line": 40,
                                                                    "end_line": 44, "side": "LEFT"})
        span.pop("fix", None)
        whole = fixtures.consider(id="docs/notes-scope", title="Scope the notes to the release", anchor={"type": "file", "path": "docs/notes.md"},
                                  change="Scope `docs/notes.md` to this release.")
        whole.pop("fix", None)
        deleted = fixtures.consider(id="queue/legacy-callers", title="Keep the legacy queue callers working",
                                    anchor={"type": "file", "path": DELETED}, change=f"Restore `{DELETED}` or move its callers.")
        deleted.pop("fix", None)
        unknown = fixtures.consider(id="queue/unknown-origin", title="Name the queue's origin", anchor={"type": "file", "path": "src/queue.ts", "side": "UNKNOWN"},
                                    change="Name where `src/queue.ts` is generated from.")
        unknown.pop("fix", None)
        line_question = copy.deepcopy(composition["questions"][0])
        line_question.update(id="queue/retry-line", title="Must line five retry?",
                             anchor={"type": "line", "path": "src/queue.ts", "start_line": 5, "end_line": 5, "side": "RIGHT"})
        composition["findings"] = [line, span, whole, deleted, unknown]
        composition["questions"].append(line_question)
        composition["record"]["files"].append({"path": DELETED, "state": "reviewed"})
        self.write(private, composition)
        report, _ = self.succeeded(private, store, composition=composition)
        section = report.split("## Line comments", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(section.count("### "), 2, section)
        for body_carried in ("payments/retry-span", "docs/notes-scope", "queue/legacy-callers", "queue/unknown-origin", "queue/retry-order"):
            self.assertNotIn(f"### `{body_carried}`", report)

    def test_skipped_command_in_inline_finding_or_reply_blocks_finalization(self):
        private = self.directory()
        store = self.store(private)
        composition = self.composition(private, store)
        composition["record"]["check_evidence"].append({
            "check": "billing", "head": HEAD, "outcome": "skipped", "command": "make bill",
            "unverified": "charge retries", "reason": "Uses a live service.", "rerun": "Use a stub."})
        composition["findings"][0]["trigger"] = "A caller runs `make  bill`."
        composition["run"]["prior_head"] = fixtures.PRIOR
        composition["run"].pop("packet_context")
        composition["prior_items"] = [
            {"id": "queue/old-fixed", "classification": "fixed", "action": "must-fix", "note": "Fixed at the head.",
             "reply": "Fixed for `make bill`.", "thread_id": "PRRT_fixed", "comment_id": 101}]
        (private / "packet.json").write_text(json.dumps(packet({"PRRT_fixed": [101]})), encoding="utf-8")
        self.write(private, composition)
        refused = self.finalize(private, store, "--packet", private / "packet.json")
        self.assertEqual(refused.returncode, 1, refused.stderr)
        for location in ("findings[0]", "prior_items[0].reply"):
            self.assertIn(f"{location}: check-evidence:", refused.stdout)
        self.assertEqual(self.consumables(private), [])

    def test_prior_items_persist_replies_with_trailers_privately(self):
        private = self.directory("prior")
        store = self.store(private)
        composition = self.composition(private, store)
        composition["run"]["prior_head"] = fixtures.PRIOR
        composition["prior_items"] = [
            {"id": "queue/old-fixed", "classification": "fixed", "action": "must-fix", "note": "Fixed at the head.",
             "reply": "Fixed: the key is reused.\n", "thread_id": "PRRT_fixed", "comment_id": 101},
            {"id": "queue/old-open", "classification": "still-open", "action": "consider", "note": "Still open.",
             "reply": "Still open: see `src/queue.ts:5`, and ``` fences ```.", "thread_id": "PRRT_open", "comment_id": 201},
            {"id": "docs/old-unverifiable", "classification": "not-verifiable", "action": "question", "note": "Needs the owner.",
             "reply": "Cannot verify without the benchmark.", "thread_id": "PRRT_nv", "comment_id": 301},
            {"id": "api/old-disputed", "classification": "disputed", "action": "consider", "note": "Author declined twice.",
             "reply": None, "thread_id": "PRRT_disputed", "comment_id": 401},
            {"id": "cli/old-accepted", "classification": "accepted", "action": "consider", "note": "Risk accepted by the owner.",
             "thread_id": "PRRT_accepted", "comment_id": 501},
            {"id": "log/old-obsolete", "classification": "obsolete", "action": "consider", "note": "The code is gone.",
             "thread_id": None, "comment_id": None},
        ]
        threads = packet({"PRRT_fixed": [101, 102], "PRRT_open": [201], "PRRT_nv": [301], "PRRT_disputed": [401],
                          "PRRT_accepted": [501], "PRRT_other": [601]})
        (private / "packet.json").write_text(json.dumps(threads), encoding="utf-8")
        composition["run"].pop("packet_context")  # the packet's
        self.write(private, composition)
        report, record = self.succeeded(private, store, "--packet", private / "packet.json", composition=composition)
        self.assertEqual(record["run"]["packet_context"], forge_packet.packet_context(threads))
        trailer = "<!-- prior-item id={} classification={} head=" + HEAD + " -->"
        self.assertEqual([(r["id"], r["thread_id"], r["comment_id"], r["body"]) for r in record["finalization"]["replies"]], [
            ("queue/old-fixed", "PRRT_fixed", 101, "Fixed: the key is reused.\n\n" + trailer.format("queue/old-fixed", "fixed")),
            ("queue/old-open", "PRRT_open", 201,
             "Still open: see `src/queue.ts:5`, and ``` fences ```.\n\n" + trailer.format("queue/old-open", "still-open")),
            ("docs/old-unverifiable", "PRRT_nv", 301, "Cannot verify without the benchmark."),
            ("api/old-disputed", "PRRT_disputed", 401, None),
            ("cli/old-accepted", "PRRT_accepted", 501, None),
            ("log/old-obsolete", None, None, None),
        ])
        self.assertIn("````markdown\nStill open:", report, "a fence longer than any backtick run in the reply")
        self.assertIn("### `log/old-obsolete`: obsolete\n\nNo forge thread. No drafted reply.", report)
        public = "".join((private / name).read_text(encoding="utf-8") for name in ("payload.json", "batch.json"))
        for field in ("Fixed: the key is reused.", "PRRT_fixed", "prior-item id="):
            self.assertNotIn(field, public, "reply fields stay private")

    def test_minor_findings_without_threads_follow_their_ids(self):
        trailer = ("<!-- finding id={} head=" + fixtures.PRIOR + " priority={} action=consider blocking=false kind=bug -->").format
        run_trailer = "<!-- review-run head=" + fixtures.PRIOR + " workflow=v5b-61 -->"
        names = ("fixed", "failed", "silent", "declined", "promoted", "file")
        body = "\n\n".join([*(trailer(f"queue/{name}", "P3") for name in names), "```\n" + trailer("queue/quoted", "P3") + "\n```", run_trailer])

        def items(*skip, **changes):
            given = dict(fixed="fixed", failed="still-open", silent="accepted", declined="accepted", promoted="still-open", file="still-open")
            given.update(changes)
            return [{"id": f"queue/{name}", "classification": given[name], "action": "consider", "note": f"Checked {name} at the head."}
                    for name in names if name not in skip]

        def attempt(prior_items, rendered=("failed", "promoted", "file"), reviews=(("reviewer", body),), threads=None):
            private = self.directory("minor")
            store = self.store(private)
            saved = json.loads(store.read_text(encoding="utf-8"))
            saved["context"]["delta"] = {"prior_head": fixtures.PRIOR}
            store.write_text(json.dumps(saved), encoding="utf-8")
            composition = self.composition(private, store)
            anchors = {"file": {"type": "file", "path": "docs/notes.md"}}
            composition["findings"] = [
                fixtures.consider(id=f"queue/{name}", title=f"Fix {name}", priority="P2" if name == "promoted" else "P3",
                                  **({"anchor": anchors[name]} if name in anchors else {})) for name in rendered]
            composition["questions"], composition["observations"] = [], []
            composition["summary"]["status"] = "Approved"
            composition["record"]["verification"] = fixtures.verification([])
            composition["prior_items"] = prior_items
            value = packet(threads or {})
            value["reviews"] = [{"id": str(n), "author": author, "submitted_at": f"2026-09-01T0{n}:00:00Z", "body": text}
                                for n, (author, text) in enumerate(reviews, 1)]
            composition["run"]["packet_context"] = forge_packet.packet_context(value)
            (private / "packet.json").write_text(json.dumps(value), encoding="utf-8")
            self.write(private, composition)
            return private, store, composition

        def refused(message, *args, **kwargs):
            private, store, _ = attempt(*args, **kwargs)
            result = self.finalize(private, store, "--packet", private / "packet.json")
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(message, result.stdout)

        private, store, composition = attempt(items())
        _, record = self.succeeded(private, store, "--packet", private / "packet.json", composition=composition)
        text = record["summary"]["body"]
        batch = json.loads((private / "batch.json").read_text(encoding="utf-8"))
        self.assertTrue(text.startswith("**Approved (advisory)** — no must-fix findings; 1 optional improvement, 2 minor findings.\n"), text)
        self.assertEqual(["queue/promoted" in comment["body"] for comment in batch["comments"]], [True])
        visible, details = text.split("Review details</summary>")
        for name in ("fixed", "silent", "declined"):
            self.assertNotIn(name, visible)
            self.assertIn(f"- `queue/{name}` — ", details.split("## Settled findings")[1])
        for name in ("failed", "file"):
            self.assertEqual(visible.count(f"finding id=queue/{name} "), 1)
        self.assertEqual(visible.count("Fix promoted"), 1)
        self.assertNotIn("## Prior findings", text)
        self.assertEqual([r["body"] for r in record["finalization"]["replies"]], [None] * 6)

        refused("the prior review's minor finding `queue/silent` is unclassified", items("silent"))
        refused("`queue/failed` is still-open and has no thread", items(), rendered=("promoted", "file"))
        refused("`queue/fixed` is fixed, so it is settled", items(), rendered=("failed", "promoted", "file", "fixed"))
        # An older summary's finding that got its own thread keeps the thread rules.
        threads = {"T1": [1]}
        private, store, composition = attempt(items(), threads=threads)
        value = json.loads((private / "packet.json").read_text(encoding="utf-8"))
        value["threads"][0]["comments"][0]["body"] = trailer("queue/failed", "P2")
        (private / "packet.json").write_text(json.dumps(value), encoding="utf-8")
        self.assertIn("would post a duplicate comment", self.finalize(private, store, "--packet", private / "packet.json").stdout)
        # Another author's review at the same head does not have to be classified.
        private, store, composition = attempt(items(), reviews=(("reviewer", body), ("other", trailer("other/a", "P3") + "\n" + run_trailer)))
        self.succeeded(private, store, "--packet", private / "packet.json", composition=composition)

    def test_missing_accounting_is_refused(self):
        removals = [("record",)] + [("record", key) for key in
                                    ("repository", "requirements", "files", "check_evidence", "verification")]
        removals += [("record", "verification", key) for key in ("tasks", "outstanding")]
        for path in removals:
            with self.subTest(missing=".".join(path)):
                private = self.directory("accounting")
                store = self.store(private)
                composition = self.composition(private, store)
                target = composition
                for key in path[:-1]:
                    target = target[key]
                del target[path[-1]]
                self.write(private, composition)
                (private / "report.md").write_text("stale success\n", encoding="utf-8")
                result = self.finalize(private, store)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("accounting failed with exit 1; later stages did not run:", result.stdout)
                self.assertIn(": accounting: ", result.stdout)
                if path == ("record", "verification"):
                    self.assertIn('{"tasks": [], "outstanding": []}', result.stdout)
                    self.assertNotIn("write an empty list", result.stdout)
                self.assertEqual(self.consumables(private), [])

    def test_accounting_contradictions_are_refused(self):
        cases = [
            ("file-accounting", lambda r: r["files"].pop()),
            ("check-evidence", lambda r: r["check_evidence"][0].update(head=fixtures.PRIOR)),
            ("verification", lambda r: r["verification"].update(tasks=[])),
            ("requirements", lambda r: r["requirements"][0].update({"class": "wish"})),
            ("record-paths", lambda r: r["paths"].update(evidence_packet="evidence.md")),
            ("coverage-gaps", lambda r: r["verification"]["outstanding"].append(fixtures.pending_work("premise-2", "a run"))),
        ]
        for rule, change in cases:
            with self.subTest(rule=rule):
                private = self.directory("contradiction")
                store = self.store(private)
                composition = self.composition(private, store)
                change(composition["record"])
                self.write(private, composition)
                result = self.finalize(private, store)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("compose failed with exit 1", result.stdout)
                self.assertIn(f": {rule}: ", result.stdout)
                self.assertEqual(self.consumables(private), [])

    def test_invalid_reply_ids_and_packets(self):
        good = {"id": "queue/old-open", "classification": "still-open", "action": "consider", "note": "Still open.",
                "reply": "Still open.", "thread_id": "PRRT_open", "comment_id": 201}
        cases = [
            ("unknown thread", {"thread_id": "PRRT_missing"}, "names no thread in the packet"),
            ("not the first comment", {"comment_id": 202}, "is not the first comment"),
            ("reply without thread", {"thread_id": None, "comment_id": None}, "needs the packet's `thread_id`"),
            ("half the ids", {"comment_id": None}, "both set, or both null"),
            ("string comment id", {"comment_id": "201"}, "both set, or both null"),
            ("disputed reply", {"classification": "disputed"}, "drafts no `reply`"),
            ("authored trailer", {"reply": f"Open.\n\n<!-- prior-item id=queue/old-open classification=still-open head={HEAD} -->"},
             "carries a prior-item trailer"),
            ("empty reply", {"reply": " "}, "drafted reply prose, or null"),
            ("no packet", {}, "pass `--packet`"),
        ]
        threads = packet({"PRRT_open": [201, 202]})
        for name, change, needle in cases:
            with self.subTest(name):
                private = self.directory("reply")
                store = self.store(private)
                composition = self.composition(private, store)
                composition["run"]["prior_head"] = fixtures.PRIOR
                composition["prior_items"] = [dict(good, **change)]
                if name != "no packet":
                    composition["run"].pop("packet_context")
                self.write(private, composition)
                (private / "packet.json").write_text(json.dumps(threads), encoding="utf-8")
                extra = [] if name == "no packet" else ["--packet", private / "packet.json"]
                result = self.finalize(private, store, *extra)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("accounting failed with exit 1", result.stdout)
                self.assertIn("prior_items[0]: prior-reply: ", result.stdout)
                self.assertIn(needle, result.stdout)
                self.assertEqual(self.consumables(private), [])
        private = self.directory("packet")
        store = self.store(private)
        composition = self.composition(private, store)
        composition["prior_items"] = [good]
        self.write(private, composition)
        (private / "packet.json").write_text(json.dumps({"schema": "forge-packet/0"}), encoding="utf-8")
        result = self.finalize(private, store, "--packet", private / "packet.json")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("packet: schema:", result.stdout)
        result = self.finalize(private, store, "--packet", private / "absent.json")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("cannot read packet", result.stdout)

    def test_non_utf8_stdio_keeps_the_bytes(self):
        outputs = []
        for encoding in ("utf-8", "latin-1"):
            private = self.directory("stdio")
            store = self.store(private)
            composition = self.composition(private, store)
            self.assertIn("—", composition["summary"]["issue_fit"], "the fixture carries non-ASCII prose")
            self.write(private, composition)
            result = run([RENDER, "--store", store, private], env=dict(os.environ, PYTHONIOENCODING=encoding))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            outputs.append({name: (private / name).read_bytes().replace(str(private).encode("utf-8"), b"<private>")
                            for name in (*OUTPUTS, "report.md")})
            self.assertIn("Partial — retry", json.loads(outputs[-1]["payload.json"])["summary"]["body"])
        self.assertEqual(outputs[0], outputs[1])

    def test_malformed_inputs(self):
        private = self.directory("malformed")
        store = self.store(private)
        (private / "composition.json").write_text("{not json", encoding="utf-8")
        result = self.finalize(private, store)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("derive failed with exit 2", result.stdout)
        (private / "composition.json").write_text("[]", encoding="utf-8")
        result = self.finalize(private, store)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("input: schema:", result.stdout)
        self.write(private, self.composition(private, store))
        result = self.finalize(private, private / "absent-store.json")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("derive failed with exit 2", result.stdout)
        store.write_text(json.dumps({"format": "other"}), encoding="utf-8")
        result = self.finalize(private, store)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("store: schema:", result.stdout)
        missing = run([RENDER, private])
        self.assertEqual(missing.returncode, 2, missing.stderr)
        self.assertIn("--store is required", missing.stderr)
        stray = run([RENDER, "--store", store, "--head", HEAD, private])
        self.assertEqual(stray.returncode, 2, stray.stderr)
        self.assertEqual(self.consumables(private), [])

    # --- staging, failures, retries ------------------------------------------

    def clean_run(self):
        private = self.directory("clean-run")
        store = self.store(private)
        composition = self.composition(private, store)
        self.write(private, composition)
        self.succeeded(private, store, composition=composition)
        outputs = {name: (private / name).read_bytes() for name in (*OUTPUTS, "report.md", "composition.json")}
        return private, store, composition, outputs

    def assert_restored(self, private, store, composition, outputs):
        self.write(private, composition)
        retry = self.finalize(private, store)
        self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)
        self.assertEqual({name: (private / name).read_bytes() for name in outputs}, outputs, "a retry restores the clean run")

    def test_compose_refusal_leaves_nothing_consumable_and_a_retry_restores(self):
        private, store, composition, outputs = self.clean_run()
        broken = copy.deepcopy(composition)
        broken["summary"]["status"] = "Approved"
        self.write(private, broken)
        result = self.finalize(private, store)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("compose failed with exit 1; later stages did not run:", result.stdout)
        self.assertEqual(self.consumables(private), [])
        self.assertNotEqual(self.check(private).returncode, 0)
        self.assert_restored(private, store, composition, outputs)

    def test_write_promotion_and_interruption_failures(self):
        private, store, composition, outputs = self.clean_run()
        # An uncaught KeyboardInterrupt ends Python by SIGINT once its cleanup ran.
        for fault, status in (("write", 2), ("promote", 2), ("interrupt", -2), ("kill", 137)):
            with self.subTest(fault=fault):
                result = run(["-c", INJECT, SCRIPTS, fault, "--store", store, private])
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                self.assertFalse((private / "report.md").exists(), "no report without a complete run")
                if fault != "kill":
                    self.assertEqual(self.consumables(private), [], "cleanup removes what this run promoted")
                    self.assertEqual(sorted(p.name for p in private.glob("*.part")), [])
                if fault in ("write", "promote"):
                    self.assertIn("cannot write output", result.stderr)
                checked = self.check(private)
                self.assertEqual(checked.returncode, 1, checked.stdout)
                self.assertIn("unconsumable:", checked.stdout)
                self.assert_restored(private, store, composition, outputs)
        # A hard kill between promotions leaves earlier outputs without the report; they never read as success.
        run(["-c", INJECT, SCRIPTS, "kill", "--store", store, private])
        self.assertTrue(self.consumables(private))
        self.assertIn("does not exist, so its finalization did not complete", self.check(private).stdout)

    def test_stale_outputs_are_removed_first(self):
        private = self.directory("stale")
        store = self.store(private)
        composition = self.composition(private, store)
        self.write(private, composition)
        for name in (*OUTPUTS, "report.md", "payload.json.part", "fragments.md"):
            (private / name).write_text("stale success\n", encoding="utf-8")
        self.succeeded(private, store, composition=composition)
        self.assertFalse((private / "fragments.md").exists(), "a retired profile's output never reads as this run's")
        blocked = self.directory("blocked")
        (blocked / "report.md").mkdir()
        self.write(blocked, self.composition(blocked, store))
        result = self.finalize(blocked, store)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("cannot remove stale output", result.stderr)

    # --- consumers ----------------------------------------------------------------

    def test_check_refuses_unknown_incomplete_and_retired_records(self):
        private, _store, _composition, _outputs = self.clean_run()
        record = json.loads((private / "record.json").read_text(encoding="utf-8"))
        cases = (
            ("retired gate record", dict(record, schema="implementation-gate-record/2"), "not `review-code-record/1`"),
            ("unknown protocol", dict(record, finalization={"protocol": "review-code-finalization/1", "report": str(private / "report.md")}),
             "not `review-code-finalization/2`"),
            ("no finalization", {k: v for k, v in record.items() if k != "finalization"}, "carries no finalization marker"),
            ("missing report", dict(record, finalization=dict(record["finalization"], report=str(private / "absent.md"))), "does not exist"),
            ("another directory's report", dict(record, finalization=dict(record["finalization"], report=str(self.root / "report.md"))),
             None),
        )
        (self.root / "report.md").write_text("elsewhere\n", encoding="utf-8")
        for name, doc, needle in cases:
            with self.subTest(name):
                (private / "record.json").write_text(json.dumps(doc), encoding="utf-8")
                result = self.check(private)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(needle or "not this directory's", result.stdout)
        (private / "record.json").write_text(json.dumps(record), encoding="utf-8")
        (private / "batch.json").unlink()
        self.assertIn("batch.json is missing", self.check(private).stdout)
        self.assertEqual(self.check(self.directory("empty")).returncode, 1)

    def test_symlinked_install_records_and_runs_from_the_installed_root(self):
        installed = self.root / "home" / ".claude" / "skills" / "review-code"
        installed.parent.mkdir(parents=True)
        installed.symlink_to(SKILL, target_is_directory=True)
        private = self.directory("symlinked")
        store = self.store(private)
        composition = self.composition(private, store)
        composition["record"]["paths"].pop("skill_root")
        self.write(private, composition)
        finalized = run([installed / "scripts" / "render_review.py", "--store", store, private], cwd=self.root)
        self.assertEqual(finalized.returncode, 0, finalized.stdout + finalized.stderr)
        record = json.loads((private / "record.json").read_text(encoding="utf-8"))
        recorded = Path(record["record"]["paths"]["skill_root"])
        self.assertEqual(recorded, installed)
        render = recorded / "scripts" / "render_review.py"
        checked = run([render, "--check", "--head", HEAD, private], cwd=self.root)
        self.assertEqual((checked.returncode, checked.stdout), (0, finalized.stdout))
        emitted = run([render, "--emit-batch", private / "payload.json"], cwd=self.root)
        self.assertEqual(emitted.returncode, 0, emitted.stdout + emitted.stderr)
        self.assertEqual(json.loads(emitted.stdout), json.loads((private / "batch.json").read_text(encoding="utf-8")))


# --- mechanical fields derived from the store and packet ----------------------------------------------------------

MESSAGE = "Keep the key\n\nReuse one idempotency key per logical charge.\n\n"


class Derive(unittest.TestCase):
    """Omitted mechanical fields come from the store, packet and specs; explicit copies are checked."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.count = 0
        self.stores: dict[str, Path] = {}
        for directory in ("src", "docs"):
            (self.repo / directory).mkdir(parents=True)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.write_files({"AGENTS.md": "Root rules.\n", "docs/notes.md": "notes\n"})
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "retries")
        self.write_files({"docs/notes.md": "notes, changed\n"}, changed=42)
        self.git("add", ".")
        self.git("commit", "-q", "--cleanup=verbatim", "-m", MESSAGE)
        self.head = self.git("rev-parse", "HEAD")

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, encoding="utf-8",
                              check=True).stdout.strip()

    def write_files(self, extra, changed=None):
        for name, count in (("src/payments.ts", 60), ("src/retry-policy.ts", 30), ("src/queue.ts", 10)):
            lines = [f"changed {i}" if changed and i in (changed, 18, 5) else f"line {i}" for i in range(1, count + 1)]
            (self.repo / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        for name, text in extra.items():
            (self.repo / name).write_text(text, encoding="utf-8")

    def store(self, kind):
        if kind not in self.stores:
            path = self.root / f"store-{kind}.json"
            if kind == "worktree":
                (self.repo / "src" / "queue.ts").write_text("uncommitted\n", encoding="utf-8")
                args = ["--worktree", "--merge-base", self.base]
            else:
                args = ["--merge-base", self.base, "--head", self.head]
            built = run([SCRIPTS / "review_context.py", *args, "--store", path], cwd=self.repo)
            self.assertEqual(built.returncode, 0, built.stderr)
            self.stores[kind] = path
        return self.stores[kind]

    def context(self, kind):
        return json.loads(self.store(kind).read_text(encoding="utf-8"))["context"]

    def directory(self):
        self.count += 1
        private = self.root / f"private-{self.count}"
        private.mkdir()
        return private

    def authored(self, private, kind):
        """What the reviewer writes: judgments, prose, and only the mechanical fields no saved input owns."""
        value = fixtures.gate_composition()
        value["run"] = {"files": "complete", "verification": "complete", "coverage": "complete", "specs": []}
        if kind != "pull-request":
            value["run"].update(base_ref="main", base_sha=self.base, issues=["acme/payments#123"], change_description=MESSAGE,
                                specs=["spec/retries"])
        if kind == "range":
            value["run"].update(target_kind="range", target="main...HEAD")
        record = value["record"]
        record["repository"] = str(self.repo)
        del record["paths"]
        head = self.context(kind)["head"]
        for row in record["check_evidence"]:
            if row["head"] == fixtures.HEAD:
                row["head"] = head
        return value

    def explicit(self, private, kind, packet_path=None):
        """The same review with every mechanical field transcribed."""
        value = self.authored(private, kind)
        context = self.context(kind)
        value["run"].update(head=context["head"], merge_base=context["merge_base"], base_ref="main", base_sha=self.base,
                            issues=["acme/payments#123"], merged=False, target_kind=kind,
                            supplied_inputs="yes" if value["run"]["specs"] else "no")
        if kind == "pull-request":
            value["run"]["repository_url"] = fixtures.REPO
            value["run"]["packet_context"] = forge_packet.packet_context(json.loads(Path(packet_path).read_text(encoding="utf-8")))
        if kind == "worktree":
            value["run"]["tree"] = context["snapshot"]["tree"]
        value["record"]["paths"] = {"private_dir": str(private), "store": str(self.store(kind)),
                                    "composition": str(private / "composition.json"), "skill_root": str(SKILL)}
        value["record"]["lineage"] = []
        return value

    def record_candidates(self, kind):
        """Record the seven candidates the example answers."""
        line = "src/{}:{} | A client retries. | The charge is sent twice. | Reuse one key."
        for letter, lines in (("A", (("payments.ts", 42), ("queue.ts", 1), ("retry-policy.ts", 18))),
                              ("B", (("payments.ts", 41), ("queue.ts", 1), ("payments.ts", 40), ("queue.ts", 2)))):
            text = "\n".join(line.format(*place) for place in lines)
            result = run([SCRIPTS / "review_context.py", "--from", self.store(kind), "--record", letter, "--reader"], cwd=self.repo, stdin=text)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def forge_packet(self, private, **pr):
        value = packet({})
        value["pr"].update({"base_sha": self.base, "head_sha": self.head, **pr})
        path = private / "packet.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def args(self, private, kind):
        return ["--packet", self.forge_packet(private)] if kind == "pull-request" else []

    def finalize(self, private, kind, *extra, composition=None):
        if composition is not None:
            (private / "composition.json").write_text(json.dumps(composition), encoding="utf-8")
        return run([RENDER, "--store", self.store(kind), *extra, private], cwd=self.repo)

    def refused(self, result, stage, needle, private):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"{stage} failed with exit 1; later stages did not run:", result.stdout)
        self.assertIn(needle, result.stdout)
        self.assertEqual(sorted(n for n in (*OUTPUTS, "report.md") if (private / n).exists()), [])

    def test_packet_supplies_missing_repository(self):
        kind = "pull-request"
        private = self.directory()
        extra = self.args(private, kind)
        value = self.authored(private, kind)
        del value["record"]["repository"]

        def check(expected):
            result = self.finalize(private, kind, *extra, composition=value)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            record = json.loads((private / "record.json").read_text(encoding="utf-8"))
            self.assertEqual(record["record"]["repository"], expected)

        self.assertNotIn("repository", self.context(kind))
        check("acme/payments")
        self.git("remote", "add", "origin", "https://github.com/fork/payments.git")
        self.stores.clear()
        check("fork/payments")
        value["record"]["repository"] = "explicit/payments"
        check("explicit/payments")

    def test_packet_without_a_safe_repository_name_still_requires_one(self):
        kind = "pull-request"
        private = self.directory()
        path = self.forge_packet(private)
        saved = json.loads(path.read_text(encoding="utf-8"))
        value = self.authored(private, kind)
        del value["record"]["repository"]
        for url in ("https://example.org/payments", "https://example.org/acme/payments%3Ftoken"):
            with self.subTest(url=url):
                saved["repository_url"] = url
                path.write_text(json.dumps(saved), encoding="utf-8")
                result = self.finalize(private, kind, "--packet", path, composition=value)
                self.refused(result, "accounting", "`repository` is required", private)

    def test_targets_derive_identity_paths_and_packet_identity(self):
        for kind in ("pull-request", "range", "worktree"):
            with self.subTest(kind=kind):
                private = self.directory()
                extra = self.args(private, kind)
                result = self.finalize(private, kind, *extra, composition=self.authored(private, kind))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                record = json.loads((private / "record.json").read_text(encoding="utf-8"))
                derived_run, paths = record["run"], record["record"]["paths"]
                context = self.context(kind)
                self.assertEqual((derived_run["head"], derived_run["merge_base"], derived_run["base_sha"]),
                                 (context["head"], context["merge_base"], self.base))
                if kind == "pull-request":
                    self.assertEqual((derived_run["target_kind"], derived_run["repository_url"], derived_run["merged"],
                                      derived_run["issues"], derived_run["supplied_inputs"]),
                                     ("pull-request", fixtures.REPO, False, ["acme/payments#123"], "no"))
                    digest = forge_packet.packet_context(json.loads(Path(extra[1]).read_text(encoding="utf-8")))
                    self.assertEqual(derived_run["packet_context"], digest)
                    self.assertIn(f"packet_context={digest} supplied_inputs=no ", record["summary"]["trailer"])
                else:
                    self.assertEqual((derived_run["packet_context"], derived_run["supplied_inputs"], derived_run["specs"]),
                                     ("none", "yes", ["spec/retries"]))
                if kind == "worktree":
                    self.assertEqual((derived_run["target_kind"], derived_run["tree"]), ("worktree", context["snapshot"]["tree"]))
                self.assertEqual(paths, {"private_dir": str(private), "store": str(self.store(kind)),
                                         "composition": str(private / "composition.json"), "skill_root": str(SKILL)})
                self.assertEqual(record["finalization"]["inputs"], {"store": str(self.store(kind)), "prior_record": None,
                                                                    "packet": str(extra[1]) if kind == "pull-request" else None})

                # Parity: the transcribed composition of the same review renders the same bytes.
                twin = self.directory()
                twin_extra = self.args(twin, kind)
                same = self.finalize(twin, kind, *twin_extra,
                                     composition=self.explicit(twin, kind, twin_extra[1] if twin_extra else None))
                self.assertEqual(same.returncode, 0, same.stdout + same.stderr)
                for name in ("payload.json", "batch.json"):
                    self.assertEqual((private / name).read_text(encoding="utf-8"), (twin / name).read_text(encoding="utf-8"), name)

    def test_explicit_conflicts_are_refused(self):
        other = "f" * 40
        cases = [  # (target, change to the composition, packet change, needle)
            ("pull-request", {"run": {"head": other}}, {}, f"`head=\"{other}\"` conflicts"),
            ("pull-request", {"run": {"merge_base": other}}, {}, f"`merge_base=\"{other}\"` conflicts"),
            ("pull-request", {"run": {"base_sha": other}}, {}, f"`base_sha=\"{other}\"` conflicts"),
            ("pull-request", {"run": {"base_ref": "release"}}, {}, "`base_ref=\"release\"` conflicts"),
            ("pull-request", {"run": {"repository_url": "https://github.com/acme/other"}}, {}, "`repository_url=\"https://github.com/acme/other\"` conflicts"),
            ("pull-request", {"run": {"issues": []}}, {}, "`issues=[]` conflicts"),
            ("pull-request", {"run": {"merged": True}}, {}, "`merged=true` conflicts"),
            ("pull-request", {"run": {"target_kind": "range"}}, {}, "`target_kind=\"range\"` conflicts"),
            ("pull-request", {"run": {"packet_context": "0" * 64}}, {}, f"`packet_context=\"{'0' * 64}\"` conflicts"),
            ("pull-request", {"run": {"supplied_inputs": "yes"}}, {}, "`supplied_inputs=\"yes\"` conflicts with \"no\" from `run.specs`"),
            ("pull-request", {}, {"head_sha": other}, f"the packet pins head `{other}`"),
            ("range", {"run": {"merged": True}}, {}, "`merged=true` conflicts with false from a local target"),
            ("range", {"record": {"paths": {"skill_root": "/elsewhere/review-code"}}}, {}, "`skill_root=\"/elsewhere/review-code\"` conflicts"),
            ("range", {"record": {"paths": {"private_dir": "/tmp/another"}}}, {}, "`private_dir=\"/tmp/another\"` conflicts"),
            ("range", {"record": {"paths": {"store": "/tmp/another.json"}}}, {}, "`store=\"/tmp/another.json\"` conflicts"),
            ("range", {"record": {"lineage": ["/tmp/elsewhere/record.json"]}}, {}, "`lineage=[\"/tmp/elsewhere/record.json\"]` conflicts"),
            ("worktree", {"run": {"tree": other}}, {}, f"`tree=\"{other}\"` conflicts"),
            ("worktree", {"run": {"target_kind": "range"}}, {}, "`target_kind=\"range\"` conflicts"),
        ]
        for kind, change, pr, needle in cases:
            with self.subTest(needle):
                private = self.directory()
                composition = self.authored(private, kind)
                composition["run"].update(change.get("run", {}))
                record = change.get("record", {})
                if "paths" in record:
                    composition["record"]["paths"] = dict(record["paths"])
                if "lineage" in record:
                    composition["record"]["lineage"] = record["lineage"]
                extra = self.args(private, kind)
                if pr:
                    self.forge_packet(private, **pr)
                result = self.finalize(private, kind, *extra, composition=composition)
                self.refused(result, "derive", needle, private)

        # Explicit copies that agree are accepted, and so is a path spelled through a symlinked directory.
        private = self.directory()
        (self.root / "alias").symlink_to(private)
        composition = self.authored(private, "range")
        composition["run"].update(merged=False, supplied_inputs="yes")
        composition["record"]["paths"] = {"private_dir": str(self.root / "alias")}
        result = self.finalize(private, "range", composition=composition)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_packet_context_follows_the_saved_packet(self):
        """An edited packet changes the digest the finalizer derives; a copy computed before the edit is refused."""
        private = self.directory()
        path = self.forge_packet(private)
        early = forge_packet.packet_context(json.loads(path.read_text(encoding="utf-8")))
        edited = json.loads(path.read_text(encoding="utf-8"))
        edited["fingerprint"]["issues"][0]["comments"] = [{"id": "7", "author": "octocat", "created_at": "2026-09-01T12:00:00Z",
                                                           "updated_at": "2026-09-01T12:00:00Z", "body": "Added later."}]
        path.write_text(json.dumps(edited), encoding="utf-8")
        composition = self.authored(private, "pull-request")
        composition["run"]["packet_context"] = early
        result = self.finalize(private, "pull-request", "--packet", path, composition=composition)
        self.refused(result, "derive", f"`packet_context=\"{early}\"` conflicts", private)
        del composition["run"]["packet_context"]
        result = self.finalize(private, "pull-request", "--packet", path, composition=composition)
        self.assertEqual(result.returncode, 0, result.stdout)
        record = json.loads((private / "record.json").read_text(encoding="utf-8"))
        self.assertEqual(record["run"]["packet_context"], forge_packet.packet_context(edited))
        self.assertNotEqual(record["run"]["packet_context"], early)

    def test_missing_authoritative_fields_and_inputs(self):
        cases = [
            ("merged unknown", "pull-request", {"merged": None}, "`merged` is omitted and the packet does not establish it"),
            ("no base", "pull-request", {"base_sha": ""}, "`base_sha` is omitted and the packet does not establish it"),
            ("no packet", "pull-request", "no-packet", "`packet_context` must be the 64-character"),
            ("no snapshot", "range", "worktree-without-snapshot", "`tree` is omitted and"),
        ]
        for name, kind, change, needle in cases:
            with self.subTest(name):
                private = self.directory()
                composition = self.authored(private, kind)
                extra = self.args(private, kind)
                stage = "derive"
                if change == "no-packet":
                    extra, stage = [], "compose"
                elif change == "worktree-without-snapshot":
                    composition["run"]["target_kind"] = "worktree"
                    composition["run"].pop("target")
                elif isinstance(change, dict):
                    self.forge_packet(private, **change)
                result = self.finalize(private, kind, *extra, composition=composition)
                self.refused(result, stage, needle, private)

    def test_example_finalizes(self):
        """--example, with only its placeholders pointed at this run, finalizes as written for each target."""
        for kind in ("pull-request", "range", "worktree"):
            with self.subTest(kind=kind):
                private = self.directory()
                shown = run([RENDER, "--example", *([] if kind == "pull-request" else [kind])])
                text = shown.stdout.replace(fixtures.HEAD, self.context(kind)["head"]).replace(fixtures.BASE, self.base)
                example, _ = json.JSONDecoder().raw_decode(text)
                self.record_candidates(kind)
                extra = []
                if kind == "pull-request":
                    path = self.forge_packet(private)
                    value = json.loads(path.read_text(encoding="utf-8"))
                    path.write_text(json.dumps(dict(value, threads=packet({"PRRT_kwDOABCD12": [1001]})["threads"])), encoding="utf-8")
                    extra = ["--packet", path]
                result = run([RENDER, "--store", self.store(kind), *extra, "--stdin", private], cwd=self.repo, stdin=json.dumps(example))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                report = (private / "report.md").read_text(encoding="utf-8")
                self.assertIn("trigger `must-fix`: demonstrated. Evidence: `submitCharge()` creates a key", report)

    def test_omitted_judgments_are_never_approval(self):
        cases = [
            ("coverage conflict", lambda c: c["run"].update(coverage="incomplete"), "compose", "run.coverage: coverage-gaps"),
            ("status", lambda c: c["summary"].pop("status"), "compose", "summary.status: status-consistency"),
            ("files", lambda c: c["record"].pop("files"), "accounting", "`files` is required"),
            ("file state", lambda c: c["record"]["files"][0].pop("state"), "compose", "record.files[0]: schema: `state` is required"),
            ("ruling", lambda c: c["record"]["verification"]["tasks"][0].pop("ruling"), "compose", "`ruling` is required"),
            ("dispositions", lambda c: c["record"]["requirements"][0].pop("disposition"), "compose", "`disposition` is required"),
            ("outstanding", lambda c: c["record"]["verification"].pop("outstanding"), "accounting", "`outstanding` is required"),
        ]
        for name, change, stage, needle in cases:
            with self.subTest(name):
                private = self.directory()
                composition = self.authored(private, "pull-request")
                change(composition)
                result = self.finalize(private, "pull-request", *self.args(private, "pull-request"), composition=composition)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"{stage} failed with exit 1", result.stdout)
                self.assertIn(needle, result.stdout)
                self.assertEqual(sorted(n for n in (*OUTPUTS, "report.md") if (private / n).exists()), [])


# --- prior records ---------------------------------------------------------------------------------------------------

FINDING_ID = "ledger/frozen-transfer"
CONSIDER_ID = "ledger/post-docstring"


class PriorRecord(unittest.TestCase):
    """A local re-review after fixes continues a finalized record one hop back, and the caller checks the lineage."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        (self.repo / "src").mkdir(parents=True)
        self.git("init", "-q")
        self.write_ledger(0)
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "freeze")
        self.heads = []
        for step in (1, 2, 3, 4):
            self.write_ledger(step)
            self.git("commit", "-qam", f"Freeze accounts, step {step}")
            self.heads.append(self.git("rev-parse", "HEAD"))
        self.count = 0

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args], cwd=self.repo,
                              capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()

    def write_ledger(self, step):
        lines = [f"line {i}" for i in range(1, 21)]
        for i in range(step):
            lines[i] = f"step {i + 1}"
        (self.repo / "src" / "ledger.py").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def store(self, head_index):
        path = self.root / f"store-{head_index}.json"
        if not path.exists():
            built = run([SCRIPTS / "review_context.py", "--merge-base", self.base, "--head", self.heads[head_index], "--store", path],
                        cwd=self.repo)
            self.assertEqual(built.returncode, 0, built.stderr)
        return path

    def directory(self):
        self.count += 1
        private = self.root / f"private-{self.count}"
        private.mkdir()
        return private

    def must_fix(self, **overrides):
        value = {"id": FINDING_ID, "title": "Refuse transfers into frozen accounts", "priority": "P1", "action": "must-fix",
                 "kind": "requirement", "trigger": "A transfer targets a frozen account.",
                 "likelihood": "normal", "requirement_source": "spec", "source": "Transfer spec, frozen accounts.",
                 "impact": "Money reaches an account the specification freezes.",
                 "change": "Check the destination's `frozen` flag in `transfer`.",
                 "anchor": {"type": "line", "path": "src/ledger.py", "start_line": 1, "end_line": 1, "side": "RIGHT"}}
        value.update(overrides)
        return value

    def consider(self):
        return {"id": CONSIDER_ID, "title": "Document the frozen error", "priority": "P3", "action": "consider",
                "kind": "maintainability", "likelihood": "normal", "trigger": "A caller reads `post`'s docstring.",
                "impact": "The new error is undocumented.", "change": "Name the frozen error in the docstring.",
                "anchor": {"type": "line", "path": "src/ledger.py", "start_line": 2, "end_line": 2, "side": "RIGHT"}}

    def composition(self, status="Changes Requested", findings=None, tasks=None, prior_items=None,
                    outstanding=None, coverage="complete", gaps=None, files="complete"):
        summary = {"status": status, "intent": "Freeze accounts.", "issue_fit": "The spec's freeze rule, checked row by row.",
                   "coverage": "Complete merge-base diff reviewed."}
        if gaps:
            summary["coverage_gaps"] = gaps
        return {
            "run": {"target_kind": "range", "target": "main...HEAD", "base_ref": "main", "base_sha": self.base, "issues": [],
                    "specs": ["spec/freeze"], "change_description": "Freeze accounts", "files": files,
                    "verification": "incomplete" if outstanding else "complete", "coverage": coverage},
            "summary": summary,
            "findings": findings if findings is not None else [], "questions": [], "observations": [],
            "prior_items": prior_items or [],
            "record": {"repository": str(self.repo), "requirements": [],
                       "files": [{"path": "src/ledger.py", "state": "reviewed" if files == "complete" else "unreviewed"}],
                       "check_evidence": [],
                       "verification": {"tasks": tasks or [], "outstanding": outstanding or []}},
        }

    def finalize(self, private, head_index, composition, prior=None, extra=()):
        (private / "composition.json").write_text(json.dumps(composition), encoding="utf-8")
        args = [RENDER, "--store", self.store(head_index), *extra]
        if prior is not None:
            args += ["--prior-record", prior]
        return run([*args, private], cwd=self.repo)

    def accepted(self, private, head_index, composition, prior=None):
        result = self.finalize(private, head_index, composition, prior)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return private / "record.json"

    def refused(self, result, needle, stage="compose"):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"{stage} failed with exit 1", result.stdout)
        self.assertIn(needle, result.stdout)

    def first(self):
        """R1 at the first head: a demonstrated must-fix and a consider."""
        return self.accepted(self.directory(), 0, self.composition(findings=[self.must_fix(), self.consider()], tasks=[self.proof()]))

    def proof(self):
        return fixtures.candidate_task(FINDING_ID)

    def open_items(self, finding="still-open", consider="fixed"):
        return [{"id": FINDING_ID, "classification": finding, "action": "must-fix", "note": "Only the source is checked."},
                {"id": CONSIDER_ID, "classification": consider, "action": "consider", "note": "Documented."}]

    # --- success paths ----------------------------------------------------------------

    def test_two_hop_lineage_proves_an_open_blocker_at_each_head(self):
        r1 = self.first()
        self.refused(self.finalize(self.directory(), 1, self.composition(findings=[self.must_fix()], prior_items=self.open_items()), r1),
                     "a claim without that proof stays unpublished")
        r2 = self.accepted(self.directory(), 1, self.composition(findings=[self.must_fix()], tasks=[self.proof()],
                                                                  prior_items=self.open_items()), r1)
        record = json.loads(r2.read_text(encoding="utf-8"))
        self.assertEqual((record["lineage"], record["prior_record"]), ([str(r1)], str(r1)))
        r3 = self.accepted(self.directory(), 2, self.composition(status="Approved", prior_items=self.open_items("fixed")[:1]), r2)
        record = json.loads(r3.read_text(encoding="utf-8"))
        self.assertEqual((record["status"], record["run"]["coverage"], record["lineage"]), ("Approved", "complete", [str(r1), str(r2)]))
        self.assertEqual([p["classification"] for p in record["prior_items"]], ["fixed"])
        checked = run([RENDER, "--check", "--head", self.heads[2], "--lineage", r1, "--lineage", r2, "--lineage", r3, r3.parent])
        self.assertEqual(checked.returncode, 0, checked.stdout)

    def test_partial_fix_settles_blocker_with_minor_remainder(self):
        blocker = self.must_fix(priority="P2", title="Limit duplicate alerts", trigger="A frozen transfer is rejected.",
                                impact="Each rejection sends hundreds of alerts.", change="Send one alert per rejection.",
                                proof="One rejected transfer sent 200 alerts.")
        first = self.accepted(self.directory(), 0, self.composition(findings=[blocker]))
        note = "Replaying the rejection now sends two alerts. The flood is gone and one duplicate is minor."
        settled = dict(self.open_items("accepted")[0], note=note)
        second = self.accepted(self.directory(), 1, self.composition(status="Approved", prior_items=[settled]), first)
        record = json.loads(second.read_text(encoding="utf-8"))
        self.assertEqual(record["items"], [])
        self.assertEqual(record["prior_items"][0]["note"], note)
        self.assertEqual(record["prior_items"][0]["action"], "must-fix")

    def test_an_open_minor_finding_is_shown_once(self):
        r1 = self.first()
        open_items = self.open_items("fixed", "still-open")
        for priority, section in (("P3", "<summary><b>Minor findings (1)</b></summary>"), ("P2", "## Findings")):
            again = dict(self.consider(), priority=priority)
            record = json.loads(self.accepted(self.directory(), 1, self.composition(
                status="Approved", findings=[again], prior_items=open_items), r1).read_text(encoding="utf-8"))
            visible, details = record["summary"]["body"].split("Review details</summary>")
            self.assertIn(section, visible)
            self.assertNotIn("Prior findings", visible)
            self.assertIn(f"## Prior minor findings shown again\n\n- `{CONSIDER_ID}` — still-open: Documented.", details)

    def test_missing_repository_reuses_the_prior_value(self):
        literal = str(self.root / "a\tb")
        composition = self.composition(findings=[self.must_fix()], tasks=[self.proof()])
        composition["record"]["repository"] = literal
        r1 = self.accepted(self.directory(), 0, composition)
        follow_up = self.composition(status="Approved", prior_items=self.open_items("fixed")[:1])
        del follow_up["record"]["repository"]
        self.refused(self.finalize(self.directory(), 1, follow_up, r1), "on a follow-up, reuse the prior record's exact value", "accounting")
        follow_up["record"]["repository"] = Path(literal).as_uri()
        mismatch = self.finalize(self.directory(), 1, follow_up, r1)
        self.refused(mismatch, "but the prior record reviewed")
        self.assertIn("set `record.repository` to the prior value", mismatch.stdout)
        follow_up["record"]["repository"] = literal
        self.accepted(self.directory(), 1, follow_up, r1)

    def test_prior_repository_holding_part_of_an_address_needs_a_fresh_review(self):
        r1 = self.accepted(self.directory(), 0, self.composition(findings=[self.must_fix()], tasks=[self.proof()]))
        saved = json.loads(r1.read_text(encoding="utf-8"))
        follow_up = self.composition(status="Approved", prior_items=self.open_items("fixed")[:1])
        for repository in ("dummy@example.invalid/project", "git/https%3A%2F%2Fuser%3Adummy%40example.invalid%2Fproject",
                           "acme/payments.git?token=dummy", "dummy%2F@example.invalid/project"):
            with self.subTest(repository=repository):
                saved["record"]["repository"] = repository
                r1.write_text(json.dumps(saved), encoding="utf-8")
                result = self.finalize(self.directory(), 1, follow_up, r1)
                self.refused(result, "start a fresh review without a prior record", "prior-record")
                self.assertNotIn("dummy", result.stdout + result.stderr)

    def test_a_record_from_when_verifiers_ruled_continues(self):
        """A record finalized before v5b-39 passes --check and continues; its confirmation is proved again, not carried."""
        r1 = self.first()
        record = json.loads(r1.read_text(encoding="utf-8"))
        record["workflow"] = "v5b-36"
        verification = record["record"]["verification"]
        confirmed = {"id": FINDING_ID, "type": "candidate", "trigger": "must-fix", "batch": "initial", "ruling": "confirmed"}
        verification.update(
            tasks=[confirmed, dict(fixtures.premise_task("premise-2", ruling="unresolved"), batch="initial")],
            batches=[{"name": "initial", "phase": "initial", "bundle": "/gone", "raw_return": "/gone/return.json",
                      "accounting": "/gone/accounting.json", "operation": "Agent run_in_background=false"}],
            allowance={"initial_spent": True, "follow_up_spent": False}, outstanding=["premise-2: the ruling never came"])
        record["record"]["routed"] = {"unresolved": [CONSIDER_ID], "disputed": [], "unrecoverable_inputs": ["issue-7: its text is unavailable"]}
        r1.write_text(json.dumps(record), encoding="utf-8")
        checked = run([RENDER, "--check", "--head", self.heads[0], "--lineage", r1, r1.parent])
        self.assertEqual((checked.returncode, checked.stdout.splitlines()[0]), (0, "status Changes Requested"))
        self.refused(self.finalize(self.directory(), 1, self.composition(findings=[self.must_fix()], tasks=[confirmed],
                                                                         prior_items=self.open_items()), r1),
                     "`ruling` must be one of ['demonstrated', 'refuted']")
        result = self.finalize(self.directory(), 1, self.composition(status="Approved", prior_items=self.open_items("fixed")), r1)
        for identity in ("premise-2", "issue-7"):
            self.refused(result, f"drops `{identity}`; outstanding work survives")
        self.assertNotIn(f"drops `{CONSIDER_ID}`", result.stdout)
        settled = [fixtures.premise_task("premise-2"), self.proof()]
        self.accepted(self.directory(), 1, self.composition(
            findings=[self.must_fix()], tasks=settled, prior_items=self.open_items(), coverage="incomplete",
            outstanding=[fixtures.pending_work("issue-7", "the issue's text")]), r1)

    def test_required_unresolved_verification_leaves_it_incomplete(self):
        waiting = [fixtures.pending_work("premise-1", "a run on the target platform")]
        r1 = self.accepted(self.directory(), 0, self.composition(findings=[self.must_fix()], tasks=[self.proof()], coverage="incomplete",
                                                                 outstanding=waiting))
        # The fix settles the finding, but the outstanding premise survives: complete coverage is refused.
        result = self.finalize(self.directory(), 1, self.composition(status="Approved", prior_items=self.open_items("fixed")[:1]), r1)
        self.refused(result, "drops `premise-1`")
        self.accepted(self.directory(), 1, self.composition(
            status="Incomplete", prior_items=self.open_items("fixed")[:1], coverage="incomplete", outstanding=waiting), r1)
        # A task here that settles it lets it go, whether the premise holds or the claim is refuted.
        for task in (fixtures.premise_task(), fixtures.candidate_task("premise-1", ruling="refuted")):
            with self.subTest(task["ruling"]):
                self.accepted(self.directory(), 1, self.composition(status="Approved", tasks=[task],
                                                                    prior_items=self.open_items("fixed")[:1]), r1)

    def test_sibling_fork_is_rejected_by_the_callers_lineage_check(self):
        r1 = self.first()
        r2 = self.accepted(self.directory(), 1, self.composition(findings=[self.must_fix()], tasks=[self.proof()],
                                                                  prior_items=self.open_items()), r1)
        # A sibling that continues R1 again passes the one-hop check ...
        sibling = self.accepted(self.directory(), 2, self.composition(findings=[self.must_fix()], tasks=[self.proof()],
                                                                      prior_items=self.open_items()), r1)
        # ... so the caller, whose latest accepted record is R2, requires R2 and everything it dispatched in the lineage.
        refused = run([RENDER, "--check", "--head", self.heads[2], "--lineage", r2, "--lineage", sibling, sibling.parent])
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn(f"does not descend from `{r2}`", refused.stdout)
        head = run([RENDER, "--check", "--head", self.heads[3], sibling.parent])
        self.assertEqual(head.returncode, 1, head.stdout)
        self.assertIn(f"reviews head `{self.heads[2]}`, not `{self.heads[3]}`", head.stdout)
        accepted = run([RENDER, "--check", "--head", self.heads[1], "--lineage", r1, "--lineage", r2, r2.parent])
        self.assertEqual(accepted.returncode, 0, accepted.stdout)

    # --- refusals -------------------------------------------------------------------------

    def test_full_follow_up_requires_file_rows_even_without_prior_items(self):
        previous = self.accepted(self.directory(), 0, self.composition(status="Approved"))
        value = self.composition(status="Approved")
        value["record"]["files"] = "all-reviewed"
        self.refused(self.finalize(self.directory(), 1, value, previous), "list files explicitly", "derive")
        self.accepted(self.directory(), 1, self.composition(status="Approved"), previous)

    def test_delta_review_after_unfinished_verification(self):
        # Every file was reviewed and only a premise is outstanding, so the next run reviews the delta and carries it.
        outstanding = [fixtures.pending_work("premise-1", "a run on the target platform")]
        r1 = self.accepted(self.directory(), 0, self.composition(findings=[self.must_fix()], tasks=[self.proof()], coverage="incomplete",
                                                                 outstanding=outstanding))
        prior = json.loads(r1.read_text(encoding="utf-8"))
        self.assertEqual({key: prior["run"][key] for key in ("files", "verification", "coverage")},
                         {"files": "complete", "verification": "incomplete", "coverage": "incomplete"})
        body = prior["summary"]["body"]
        self.assertIn("## Unfinished verification\n\n- `premise-1` — Nothing has settled `premise-1`. "
                      "Settled by: a run on the target platform", body)
        self.assertIn("files=complete verification=incomplete coverage=incomplete -->", prior["summary"]["trailer"])

        def delta(**change):
            value = self.composition(**{"prior_items": self.open_items("fixed")[:1], **change})
            value["run"]["prior_head"] = self.heads[0]
            return value

        carried = self.accepted(self.directory(), 1, delta(status="Incomplete", coverage="incomplete", outstanding=outstanding), r1)
        record = json.loads(carried.read_text(encoding="utf-8"))
        self.assertEqual(record["run"]["prior_head"], self.heads[0])
        self.assertIn("Delta review of", record["summary"]["body"])
        self.assertIn("## Unfinished verification", record["summary"]["body"])
        # A carried item keeps the delta review from approving, and dropping it unsettled is refused.
        self.refused(self.finalize(self.directory(), 1, delta(status="Approved", coverage="incomplete", outstanding=outstanding), r1),
                     "contradicts `run.coverage=incomplete`")
        self.refused(self.finalize(self.directory(), 1, delta(status="Needs Information", coverage="incomplete",
                                                              outstanding=outstanding), r1), "contradicts `run.coverage=incomplete`")
        self.refused(self.finalize(self.directory(), 1, delta(status="Approved"), r1), "drops `premise-1`")
        # Settling the item in the delta review lets it approve.
        self.accepted(self.directory(), 1, delta(status="Approved", tasks=[fixtures.premise_task()]), r1)

    def delta(self, prior_index, **change):
        value = self.composition(**change)
        value["run"]["prior_head"] = self.heads[prior_index]
        return value

    def test_delta_review_carries_settled_premises_from_the_prior_record(self):
        # R1 proves a blocker and settles one premise; a second premise is still outstanding.
        holds = fixtures.premise_task()
        waiting = [fixtures.pending_work("premise-2", "a run on the target platform")]
        r1 = self.accepted(self.directory(), 0, self.composition(findings=[self.must_fix()], tasks=[self.proof(), holds],
                                                                 coverage="incomplete", outstanding=waiting))
        body = json.loads(r1.read_text(encoding="utf-8"))["summary"]["body"]
        self.assertIn(f"## Settled premises\n\n- `premise-1` (data-integrity) at `{self.heads[0]}` — {holds['premise']}\n", body)
        self.assertNotIn("`premise-2` (", body)
        carried = {"id": holds["id"], "area": holds["area"], "premise": holds["premise"], "head": self.heads[0]}
        fixed = self.open_items("fixed")[:1]
        # R2 reviews the delta, carries premise-1 unchallenged and settles premise-2.
        settles = fixtures.premise_task("premise-2")
        value = self.delta(0, status="Approved", prior_items=fixed, tasks=[settles])
        value["record"]["verification"]["carried_premises"] = [carried]
        r2 = self.accepted(self.directory(), 1, value, r1)
        body = json.loads(r2.read_text(encoding="utf-8"))["summary"]["body"]
        self.assertIn(f"- `premise-2` (data-integrity) at `{self.heads[1]}` — ", body)
        self.assertIn(f"- `premise-1` (data-integrity) at `{self.heads[0]}` — ", body)
        report = (r2.parent / "report.md").read_text(encoding="utf-8")
        self.assertIn(f"- Carried premise `premise-1`, area `data-integrity`, settled at `{self.heads[0]}`: ", report)
        # R3 carries both through R2, each with the head that settled it.
        value = self.delta(1, status="Approved")
        value["record"]["verification"]["carried_premises"] = [carried, dict(carried, id="premise-2", premise=settles["premise"],
                                                                             head=self.heads[1])]
        r3 = self.accepted(self.directory(), 2, value, r2)
        checked = run([RENDER, "--check", "--head", self.heads[2], "--lineage", r1, "--lineage", r2, "--lineage", r3, r3.parent])
        self.assertEqual(checked.returncode, 0, checked.stdout)
        # A premise no earlier round settled cannot be carried: the outstanding one, an unknown one, or a changed copy.
        for name, entry in (("outstanding in the prior", dict(carried, id="premise-2")),
                            ("never challenged", dict(carried, id="premise-3")),
                            ("another head", dict(carried, head=self.heads[1])),
                            ("rewritten text", dict(carried, premise="The lookup may fail.")),
                            ("another area", dict(carried, area="security"))):
            with self.subTest(name):
                value = self.delta(0, status="Incomplete", coverage="incomplete", prior_items=fixed,
                                   outstanding=waiting)
                value["record"]["verification"]["carried_premises"] = [entry]
                self.refused(self.finalize(self.directory(), 1, value, r1), "a premise no earlier round settled is challenged")
        # A full re-review from the prior record challenges its premises again.
        value = self.composition(status="Incomplete", coverage="incomplete", prior_items=fixed,
                                 outstanding=waiting)
        value["record"]["verification"]["carried_premises"] = [carried]
        self.refused(self.finalize(self.directory(), 1, value, r1), "only a delta review carries settled premises")

    def test_follow_up_at_an_unchanged_head_carries_settled_premises(self):
        # The author declines the optional finding and pushes nothing, so R2 reviews R1's head again.
        holds = fixtures.premise_task()
        r1 = self.accepted(self.directory(), 0, self.composition(status="Approved", findings=[self.consider()], tasks=[holds]))
        carried = {"id": holds["id"], "area": holds["area"], "premise": holds["premise"], "head": self.heads[0]}
        declined = self.open_items(consider="accepted")[1:]

        def follow_up(premise=carried, **change):
            value = self.delta(0, **{"status": "Approved", "prior_items": declined, **change})
            value["record"]["verification"]["carried_premises"] = [premise]
            return value

        r2 = self.accepted(self.directory(), 0, follow_up(), r1)
        body = json.loads(r2.read_text(encoding="utf-8"))["summary"]["body"]
        self.assertIn(f"- `premise-1` (data-integrity) at `{self.heads[0]}` — ", body)
        # The next round carries it through R2, with the head that settled it, whether or not the head has moved.
        for head_index in (0, 1):
            with self.subTest(head_index=head_index):
                self.accepted(self.directory(), head_index, follow_up(prior_items=[]), r2)
        self.refused(self.finalize(self.directory(), 0, follow_up(dict(carried, id="premise-2")), r1),
                     "a premise no earlier round settled is challenged")
        self.refused(self.finalize(self.directory(), 0, follow_up(tasks=[holds]), r1), "both carried and challenged again")
        full = follow_up()
        del full["run"]["prior_head"]
        result = self.finalize(self.directory(), 0, full, r1)
        self.refused(result, "only a delta review carries settled premises, and it sets `run.prior_head`")
        self.assertNotIn("a premise challenged at this head is a task", result.stdout)

    def test_a_gap_tied_to_no_file_carries_until_a_check_settles_it(self):
        check = "python3 -m unittest ledger_test"
        gap = {"id": check, "claim": "The ledger suite never ran at a reviewed head.",
               "settled_by": "a run of the ledger suite at the reviewed head"}
        # Incomplete coverage with every file reviewed and nothing outstanding names no gap the next round can see.
        self.refused(self.finalize(self.directory(), 0, self.composition(status="Incomplete", coverage="incomplete",
                                                                        gaps=["the ledger suite never ran"])),
                     "goes in `outstanding`")
        r1 = self.accepted(self.directory(), 0, self.composition(status="Incomplete", coverage="incomplete", outstanding=[gap]))
        prior = json.loads(r1.read_text(encoding="utf-8"))
        self.assertEqual((prior["run"]["files"], prior["run"]["verification"]), ("complete", "incomplete"))
        self.assertIn(f"## Unfinished verification\n\n- `{check}` — {gap['claim']}", prior["summary"]["body"])
        # The delta review after it reports the gap again, or approves only once a check at its head settles it.
        self.accepted(self.directory(), 1, self.delta(0, status="Incomplete", coverage="incomplete", outstanding=[gap]), r1)
        self.refused(self.finalize(self.directory(), 1, self.delta(0, status="Approved"), r1),
                     f"drops `{check}`; outstanding work survives until a task in this run, or a check it records at its head")
        for outcome, settles in (("reviewer-executed", True), ("failed", True), ("unavailable", False)):
            with self.subTest(outcome):
                value = self.delta(0, status="Approved")
                value["record"]["check_evidence"] = [{"check": check, "head": self.heads[1], "outcome": outcome,
                                                      "reason": "run once at the reviewed head"}]
                result = self.finalize(self.directory(), 1, value, r1)
                if settles:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                else:
                    self.refused(result, f"drops `{check}`")

    def test_prior_record_refusals(self):
        r1 = self.first()
        good = dict(findings=[self.must_fix()], tasks=[self.proof()], prior_items=self.open_items())

        def attempt(prior=r1, head_index=1, extra=(), **change):
            value = self.composition(**{**good, **change})
            return self.finalize(self.directory(), head_index, value, prior, extra)

        record = json.loads(r1.read_text(encoding="utf-8"))
        broken = self.root / "broken"
        broken.mkdir()
        for name, doc, needle in (
            ("no finalization", {k: v for k, v in record.items() if k != "finalization"}, "carries no finalization marker"),
            ("missing report", dict(record, finalization=dict(record["finalization"], report=str(broken / "absent.md"))), "does not exist"),
            ("retired gate record", dict(record, schema="implementation-gate-record/2"), "review an earlier record's head in full"),
            ("pull-request record", dict(record, run=dict(record["run"], target_kind="pull-request")), "a prior record continues a local target"),
            ("no lineage", {k: v for k, v in record.items() if k != "lineage"}, "lacks the record's run"),
            ("missing item id", dict(record, items=[{"type": "finding", "action": "must-fix"}]), "item id"),
            ("duplicate item", dict(record, items=record["items"] * 2), "duplicate item id"),
            ("bad file accounting", dict(record, record=dict(record["record"], files=False)), "file accounting"),
        ):
            with self.subTest(name):
                path = broken / f"{name.replace(' ', '-')}.json"
                path.write_text(json.dumps(doc), encoding="utf-8")
                self.refused(attempt(prior=path), needle, "prior-record")
        self.refused(attempt(prior=self.root / "absent.json"), "cannot be read", "prior-record")

        cases = [
            ("unclassified open item", dict(prior_items=self.open_items()[:1]), f"open item `{CONSIDER_ID}` is unclassified"),
            ("unknown prior id", dict(prior_items=self.open_items() + [{"id": "ledger/other", "classification": "fixed",
                                                                        "action": "consider", "note": "n"}]),
             "`ledger/other` is not an open item of the prior record"),
            ("action changed", dict(prior_items=[dict(self.open_items()[0]), dict(self.open_items()[1], action="must-fix")]),
             "was `consider` in the prior record"),
            ("still-open not rendered", dict(findings=[], tasks=[], status="Changes Requested"), "renders it again under its id"),
            ("must-fix downgraded", dict(findings=[self.must_fix(action="consider", priority="P3")], tasks=[]),
             "stays `must-fix` until a classification settles it"),
            ("settled item rendered again", dict(prior_items=self.open_items("still-open", "fixed"), findings=[self.must_fix(), self.consider()]),
             "is fixed, so it is settled and not rendered again"),
            ("unproved carried blocker", dict(tasks=[]), "requires a candidate task with its id"),
            ("prior head", None, "starts at its head"),
            ("delta review over a prior unreviewed file", None, "left a changed file unreviewed, so this run reviews the full diff"),
            ("base changed", None, "a re-review after fixes keeps its base"),
            ("repository changed", None, "but the prior record reviewed"),
            ("lineage rewritten", None, "`lineage=[]` conflicts"),
            ("prior inside this directory", None, "finalize refused"),
        ]
        for name, change, needle in cases:
            with self.subTest(name):
                if change is not None:
                    self.refused(attempt(**change), needle)
                    continue
                value = self.composition(**good)
                private, stage = self.directory(), "compose"
                if name == "prior head":
                    value["run"]["prior_head"] = self.heads[2]
                elif name == "delta review over a prior unreviewed file":
                    prior = self.accepted(self.directory(), 0, self.composition(
                        findings=[self.must_fix()], tasks=[self.proof()], coverage="incomplete",
                        files="incomplete"))
                    value.update(prior_items=self.open_items()[:1])
                    value["run"]["prior_head"] = self.heads[0]
                    self.refused(self.finalize(private, 1, value, prior), needle)
                    continue
                elif name == "base changed":
                    value["run"]["base_sha"] = self.heads[0]
                elif name == "repository changed":
                    value["record"]["repository"] = "/elsewhere/repo"
                elif name == "lineage rewritten":
                    value["record"]["lineage"], stage = [], "derive"
                elif name == "prior inside this directory":
                    result = self.finalize(r1.parent, 1, value, r1)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn(needle, result.stdout)
                    self.assertTrue((r1.parent / "report.md").is_file(), "a refused run leaves the prior intact")
                    continue
                self.refused(self.finalize(private, 1, value, r1), needle, stage)

        # Without a prior record a local target has no prior items.
        self.refused(self.finalize(self.directory(), 1, self.composition(**good)), "a local target carries prior state only from a prior record")


class CompactAuthoringTests(unittest.TestCase):
    """Exercise v5b-40 compact authoring shortcuts, bootstrap store derivation, routed refusal, and --export-dir."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        for cmd in (
            ["git", "init", "-q"],
            ["git", "config", "user.name", "Test"],
            ["git", "config", "user.email", "test@example.invalid"],
            ["git", "remote", "add", "origin", "https://github.com/acme/payments.git"],
        ):
            subprocess.run(cmd, cwd=self.repo, check=True, capture_output=True)
        (self.repo / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-qm", "Base"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "branch", "-M", "main"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "checkout", "-qb", "topic"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "a.py").write_text("def f():\n    return 2\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-qm", "Change return value"], cwd=self.repo, check=True, capture_output=True)

    def tearDown(self):
        self.temp.cleanup()

    def build_store(self, private: Path, *extra: str) -> Path:
        store = private / "review-context.json"
        res = subprocess.run(
            [sys.executable, str(SCRIPTS / "review_context.py"), "--base", "main", "--head", "topic", "--store", str(store), *extra],
            cwd=self.repo, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return store

    def base_compact(self) -> dict:
        return {
            "run": {"files": "complete", "verification": "complete", "coverage": "complete", "issues": [], "specs": []},
            "summary": {
                "status": "Changes Requested",
                "intent": "Update f return value.",
                "issue_fit": "No issue linked; judged against commit message.",
                "coverage": "Full diff reviewed.",
                "check_details": ["Ran focused check at head and merge-base."],
            },
            "findings": [{
                "id": "a/wrong-return",
                "title": "Return 1 instead of 2",
                "priority": "P1", "action": "must-fix", "kind": "bug", "likelihood": "normal",
                "trigger": "Any caller invokes f().",
                "impact": "Callers receive 2 instead of 1.",
                "change": "Restore return 1.",
                "anchor": {"type": "line", "path": "a.py", "start_line": 2, "end_line": 2, "side": "RIGHT"},
                "proof": "Opened a.py:2; f() returns 2 at head vs 1 at merge-base.",
            }],
            "questions": [],
            "prior_items": [],
            "record": {
                "requirements": [],
                "files": "all-reviewed",
                "check_evidence": [
                    {"check": "python3 -c 'import a'", "head": "head", "outcome": "reviewer-executed", "reason": "exited 0"},
                    {"check": "python3 -c 'import a'", "head": "merge-base", "outcome": "reviewer-executed", "reason": "exited 0"},
                ],
                "verification": {"tasks": [], "outstanding": []},
            },
        }

    def finalize_composition(self, private: Path, store: Path, value: dict, *extra) -> subprocess.CompletedProcess:
        """Finalize a composition written directly, with no recorded candidates."""
        (private / "composition.json").write_text(json.dumps(value), encoding="utf-8")
        return run([RENDER, "--store", store, *extra, private], cwd=self.repo)

    def test_finding_admission(self):
        private = self.root / "admission"
        private.mkdir()
        store = self.build_store(private)
        obj = self.base_compact()
        example = obj["findings"][0]

        def finalize(finding):
            obj["findings"] = [finding]
            return self.finalize_composition(private, store, obj)

        missing = example.copy()
        del missing["likelihood"]
        requirement = dict(example, kind="requirement", source="Issue #123", requirement_source="issue")
        for finding, diagnostic in (
            (missing, "likelihood"),
            (dict(example, likelihood="possible"), "likelihood"),
            (dict(requirement, priority="P3"), "priority-action"),
            (dict(example, priority="P3", likelihood="rare"), "priority-action"),
            (dict(example, priority="P3", action="consider", likelihood="contrived"), "admission"),
            (dict(example, priority="P2", likelihood="contrived"), "admission"),
            (dict(requirement, likelihood="contrived"), "admission"),
            (dict(example, likelihood="contrived", priority="P2", kind="security"), "admission"),
            (dict(example, likelihood="contrived", harm="formatting"), "harm"),
            (dict(requirement, requirement_source="pr"), "requirement_source"),
            (dict(example, kind="requirement", source="PR description"), "requirement_source"),
            (dict(requirement, source="  "), "source"),
        ):
            with self.subTest(finding=finding):
                result = finalize(finding)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(diagnostic, result.stdout)
                self.assertFalse((private / "record.json").exists())

        for finding in (dict(example, likelihood="rare", priority="P2"),
                        dict(example, likelihood="contrived", kind="security"),
                        dict(example, likelihood="contrived", harm="data-loss"),
                        dict(example, likelihood="contrived", harm="corruption"),
                        requirement):
            with self.subTest(finding=finding):
                result = finalize(finding)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(json.loads((private / "composition.json").read_bytes())["findings"], [finding])
                for name in ("payload.json", "batch.json"):
                    self.assertNotRegex((private / name).read_text(encoding="utf-8"), r'"(likelihood|harm|requirement_source)"')

        obj["summary"]["status"] = "Approved"
        optional = dict(requirement, priority="P3", action="consider", likelihood="rare")
        del optional["proof"]
        result = finalize(optional)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads((private / "payload.json").read_bytes())
        self.assertIs(payload["items"][0]["blocking"], False)

    def test_standalone_install(self):
        installed = self.root / "installed" / "review-code"
        shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        scripts = installed / "scripts"
        self.assertEqual({p.name for p in scripts.iterdir()}, {"render_review.py", "review_context.py", "forge_packet.py", "candidates.py"})
        private = self.root / "isolated"
        private.mkdir()
        store = private / "context.json"

        def invoke(script, *args, stdin=None):
            result = run(["-E", "-s", "-B", scripts / script, *args], cwd=self.repo, stdin=stdin)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        invoke("forge_packet.py", "--help")
        invoke("review_context.py", "--base", "main", "--head", "topic", "--store", store, "--brief", "A")
        invoke("review_context.py", "--from", store, "--record", "A", stdin="a.py:2 | A caller invokes f(). | It returns 2. | Return 1.")
        invoke("review_context.py", "--from", store, "--record", "B", stdin="none | the callers of f()")
        answers = self.base_compact()
        del answers["findings"], answers["questions"]
        answers["decisions"] = {"A1": {"keep": "P1 must-fix bug normal", "seen": ["a.py:2"], "trace": "f() returns 2."}}
        invoke("render_review.py", "--store", store, "--stdin", private, stdin=json.dumps(answers))
        invoke("render_review.py", "--check", private)
        record = json.loads((private / "record.json").read_text(encoding="utf-8"))
        self.assertEqual(record["record"]["paths"]["skill_root"], str(installed.resolve()))

    def test_all_reviewed_requires_a_first_review(self):
        private = self.root / "pr"
        private.mkdir()
        store = self.build_store(private)
        context = json.loads(store.read_text(encoding="utf-8"))["context"]
        saved = packet({})
        saved["pr"].update(head_sha=context["head"], base_sha=context["base_sha"])
        saved["reviews"] = [{"id": "1", "author": "other-reviewer", "body": "Looks good."}]
        packet_path = private / "packet.json"
        packet_path.write_text(json.dumps(saved), encoding="utf-8")

        def finalize(value, source):
            return self.finalize_composition(private, source, value, "--packet", packet_path)

        # Another reviewer's comment alone does not make this review a follow-up.
        first = self.base_compact()
        first["run"] = {"specs": []}
        result = finalize(first, store)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        for signal in ("prior items", "prior head", "store built with prior head"):
            with self.subTest(signal=signal):
                value = copy.deepcopy(first)
                source = store
                if signal == "prior items":
                    value["prior_items"] = [{"id": "a/old", "classification": "fixed", "action": "must-fix",
                                             "note": "Fixed at the new head."}]
                elif signal == "prior head":
                    value["run"]["prior_head"] = context["base_sha"]
                else:
                    # A full follow-up can omit run.prior_head and have no issues to classify.
                    source = self.build_store(self.root, "--prior-head", "main", "--base-ref", "main")
                result = finalize(value, source)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("list files explicitly on re-reviews", result.stdout)
                self.assertFalse((private / "report.md").exists())
                value["record"]["files"] = [{"path": "a.py", "state": "reviewed"}]
                result = finalize(value, source)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pull_request_prior_head_must_be_the_stores(self):
        # A pull request has no prior record, so only the store shows whether the head moved since the last review.
        private = self.root / "pr"
        private.mkdir()
        context = json.loads(self.build_store(private).read_text(encoding="utf-8"))["context"]
        head = context["head"]
        saved = packet({})
        saved["pr"].update(head_sha=head, base_sha=context["base_sha"])
        (private / "packet.json").write_text(json.dumps(saved), encoding="utf-8")
        premise = fixtures.premise_task()
        value = self.base_compact()
        value["run"] = {"specs": [], "prior_head": head}
        value["record"]["files"] = [{"path": "a.py", "state": "reviewed"}]
        value["record"]["verification"] = {"tasks": [], "outstanding": [], "carried_premises": [
            {"id": premise["id"], "area": premise["area"], "premise": premise["premise"], "head": head}]}
        for prior, message in (("topic", None), ("main", "the store was built for prior head")):
            with self.subTest(prior=prior):
                store = self.build_store(private, "--prior-head", prior, "--base-ref", "main")
                result = self.finalize_composition(private, store, value, "--packet", private / "packet.json")
                self.assertEqual(result.returncode, 0 if message is None else 1, result.stdout + result.stderr)
                self.assertIn(message or "status Changes Requested", result.stdout)

    def test_all_reviewed_needs_a_valid_delivery_inventory(self):
        private = self.root / "delivery"
        private.mkdir()
        store = self.build_store(private)
        original = store.read_bytes()
        for field, value in (("consumed", "false"), ("offset", True), ("section", "other"), ("bytes", 1)):
            with self.subTest(field=field):
                data = json.loads(original)
                data["chunks"][0][field] = value
                store.write_text(json.dumps(data), encoding="utf-8")
                result = self.finalize_composition(private, store, self.base_compact())
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("cannot establish complete diff delivery", result.stdout)
                self.assertFalse((private / "report.md").exists())

    def test_derived_coverage_and_explicit_head_check(self):
        private = self.root / "coverage"
        private.mkdir()
        store = self.build_store(private)
        obj = self.base_compact()
        obj["run"] = {"issues": [], "specs": []}
        obj["record"]["check_evidence"] = [{"ran_at_head": "python3 -m unittest", "result": "exit 0, 2 passed"}]
        obj["findings"][0]["fix"] = {"path": "other.py"}

        def finalize():
            result = self.finalize_composition(private, store, obj)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads((private / "record.json").read_text(encoding="utf-8"))

        record = finalize()
        self.assertEqual(record["run"]["coverage"], "complete")
        self.assertEqual(record["record"]["check_evidence"], [
            {"check": "python3 -m unittest", "head": record["run"]["head"],
             "outcome": "reviewer-executed", "reason": "exit 0, 2 passed"}])
        self.assertIn("other.py", record["items"][0]["markdown"])
        self.assertNotIn("fix", record["items"][0])
        self.assertNotIn(" fix=", record["items"][0]["trailer"])
        obj["record"]["verification"]["outstanding"] = [
            {"id": "db", "claim": "The migration preserves rows.", "settled_by": "Run on a populated copy."}]
        record = finalize()
        self.assertEqual(record["run"]["files"], "complete")
        self.assertEqual(record["run"]["coverage"], "incomplete")
        self.assertEqual(record["run"]["verification"], "incomplete")
        obj["record"]["verification"]["outstanding"] = []
        obj["record"]["files"] = [{"path": "a.py", "state": "unreviewed"}]
        obj["findings"] = []
        obj["summary"].update(status="Incomplete", coverage="Could not read a.py.")
        record = finalize()
        self.assertEqual(record["run"]["files"], "incomplete")
        self.assertEqual(record["run"]["coverage"], "incomplete")
        self.assertIn("a.py", record["summary"]["body"])

    def test_compact_refuses_ambiguous_or_incomplete_evidence(self):
        private = self.root / "conflict"
        private.mkdir()
        store = self.build_store(private)
        for check, fix, expected in [
            ({"ran_at_head": "test", "result": "pass", "head": "merge-base"}, None, ["ran_at_head"]),
            ({"ran_at_head": "test", "result": ""}, None, ["reason"]),
            ({"command": "test"}, None, ["`check`", "`head`", "`outcome`"]),
            (None, {"path": "other.py", "end_line": 9}, ["fix-coordinate"]),
            (None, {"path": "other.py", "line": 2}, ["fix-coordinate"]),
        ]:
            with self.subTest(check=check, fix=fix):
                obj = self.base_compact()
                obj["record"]["check_evidence"] = [check] if check else []
                obj["findings"][0]["fix"] = fix
                result = self.finalize_composition(private, store, obj)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                for message in expected:
                    self.assertIn(message, result.stdout)
                self.assertFalse((private / "report.md").exists())

    def test_compact_bootstrap_proof_aliases_and_export(self):
        private = self.root / "p1"
        private.mkdir()
        export_dir = self.root / "exported"
        store = self.build_store(private)
        res = self.finalize_composition(private, store, self.base_compact(), "--export-dir", export_dir)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(f"report {export_dir / 'report.md'}", res.stdout)
        for name in ("composition.json", "record.json", "payload.json", "batch.json", "report.md"):
            self.assertEqual((private / name).read_bytes(), (export_dir / name).read_bytes())
        rec = json.loads((private / "record.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["workflow"], rr.WORKFLOW)
        self.assertEqual(rec["record"]["repository"], "acme/payments")
        self.assertEqual(rec["record"]["files"], [{"path": "a.py", "state": "reviewed"}])
        self.assertEqual(rec["record"]["verification"]["tasks"][0]["id"], "a/wrong-return")
        self.assertEqual(rec["record"]["verification"]["tasks"][0]["ruling"], "demonstrated")
        checks = rec["record"]["check_evidence"]
        self.assertEqual(checks[0]["outcome"], "reviewer-executed")
        self.assertEqual(checks[1]["outcome"], "historical")
        self.assertIn("reviewer-executed at merge-base", checks[1]["reason"])

    def test_repository_hint_without_origin(self):
        subprocess.run(["git", "remote", "remove", "origin"], cwd=self.repo, check=True)
        store = self.build_store(self.root)
        composition = self.base_compact()
        result = self.finalize_composition(self.root, store, composition)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("`owner/name` or its absolute path", result.stdout)
        self.assertIn("percent-encoded file URI", result.stdout)
        self.assertIn("login, host, port or token, start a fresh review", result.stdout)
        self.assertNotIn("empty list", result.stdout)
        for repository in (str(self.repo.resolve()), (self.root / "a\nb").as_uri()):
            with self.subTest(repository=repository):
                composition["record"]["repository"] = repository
                result = self.finalize_composition(self.root, store, composition)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_repository_holding_part_of_an_address_is_refused(self):
        store = Path(self.build_store(self.root))
        composition = self.base_compact()
        saved = json.loads(store.read_text(encoding="utf-8"))
        saved["context"]["repository"] = "dummy@example.invalid/project"
        store.write_text(json.dumps(saved), encoding="utf-8")
        for repository in (None, "dummy@example.invalid/project", "https://example.invalid/acme/payments", "example.invalid:2222/project",
                           "git/https%3A%2F%2Fuser%3Adummy%40example.invalid%2Fproject", "user%253Adummy%2540example.invalid/project",
                           "acme/payments.git?token=dummy", "acme/payments#dummy", "file://user:dummy@example.invalid/project",
                           "file://user%3Adummy%40example.invalid/project", "dummy%2F@example.invalid/project",
                           "dummy/@example.invalid", "%40dummy%40example.invalid/project", "acme/%40dummy", "1]/project",
                           "FILE://user:dummy@example.invalid/project", "file://user:dummy@example.invalid",
                           "file://user%253Adummy%2540example.invalid/project", "file://us?er:dummy@example.invalid/project",
                           "file://[::1]:2222/project", "file:dummy@example.invalid/project"):
            with self.subTest(repository=repository):
                if repository:
                    composition["record"]["repository"] = repository
                result = self.finalize_composition(self.root, store, composition)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("may hold part of an address", result.stdout)
                self.assertNotIn("dummy", result.stdout)
                self.assertFalse((self.root / "record.json").exists())
        for repository in ("acme/payments", "@acme/payments", "%40acme/payments", "My%20Team/payments", "/srv/me@host:2222/repo", "/srv/a?b#c%40d",
                           "file:///srv/a%0Ab", "file:///srv/me@host:2222/repo", "file://example.invalid/srv/repo",
                           "file:/srv/repo", "FILE:///srv/repo", "file://[::1]/srv/repo"):
            with self.subTest(repository=repository):
                composition["record"]["repository"] = repository
                result = self.finalize_composition(self.root, store, composition)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_compact_guards_refuse_conflicts_and_routed(self):
        private = self.root / "p2"
        private.mkdir()
        store = self.build_store(private, "--chunk-bytes", "50")
        (private / "composition.json").write_text(json.dumps(self.base_compact()), encoding="utf-8")
        res = run([RENDER, "--store", str(store), str(private)], cwd=self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("diff chunk(s) unconsumed", res.stdout)

        private2 = self.root / "p3"
        private2.mkdir()
        store2 = self.build_store(private2)
        dup = self.base_compact()
        dup["record"]["verification"]["tasks"].append(
            {"id": "a/wrong-return", "type": "candidate", "trigger": "must-fix", "ruling": "demonstrated", "evidence": "dup"}
        )
        (private2 / "composition.json").write_text(json.dumps(dup), encoding="utf-8")
        res2 = run([RENDER, "--store", str(store2), str(private2)], cwd=self.repo)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("write proof once", res2.stdout)

        routed = self.base_compact()
        routed["record"]["routed"] = {"unrecoverable_inputs": ["x"]}
        (private2 / "composition.json").write_text(json.dumps(routed), encoding="utf-8")
        res3 = run([RENDER, "--store", str(store2), str(private2)], cwd=self.repo)
        self.assertEqual(res3.returncode, 1)
        self.assertIn("record.routed", res3.stdout)


if __name__ == "__main__":
    unittest.main()
