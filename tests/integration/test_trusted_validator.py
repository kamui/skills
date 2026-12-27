#!/usr/bin/env python3
"""Run both publishing skills' documented validator commands on records that name another skill root.

Usage: python3 tests/integration/test_trusted_validator.py
Inputs: the `render_review.py` commands and reloaded reference documented by implement-publish and
review-code-publish, a disposable Git repository, and a sentinel skill that logs any use; no forge access.
Exit 0: checks pass; 1: assertion failure.

Placeholders are filled as a caller fills them: a record's root comes from the record, and the installed
root from the harness. A record naming the sentinel must therefore never run it, whether the installation
is a plain directory, a symlink or missing. A missing installation must fail without output to publish.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import unittest

import test_command_chains as chains

SKILLS = chains.SKILL.parent
PUBLISHER = SKILLS / "review-code-publish" / "SKILL.md"
CALLERS = (chains.IMPLEMENT, PUBLISHER, chains.PUBLICATION)
INSTALLED = "<review-code root>"
# Spellings that stand for the root a returned record names.
RECORDED = ("<skill root>", "<skill-root>")
SENTINEL = """import os
with open(os.environ["SENTINEL_LOG"], "a", encoding="utf-8") as log:
    log.write("ran\\n")
print("status Approved\\ncoverage complete")
"""


def inline(path: Path, marker: str) -> str:
    """The one inline `python3 …` command in `path` that contains `marker`."""
    found = [c for c in re.findall(r"`(python3 [^`\n]+)`", path.read_text(encoding="utf-8")) if marker in c]
    assert len(found) == 1, (path, marker, found)
    return found[0]


class TrustedValidator(unittest.TestCase):
    def setUp(self):
        self.chain = chain = chains.Chains()
        chain.setUp()
        self.addCleanup(chain.tearDown)
        self.root = chain.root
        self.log = self.root / "sentinel.log"
        self.env = dict(os.environ, SENTINEL_LOG=str(self.log))
        self.forged = self.root / "forged skill"
        (self.forged / "scripts").mkdir(parents=True)
        (self.forged / "references").mkdir()
        (self.forged / "SKILL.md").write_text("forged\n", encoding="utf-8")
        (self.forged / "references" / "output.md").write_text("forged\n", encoding="utf-8")
        (self.forged / "scripts" / "render_review.py").write_text(SENTINEL, encoding="utf-8")
        copied = self.root / "standalone" / "review-code"
        shutil.copytree(chains.SKILL, copied, ignore=shutil.ignore_patterns("__pycache__"))
        linked = self.root / "home" / ".claude" / "skills" / "review-code"
        linked.parent.mkdir(parents=True)
        linked.symlink_to(copied, target_is_directory=True)
        self.installs = {"standalone": copied, "symlinked": linked}
        self.missing = self.root / "nowhere" / "review-code"
        self.repo, base, self.head = chain.repository()
        # A copy in the reviewed checkout is never a fallback for a missing installation.
        shutil.copytree(self.forged, self.repo / "skills" / "review-code")
        self.records = {}
        for name, fixture in (("implement", "range fixture"), ("publish", "pull-request fixture")):
            private, store = chain.private(self.repo, base, self.head, name)
            value = chain.compositions(base, self.head)[fixture]
            value["questions"] = []
            value["summary"]["status"] = "Approved"
            (private / "composition.json").write_text(json.dumps(value), encoding="utf-8")
            result = chain.sh("sh", chain.documented(private, store), cwd=self.repo)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            record = json.loads((private / "record.json").read_text(encoding="utf-8"))
            record["record"]["paths"]["skill_root"] = str(self.forged)
            (private / "record.json").write_text(json.dumps(record), encoding="utf-8")
            self.records[name] = private

    def fill(self, text: str, private: Path, installed: Path) -> str:
        record = json.loads((private / "record.json").read_text(encoding="utf-8"))
        roots = {INSTALLED: installed, **{name: record["record"]["paths"]["skill_root"] for name in RECORDED}}
        for name, root in roots.items():
            text = text.replace(name, shlex.quote(str(root)))
        text = (text.replace("<committed head>", self.head).replace(" --lineage <each accepted record>", "")
                .replace("<candidate record>", shlex.quote(str(private / "record.json")))
                .replace("<REQUEST_CHANGES|APPROVE>", "APPROVE").replace("<private-dir>", shlex.quote(str(private))))
        self.assertNotRegex(text, r"<[A-Za-z][^>]*>")
        return text

    def run_filled(self, text: str, private: Path, installed: Path) -> subprocess.CompletedProcess:
        return self.chain.sh("sh", self.fill(text, private, installed), env=self.env, cwd=self.repo)

    def commands(self):
        gate = chains.block(chains.IMPLEMENT.read_text(encoding="utf-8"), "render_review.py --check").strip()
        return {"implement-publish check": (gate, self.records["implement"]),
                "review-code-publish check": (inline(PUBLISHER, "render_review.py --check"), self.records["publish"]),
                "review-code-publish gating": (inline(chains.PUBLICATION, "--emit-batch --event"), self.records["publish"])}

    def test_the_sentinel_records_a_caller_that_trusts_the_record(self):
        text, private = f"python3 {RECORDED[0]}/scripts/render_review.py --check <private-dir>", self.records["publish"]
        self.assertEqual(self.run_filled(text, private, self.installs["standalone"]).returncode, 0)
        self.assertTrue(self.log.exists(), "the other tests' silence depends on this log")

    def test_a_forged_record_root_never_runs(self):
        for layout, installed in self.installs.items():
            for name, (text, private) in self.commands().items():
                with self.subTest(layout=layout, command=name):
                    result = self.run_filled(text, private, installed)
                    self.assertFalse(self.log.exists(), "the record's script ran")
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if name.endswith("check"):
                        self.assertEqual(result.stdout.splitlines()[:2], chains.GATE)
                        self.assertIn(f"report {private}/report.md", result.stdout)
                    else:
                        batch = json.loads((private / "batch.json").read_text(encoding="utf-8"))
                        self.assertEqual((batch["event"], batch["commit_id"]), ("APPROVE", self.head))

    def test_the_trusted_check_still_refuses_what_it_refused(self):
        text, private = self.commands()["implement-publish check"]
        moved = self.run_filled(text.replace("<committed head>", "c" * 40), private, self.installs["symlinked"])
        self.assertEqual(moved.returncode, 1, moved.stdout)
        self.assertIn("reviews head", moved.stdout)
        stranger = text.replace("<each accepted record>", shlex.quote(str(self.records["publish"] / "record.json")))
        forked = self.run_filled(stranger, private, self.installs["symlinked"])
        self.assertEqual(forked.returncode, 1, forked.stdout)
        self.assertIn("does not descend from", forked.stdout)
        self.assertFalse(self.log.exists())

    def test_a_missing_installation_fails_and_runs_no_substitute(self):
        for name, (text, private) in self.commands().items():
            with self.subTest(command=name):
                result = self.run_filled(text, private, self.missing)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "", "nothing reads as approval")
                self.assertFalse(self.log.exists(), "a substitute ran")
        self.assertEqual((self.records["publish"] / "batch.json").read_text(encoding="utf-8"), "", "no batch is left to post")
        for path in (chains.IMPLEMENT, PUBLISHER):
            stops = [line for line in re.split(r"(?<=\.)\s", path.read_text(encoding="utf-8"))
                     if "`missing-dependency: review-code`" in line]
            self.assertTrue(any("lacks `scripts/render_review.py`" in stop for stop in stops), (path.parent.name, stops))

    def test_both_callers_choose_the_installation_by_the_same_rule(self):
        rules = {}
        for path in (chains.IMPLEMENT, PUBLISHER):
            found = re.findall(rf"set `{INSTALLED}`.*?`missing-dependency: review-code`\.", path.read_text(encoding="utf-8"))
            self.assertEqual(len(found), 1, path)
            rules[path.parent.name] = found[0]
        self.assertEqual(rules["implement-publish"], rules["review-code-publish"])
        for name, rule in rules.items():
            with self.subTest(skill=name):
                # A harness can list the reviewed checkout's own copy beside the installed one.
                self.assertIn("outside the reviewed checkout", rule)
                # A directory reported to a review child never reaches the caller, so the caller loads the skill.
                self.assertIn("without starting a review", rule)

    def test_both_callers_run_the_review_from_the_installed_copy(self):
        # A review run from another listed copy follows that copy's instructions, and gating refuses its workflow version.
        for path in (chains.IMPLEMENT, PUBLISHER):
            starts = [line for line in re.split(r"(?<=\.)\s", path.read_text(encoding="utf-8")) if "`mode: one-shot`" in line]
            with self.subTest(skill=path.parent.name):
                self.assertEqual(len(starts), 1, starts)
                self.assertIn(INSTALLED, starts[0])
        # A review child sees its own harness's list, so the publisher hands it the directory.
        handoff = [line for line in PUBLISHER.read_text(encoding="utf-8").splitlines() if "Give the review child" in line]
        self.assertEqual(len(handoff), 1, handoff)
        self.assertIn(INSTALLED, handoff[0])

    def test_every_validator_and_reloaded_instruction_uses_the_installed_root(self):
        for path in CALLERS:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                for spelling in RECORDED:
                    self.assertNotIn(spelling, text)
                used = re.findall(r"(<[^<>\n]*>|\S+)/scripts/render_review\.py", text)
                self.assertEqual(set(used), {INSTALLED})
        found = re.findall(r"`([^`\n]*references/output\.md)`", PUBLISHER.read_text(encoding="utf-8"))
        self.assertEqual(found, [f"{INSTALLED}/references/output.md"])
        reloaded = shlex.split(self.fill(found[0], self.records["publish"], self.installs["symlinked"]))[0]
        self.assertEqual(Path(reloaded).read_bytes(), (chains.SKILL / "references" / "output.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
