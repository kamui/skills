#!/usr/bin/env python3
"""Exercise the review workflows' shared identity lookup and stubbed forge writes.

Usage: python3 tests/integration/test_reviewer_identity.py
Inputs: the installed-helper instructions, a disposable fork checkout, a fake
forge and the publication and thread fixtures. Exit 0 on success, 1 on failure.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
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
        for entry in ("finish-it/SKILL.md", "review-code-publish/SKILL.md", "review-code-publish/references/publication.md"):
            instructions = (SKILLS / entry).read_text(encoding="utf-8")
            self.assertIn("whoami --tracker", instructions, entry)
            self.assertNotIn("literal command as-is", instructions, entry)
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
        tracker.write_text(declaration + legacy, encoding="utf-8")
        resolve = (SKILLS / "review-bot/SKILL.md").read_text(encoding="utf-8")
        commands = re.findall(r"^   (python3 .*whoami --tracker .*)$", resolve, re.MULTILINE)
        self.assertEqual(len(commands), 1)
        settings = {"tracker": str(tracker), "base_repo": bot.INSTALLED, "REVIEW_BOT_API": helper.forge.url,
                    "REVIEW_BOT_KEY": str(helper.key), "REVIEW_BOT_CACHE_DIR": "relative-cache", "REVIEW_BOT_NO_CACHE": "0"}
        with patch.dict(os.environ, settings):
            result = post.sh("sh", commands[0], cwd=installed)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"installation: 42 on {bot.INSTALLED}\n", result.stdout)
            self.assertIn("graphql login: reviewer\n", result.stdout)
            self.assertNotIn(str(marker), result.stdout)
            token_command = result.stdout.split("review-token command: ")[1].strip()
            post.root = checkout
            submitted, calls, _ = post.submission("sh", tok=token_command)
            self.assertEqual(submitted.returncode, 0, submitted.stdout)
            self.assertEqual(len(post.posts(calls)), 1)
            private = loop.fresh([threads.row("a", 101, "T1", "fixed", "resolve")])
            replied, state, _ = loop.run_loop(private, tok=token_command, cwd=checkout)
            self.assertEqual(replied.returncode, 0, replied.stdout)
            self.assertEqual([write["token"] for write in state["log"]], ["ghs_test1", "ghs_test1"])
            self.assertFalse((checkout / "relative-cache").exists())
            self.assertTrue((installed / "relative-cache").is_dir())
            tracker.write_text("## Reviewing identity\n" + legacy, encoding="utf-8")
            missing = post.sh("sh", commands[0], cwd=installed)
            self.assertEqual(missing.returncode, 2)
            self.assertIn("missing reviewing app or client id", missing.stderr)
            self.assertEqual(missing.stdout, "")
            self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
