#!/usr/bin/env python3
"""Exercise the review workflows' shared identity lookup and stubbed forge writes.

Usage: python3 tests/integration/test_reviewer_identity.py
Inputs: the installed-helper instructions, a disposable fork checkout, a fake
forge and the publication and thread fixtures. Exit 0 on success, 1 on failure.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_command_chains as chains
import test_thread_writes as threads

SKILLS = Path(__file__).resolve().parents[2] / "skills"
sys.path.insert(0, str(SKILLS / "review-bot/scripts"))
import test_review_token as bot


class ReviewerIdentity(unittest.TestCase):
    def test_both_workflows_spend_only_the_installed_helpers_command(self):
        bot.ReviewToken.setUpClass()
        self.addCleanup(bot.ReviewToken.tearDownClass)
        helper = bot.ReviewToken()
        helper.setUp()
        post = chains.Chains()
        post.setUp()
        self.addCleanup(post.tearDown)
        loop = threads.Loop()
        loop.setUp()
        self.addCleanup(loop.tearDown)

        installed = helper.case / "installed skill"
        (installed / "scripts").mkdir(parents=True)
        shutil.copy(bot.SCRIPT, installed / "scripts")
        checkout = helper.case / "fork checkout"
        tracker = checkout / "docs/agents/issue-tracker.md"
        tracker.parent.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/fork/widgets.git"],
                       cwd=checkout, check=True)
        marker = helper.case / "legacy-command-ran"
        legacy = f"- **Review-token command**: touch {shlex.quote(str(marker))}\n"
        declaration = f"## Reviewing identity\n- **Reviewing app**: Reviewer App\n- **Client id**: {bot.CLIENT_ID}\n"
        publisher = (SKILLS / "review-code-publish/SKILL.md").read_text(encoding="utf-8")
        delivery = (SKILLS / "finish-it/SKILL.md").read_text(encoding="utf-8")
        project = chains.block(publisher, '["review_child"]')
        interpreter = shlex.split(project)[:-1]
        isolated = subprocess.run([*interpreter, "import sys; print(sys.flags.isolated)"], cwd=checkout,
                                  check=True, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(isolated.stdout, "1\n")
        choose_event = chains.block(chains.PUBLICATION.read_text(encoding="utf-8"), 'case "$source/')
        settings = {"tracker": str(tracker), "base_repo": bot.INSTALLED, "authenticated_user": "author",
                    "REVIEW_BOT_API": helper.forge.url + "/api/v3", "REVIEW_BOT_KEY": str(helper.key),
                    "REVIEW_BOT_CACHE_DIR": "relative-cache", "REVIEW_BOT_NO_CACHE": "0"}
        post.root = checkout
        with patch.dict(os.environ, settings):
            os.environ.pop("GH_REPO", None)
            for workflow, text in (("finish-it", delivery), ("review-code-publish", publisher)):
                resolve = chains.block(text, "whoami --tracker")
                for available in (True, False):
                    with self.subTest(workflow=workflow, available=available):
                        tracker.write_text((declaration if available else "## Reviewing identity\n") + legacy,
                                           encoding="utf-8")
                        result = post.sh("sh", resolve, cwd=installed)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertNotIn(str(marker), result.stdout)
                        packet = json.loads(result.stdout)
                        self.assertEqual(set(packet), {"review_child", "publication"})
                        child = subprocess.run(["sh", "-c", project], input=result.stdout, check=True,
                                               capture_output=True, text=True, encoding="utf-8", cwd=checkout)
                        self.assertEqual(json.loads(child.stdout), {"reviewer": "reviewer" if available else "author"})
                        publication = packet["publication"]
                        token_command = publication["token_command"]
                        self.assertEqual(publication["base_repo"], bot.INSTALLED)
                        if available:
                            self.assertEqual(publication["source"], "installed-review-bot")
                            self.assertIsNone(publication["fallback_reason"])
                            self.assertEqual(shlex.split(token_command), ["cd", str(installed), "&&", "python3",
                                             str(installed / "scripts/review_token.py"), "token", "--client-id",
                                             bot.CLIENT_ID, bot.INSTALLED])
                        else:
                            self.assertEqual(publication["source"], "authenticated-user")
                            self.assertEqual(token_command, "")
                            self.assertEqual(publication["fallback_reason"], "missing reviewing app or client id in tracker doc")

                        forge_host = "forge.example"
                        expected_repo = f"{forge_host}/{bot.INSTALLED}"
                        expected_token = "ghs_test1" if available else "human-token"
                        for status, gate in (("Approved", "APPROVE"), ("Changes Requested", "REQUEST_CHANGES")):
                            expected_event = gate if available else "COMMENT"
                            for shell in chains.SHELLS:
                                with self.subTest(shell=shell, status=status):
                                    event = post.sh(shell, choose_event, env=dict(os.environ, source=publication["source"],
                                                    gating_authorized="yes", review_status=status))
                                    self.assertEqual(event.returncode, 0, event.stderr)
                                    self.assertEqual(event.stdout.strip(), expected_event)
                            submitted, calls, private = post.submission("sh", tok=token_command, event=event.stdout.strip(),
                                                                       base_repo=publication["base_repo"], forge_host=forge_host)
                            self.assertEqual(submitted.returncode, 0, submitted.stdout + submitted.stderr)
                            self.assertEqual(len(post.posts(calls)), 1)
                            calls = [json.loads(line) for line in (private / "token.log").read_text(encoding="utf-8").splitlines()]
                            self.assertEqual({(call["host"], call["repo"]) for call in calls}, {(forge_host, expected_repo)})
                            if available:
                                self.assertEqual([call["token"] for call in calls if "--silent" in call["args"]], [expected_token])
                            self.assertEqual([(call["event"], call["token"]) for call in calls if "POST" in call["args"]],
                                             [(expected_event, expected_token)])
                        private = loop.fresh([threads.row("a", 101, "T1", "fixed", "resolve")])
                        replied, state, _ = loop.run_loop(private, tok=token_command, cwd=checkout,
                                                          base_repo=publication["base_repo"], forge_host=forge_host)
                        self.assertEqual(replied.returncode, 0, replied.stdout)
                        self.assertEqual([(write["host"], write["base_repo"], write["token"]) for write in state["log"]],
                                         [(forge_host, expected_repo, expected_token)] * 2)
                        if available:
                            self.assertEqual(state["checks"], [expected_token])
                            dismissed, _, private = post.dismissal("sh", tok=token_command, forge_host=forge_host,
                                                                  base_repo=publication["base_repo"])
                            self.assertEqual(dismissed.returncode, 0, dismissed.stderr)
                            call = json.loads((private / "token.log").read_text(encoding="utf-8"))
                            self.assertEqual((call["host"], call["repo"], call["token"]),
                                             (forge_host, expected_repo, expected_token))
                        self.assertFalse(marker.exists())
            self.assertFalse((checkout / "relative-cache").exists())
            self.assertTrue((installed / "relative-cache").is_dir())


if __name__ == "__main__":
    unittest.main()
