#!/usr/bin/env python3
"""Check that each skill resolves `execution` the same way and applies it to its reviews and its own checks.

Usage: python3 tests/integration/test_execution_handoffs.py
Inputs: the skills' instructions, the documented shortcut command and a synthetic packet; no forge access.
Exit 0: checks pass; 1: assertion failure.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

import test_command_chains as chains
import forge_packet
import render_review

SKILLS = chains.SKILL.parent
PUBLISHER, IMPLEMENT, ADDRESSER, DELIVERY = "review-code-publish", "implement-publish", "resolve-review", "finish-it"
PRECEDENCE = ("explicit choice for this run", "trusted user-global instructions", "then `auto`")


def lines(skill: str, *needles: str) -> list[str]:
    """The instruction lines that hold every needle."""
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    return [line for line in text.splitlines() if all(needle in line for needle in needles)]


class ExecutionHandoffs(unittest.TestCase):
    def test_every_skill_resolves_the_setting_in_one_order(self):
        for skill in ("review-code", PUBLISHER, IMPLEMENT, ADDRESSER, DELIVERY):
            with self.subTest(skill):
                found = lines(skill, "execution=auto|none")
                self.assertEqual(len(found), 1, found)
                places = [found[0].find(step) for step in PRECEDENCE]
                self.assertTrue(-1 < places[0] < places[1] < places[2], found[0])

    def test_every_dispatcher_passes_it_apart_from_the_review_instructions(self):
        for skill in (PUBLISHER, IMPLEMENT):
            with self.subTest(skill):
                passed = lines(skill, "resumed", "replacement", "follow-up", "separate")
                self.assertEqual(len(passed), 1, passed)
        self.assertEqual(len(lines(DELIVERY, "the review instructions or none, the resolved `execution` setting,")), 1)
        for skill in (IMPLEMENT, PUBLISHER):
            with self.subTest(handoff=skill):
                self.assertEqual(len(lines(DELIVERY, f"Brief the subagent to invoke `{skill}`", "`execution`", "separately", "on resume")), 1)

    def test_a_caller_can_limit_the_setting_to_reviews(self):
        self.assertEqual(len(lines(DELIVERY, "State in the packet that `execution` applies only to `review-code` reviews.")), 1)
        for skill in (IMPLEMENT, ADDRESSER):
            with self.subTest(skill):
                self.assertEqual(len(lines(skill, "execution=auto|none", "If the caller limits the setting to")), 1)

    def test_none_loads_the_rules_each_skill_keeps_out_of_a_default_run(self):
        self.assertEqual(len(lines(IMPLEMENT, "With `none`", "(references/inspection-only.md)")), 1)
        self.assertEqual(len(lines(ADDRESSER, "With `none`", "`--execution none`", "`inventory`")), 1)
        shared = ("Never bypass a Git hook", "Never claim an unrun check passed", "even on an early stop, say verification ran no project code",
                  "List required checks that still lack evidence separately from optional gaps")
        rules = {(IMPLEMENT, "inspection-only.md"): ("Missing optional checks never block publication", "`Incomplete`. Stop at the gate", "Don't push"),
                 (ADDRESSER, "addressing-protocol.md"): ("missing optional checks without blocking publication",
                                                         "which checks the user or caller requires", "every result you reuse",
                                                         "block publication if a required check", "stop before pushing, replying or resolving threads")}
        for (skill, name), own in rules.items():
            text = (SKILLS / skill / "references" / name).read_text(encoding="utf-8")
            text = text.partition("# Inspection only\n")[2].partition("\n### ")[0]
            for rule in shared + own:
                with self.subTest(skill, rule=rule):
                    self.assertIn(rule, text)

    def test_only_review_instructions_turn_the_shortcut_off(self):
        self.assertEqual(len(lines(PUBLISHER, "shortcut on only when the user gave no review instructions")), 1)
        self.assertEqual(len(lines(PUBLISHER, "setting alone leaves the duplicate-review shortcut on")), 1)

    def test_the_documented_shortcut_compares_the_setting(self):
        text = (chains.SKILL / "references" / "prior-state.md").read_text(encoding="utf-8")
        found = re.findall(r"`(python3 scripts/forge_packet\.py shortcut [^`]+)`", text)
        self.assertEqual(len(found), 1, found)
        with tempfile.TemporaryDirectory() as directory:
            page = chains.forge_fixtures.sample_root()
            pr = page["data"]["repository"]["pullRequest"]
            review = pr["reviews"]["nodes"][0]

            def packet(body: str) -> tuple[Path, dict]:
                review["body"] = body
                source, target = Path(directory) / "page.json", Path(directory) / "packet.json"
                source.write_text(json.dumps(page), encoding="utf-8")
                value = forge_packet.normalize([(str(source), page)])
                target.write_text(json.dumps(value), encoding="utf-8")
                return target, value

            _, value = packet("")
            merge_base = "c" * 40

            def shortcut(recorded: str, setting: str) -> str:
                path, _ = packet(f"<!-- review-run head={value['pr']['head_sha']} base-ref={value['pr']['base_ref']} "
                                 f"base-sha={value['pr']['base_sha']} merge-base={merge_base} workflow={render_review.WORKFLOW} "
                                 f"packet_context={forge_packet.packet_context(value)} supplied_inputs=no{recorded} -->")
                command = (found[0].replace("scripts/", shlex.quote(str(chains.SCRIPTS)) + "/", 1).replace("packet.json", shlex.quote(str(path)))
                           .replace("<id>", value["reviews"][0]["id"]).replace("<merge-base>", merge_base)
                           .replace("<yes|no>", "no").replace("<auto|none>", setting))
                self.assertNotRegex(command, r"<[a-z][^>]*>")
                result = subprocess.run(["sh", "-c", command], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.stderr, "")
                return "".join(line for line in result.stdout.splitlines() if line.startswith("identity "))

            for recorded, setting in (("", "auto"), (" execution=auto", "auto"), (" execution=none", "none")):
                self.assertEqual(shortcut(recorded, setting), "", (recorded, setting))
            for recorded, setting in (("", "none"), (" execution=auto", "none"), (" execution=none", "auto")):
                self.assertIn("review the full diff", shortcut(recorded, setting), (recorded, setting))


if __name__ == "__main__":
    unittest.main()
