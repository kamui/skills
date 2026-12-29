#!/usr/bin/env python3
"""Test round.py through local Git and a paginated gh stub.

Usage: python3 scripts/test_round.py
Input: temporary snapshots, confirmation records and a disposable repository.
Exit 0 on success, 1 on test failure, 2 on invalid arguments.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest


SCRIPT = Path(__file__).resolve().with_name("round.py")
GH = """#!/usr/bin/env python3
import json, os, sys
args = ' '.join(sys.argv[1:])
with open(os.environ['FIXTURE'], encoding='utf-8') as f:
    data = json.load(f)
if 'repo view' in args:
    print(json.dumps({'nameWithOwner': data.get('repo', 'demo/repo')}))
elif 'title,body' in args:
    print(json.dumps({'title': data.get('title', 'Old'), 'body': data.get('body', 'Old body')}))
elif 'pr view' in args:
    print(json.dumps({'number': 17, 'headRefOid': data.get('head', 'a'*40),
                      'url': 'https://example.test/demo/repo/pull/17', 'author': {'login': 'author'},
                      'baseRefName': 'main', 'title': 'Old', 'body': 'Old body'}))
elif 'pr edit' in args:
    if data.get('refuse_request'):
        sys.exit(1)
    if '--add-reviewer' in args:
        data['requests'] = data.get('requests', []) + [sys.argv[-1]]
    if '--title' in args:
        data['title'] = sys.argv[sys.argv.index('--title') + 1]
    if '--body-file' in args and not data.get('lost_body'):
        data['body'] = sys.stdin.read()
    with open(os.environ['FIXTURE'], 'w', encoding='utf-8') as f:
        json.dump(data, f)
elif 'PATCH' in args:
    row = data['general'][0]
    row['body'] = json.load(sys.stdin)['body']
    with open(os.environ['FIXTURE'], 'w', encoding='utf-8') as f:
        json.dump(data, f)
    print(json.dumps({} if data.get('lost_patch') else row))
elif 'POST' in args:
    if 'replies' in args:
        with open(sys.argv[-1], encoding='utf-8') as f:
            body = json.load(f)['body']
        print(json.dumps({'id': 55, 'html_url': 'reply', 'in_reply_to_id': 1, 'body': body}))
    elif data.get('ambiguous'):
        print('{}')
    else:
        row = {'id': 88, 'html_url': 'summary', 'body': json.load(sys.stdin)['body'],
               'user': {'login': 'fixer', 'type': 'User'}}
        data['general'].append(row)
        data['inline'][0]['body'] += data.get('late', '')
        for name, late in data.get('arriving', {}).items():
            data[name].append(late)
        with open(os.environ['FIXTURE'], 'w', encoding='utf-8') as f:
            json.dump(data, f)
        print(json.dumps(row))
elif 'graphql' in args:
    if '--input' in args:
        with open(sys.argv[-1], encoding='utf-8') as f:
            request = json.load(f)
        assert 'unresolveReviewThread' in request['query']
        data['resolved'] = False
        with open(os.environ['FIXTURE'], 'w', encoding='utf-8') as f:
            json.dump(data, f)
        print(json.dumps({'data': {'unresolveReviewThread': {'thread': {'isResolved': False}}}}))
        sys.exit(0)
    info = {'hasNextPage': False, 'endCursor': None}
    threads = {'nodes': [{'id': 'T1', 'isResolved': data.get('resolved', False), 'isOutdated': False,
                          'comments': {'nodes': [{'fullDatabaseId': '1'}]}}], 'pageInfo': info}
    print(json.dumps([{'data': {'repository': {'pullRequest': {'reviewThreads': threads}}}}]))
else:
    assert '--paginate' in args
    name = 'reviews' if '/reviews' in args else 'general' if '/issues/' in args else 'inline'
    if data.get('fail') == name:
        sys.exit(1)
    print(json.dumps([data[name][:1], data[name][1:]]))
"""


class Round(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="review fixture ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("commit", "--allow-empty", "-qm", "first")
        self.fixture = self.root / "fixture.json"
        self.data = {"inline": [{"id": 1, "body": "first"}, {"id": 2, "body": "second"}],
                     "general": [], "reviews": []}
        gh = self.root / "gh"
        gh.write_text(GH, encoding="utf-8")
        gh.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                        TMPDIR=str(self.root), FIXTURE=str(self.fixture))

    def run_cli(self, *args, status=0, stdin="", cwd=None):
        self.fixture.write_text(json.dumps(self.data), encoding="utf-8")
        result = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd or self.repo, env=self.env, input=stdin,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.data = json.loads(self.fixture.read_text(encoding="utf-8"))
        return result.stdout

    def inventory(self):
        output = self.run_cli("inventory", "demo", "repo", "17")
        self.assertIn('"body":"second"', output)
        self.assertIn("## Check evidence", output)
        self.assertIn("## Rating a finding", output)
        self.assertNotIn("def thread_pages", output)
        self.assertNotIn("You are the reviewer", output)
        return Path(output.splitlines()[-1].removeprefix("inventory "))

    def test_delta_uses_confirmed_target_and_digest_and_preserves_edits(self):
        self.data["general"] = [{"id": 10, "body": "old"}]
        directory = self.inventory()
        self.data["inline"][1]["body"] = "changed"
        self.data["general"] = [{"id": 10, "body": "edited summary"}, {"id": 11, "body": "mine"},
                                {"id": 12, "body": "other"}]
        results = []
        for i, body, target, outcome in [(3, "sent", 1, "confirmed"), (4, "modified", 1, "confirmed"),
                                         (5, "sent", 2, "confirmed"), (6, "sent", 1, "ambiguous"),
                                         (7, "sent", 1, "confirmed")]:
            self.data["inline"].append(dict(id=i, body=body, in_reply_to_id=target, pull_request_review_id=i+20))
            results.append(dict(created_id=i, step="reply", outcome=outcome, target=1,
                                body_sha256=hashlib.sha256(b"sent").hexdigest()))
        self.data["reviews"] = [{"id": 23, "body": ""}, {"id": 27, "body": "more feedback"}]
        (directory / "write-results.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in results), encoding="utf-8")
        output = self.run_cli("reconcile", directory, "--created", "11")
        changes = [json.loads(line) for line in output.splitlines() if '"record":' in line]
        self.assertEqual({c["record"]["id"] for c in changes if "edited" in c}, {2, 10})
        self.assertEqual({c["record"]["id"] for c in changes if "new" in c}, {4, 5, 6, 12, 27})
        self.assertIn("reconciled ", output)

    def test_incomplete_reads_never_reconcile(self):
        directory = self.inventory()
        self.data["fail"] = "inline"
        self.assertNotIn("reconciled ", self.run_cli("reconcile", directory, status=1))
        output = self.run_cli("inventory", "demo", "repo", "17", status=1)
        partial = Path(output.splitlines()[-1].removeprefix("incomplete "))
        self.assertTrue((partial / "reviews.json").exists())
        self.assertNotIn("reconciled ", self.run_cli("reconcile", partial, status=2))

    def test_corrupt_write_log_fails_closed(self):
        directory = self.inventory()
        (directory / "write-results.jsonl").write_text("{", encoding="utf-8")
        self.assertNotIn("reconciled ", self.run_cli("reconcile", directory, status=2))

    def test_inventory_keeps_routing_fields_and_full_bodies(self):
        body = "Café\n" + "x" * 8192 + "\n<!-- finding id=last -->"
        self.data["inline"][1].update(body=body, user={"login": "reader", "type": "Bot"},
                                      in_reply_to_id=1, diff_hunk="omitted")
        output = self.run_cli("inventory", "demo", "repo", "17")
        rows = [json.loads(line)["inline-comments"] for line in output.splitlines()
                if line.startswith('{"inline-comments":')]
        self.assertEqual(rows[1], {"id": 2, "body": body, "user": {"login": "reader", "type": "Bot"},
                                   "in_reply_to_id": 1})
        directory = Path(output.splitlines()[-1].removeprefix("inventory "))
        raw = json.loads((directory / "inline-comments.json").read_text(encoding="utf-8"))
        self.assertEqual(raw, self.data["inline"])

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args], cwd=self.repo, check=True,
                              capture_output=True, text=True, encoding="utf-8").stdout.strip()

    def commit(self, **files):
        for name, text in files.items():
            (self.repo / f"{name}.py").write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "change")
        return self.git("rev-parse", "HEAD")

    def draft(self, directory, **changes):
        self.packet.update(changes)
        (directory / "round.json").write_text(json.dumps(self.packet), encoding="utf-8")

    def approve(self, directory):
        return self.run_cli("drafts", "--assess", directory, stdin="Both concerns hold.").splitlines()[-1].split()[1]

    def prepare_packet(self, **changes):
        head = self.git("rev-parse", "HEAD")
        reader = {"type": "User", "login": "reader"}
        self.data.update(head=head, reviews=[{"id": 9, "user": reader, "body": ""}])
        for row in self.data["inline"]:
            row.update(user=reader, html_url=f"https://example.test/demo/repo/pull/17#discussion_r{row['id']}")
        directory = self.inventory()
        self.packet = dict(head=head, review_ids=[9], summary=f"Answer\n<!-- addressed head={head} -->",
                           replies=[dict(id="one", comment_id=1, body="exact\n", action="none")])
        self.draft(directory, **changes)
        return directory, self.approve(directory)

    def refuse(self, directory, digest):
        self.run_cli("publish", directory, digest, status=2)
        self.assertFalse((directory / "writes.jsonl").exists())

    def test_inventory_shows_commented_and_changed_code_at_the_reviewed_head(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        (self.repo / "README.md").write_text("Run the tests.\n", encoding="utf-8")
        self.data["head"] = self.commit(small="changed = 1\n", big="".join(f"line{n} = {n}\n" for n in range(1, 9001)),
                                        huge="x = 1\n" * 9000)
        self.data["inline"][0].update(path="big.py", line=500)
        output = self.run_cli("inventory", "demo", "repo", "17")
        self.assertIn("1\tchanged = 1", output)
        self.assertIn("500\tline500 = 500", output)
        self.assertNotIn("line600 = 600", output)
        self.data["reviews"] = [self.minor_review("big/a", body="anchor [`big.py:700-702`](url)\n<!-- review-run head=a -->")]
        self.assertIn("700\tline700 = 700", self.run_cli("inventory", "demo", "repo", "17"))
        self.data["reviews"][0]["body"] = self.data["reviews"][0]["body"].replace("big.py", "../outside.txt")
        (self.root / "outside.txt").write_text("outside the checkout\n", encoding="utf-8")
        self.assertNotIn("outside the checkout", self.run_cli("inventory", "demo", "repo", "17"))
        self.data["reviews"] = []
        self.assertIn('{"repository instructions":["README.md"]}', output)
        self.assertIn('{"not shown":["huge.py"]}', output)
        (self.repo / "small.py").write_text("dirty = 1\n", encoding="utf-8")
        self.assertIn('"checkout differs"', self.run_cli("inventory", "demo", "repo", "17"))
        self.data["head"] = "b" * 40
        self.assertNotIn("line500", self.run_cli("inventory", "demo", "repo", "17"))

    def test_brief_shows_committed_evidence_without_the_drafts(self):
        self.data["head"] = self.commit(source="old = 1\n")
        directory = self.inventory()
        self.commit(source="new = 1\n")
        self.run_cli("check", directory, sys.executable, "-c", "pass")
        (directory / "round.json").write_text('{"summary":"private draft"}', encoding="utf-8")
        output = self.run_cli("brief", directory)
        for expected in ["You are the reviewer", "action=consider blocking=false", "\n## Rating a finding\n", "\n## Questions\n", '"body":"second"', "+new = 1", '"exit":0', f"drafts --assess {directory.resolve()} <<"]:
            self.assertIn(expected, output)
        self.assertNotIn("private draft", output)
        (self.repo / "source.py").write_text("uncommitted = 1\n", encoding="utf-8")
        self.run_cli("brief", directory, status=2)

    def test_brief_shows_a_change_that_git_settings_would_hide(self):
        ran = self.root / "helper-ran"
        helper = self.root / "helper"
        helper.write_text(f"#!/bin/sh\ntouch '{ran}'\nsort \"$1\"\n", encoding="utf-8")
        helper.chmod(0o755)
        self.git("config", "diff.sorted.textconv", f"'{helper}'")
        (self.repo / ".gitattributes").write_text("steps.txt diff=sorted\n*.py -diff\n*.lock -diff\n", encoding="utf-8")
        (self.repo / "logo.png").write_bytes(b"PNG\0")
        (self.repo / "latin.py").write_bytes(b"name = 'caf\xe9'\n")
        (self.repo / "big.lock").write_text("old\n" * 9000, encoding="utf-8")
        (self.repo / "steps.txt").write_text("compile\ntest\n", encoding="utf-8")
        self.data["head"] = self.commit(source="old = 1\n")
        directory = self.inventory()
        (self.repo / "steps.txt").write_text("test\ncompile\n", encoding="utf-8")
        reordered = self.commit(source="old = 1\n")
        self.git("diff", self.data["head"], reordered)
        self.assertTrue(ran.exists(), "the fixture does not use the helper")
        ran.unlink()
        self.git("config", "diff.external", "true")
        for name, value in {"color.ui": "always", "diff.submodule": "log", "diff.relative": "true"}.items():
            self.git("config", name, value)
        top, self.repo = self.repo, self.repo / "elsewhere"
        self.repo.mkdir()
        output = self.run_cli("brief", directory)
        self.repo = top
        self.assertIn("-compile\n test\n+compile\n", output)
        self.assertNotIn("No code changed", output)
        (self.repo / "logo.png").write_bytes(b"PNG\0\1")
        (self.repo / "latin.py").write_bytes(b"name = 'th\xe9'\n")
        (self.repo / "big.lock").write_text("new\n" * 9000, encoding="utf-8")
        self.commit(source="new = 1\n")
        output = self.run_cli("brief", directory)
        for expected in ("-old = 1\n+new = 1\n", "+name = 'th\ufffd'\n", "Binary files a/logo.png and b/logo.png differ",
                         "Binary files a/big.lock and b/big.lock differ"):
            self.assertIn(expected, output)
        [command] = json.loads(next(line for line in output.splitlines() if "omitted text" in line)).popitem()[1]
        shown = subprocess.run(["bash", "-c", command], cwd=self.repo, capture_output=True, text=True, encoding="utf-8")
        self.assertIn("\n-old\n", shown.stdout)
        self.assertIn("\n+new\n", shown.stdout)
        self.assertEqual(output.count("Binary files"), 2)
        self.assertNotIn("No code changed", output)
        self.assertFalse(ran.exists())

    def test_brief_lists_commands_that_decode_utf_16_text(self):
        (self.repo / "both.sql").write_bytes("select 1;\n".encode("utf-16"))
        self.data["head"] = self.commit(source="old = 1\n")
        directory = self.inventory()
        (self.repo / "both.sql").write_bytes("select 2;\n".encode("utf-16"))
        (self.repo / "added.sql").write_bytes("select 3;\n".encode("utf-16"))
        self.commit(source="old = 1\n")
        output = self.run_cli("brief", directory)
        commands = json.loads(next(line for line in output.splitlines() if "omitted text" in line)).popitem()[1]
        shown = [subprocess.run(["bash", "-c", command], cwd=self.repo, capture_output=True).stdout.decode("utf-8") for command in commands]
        self.assertEqual(shown[0], "select 3;\n")
        self.assertTrue(shown[1].endswith("\n-select 1;\n+select 2;\n"), shown[1])

    def test_brief_lists_an_ignored_submodule(self):
        (self.repo / ".gitmodules").write_text('[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = all\n', encoding="utf-8")
        self.git("add", "-A")
        heads = []
        for digit in "12":
            self.git("update-index", "--add", "--cacheinfo", f"160000,{digit * 40},sub")
            self.git("commit", "-qm", "bump")
            heads.append(self.git("rev-parse", "HEAD"))
        self.data["head"] = heads[0]
        directory = self.inventory()
        self.assertEqual(self.git("diff", *heads), "", "the fixture does not hide the change")
        output = self.run_cli("brief", directory)
        self.assertIn(f"+Subproject commit {'2' * 40}", output)
        self.assertNotIn("No code changed", output)

    def test_drafts_open_only_after_an_assessment(self):
        directory, digest = self.prepare_packet()
        (directory / "assessments.jsonl").unlink()
        self.assertEqual(self.run_cli("drafts", "--assess", directory, status=2, stdin=" \n"), "")
        self.assertEqual(self.run_cli("drafts", directory, status=2), "")
        self.refuse(directory, digest)
        self.assertEqual(self.approve(directory), digest)
        self.draft(directory, summary="Reworded. " + self.packet["summary"])
        self.refuse(directory, digest)
        reworded = self.run_cli("drafts", directory).splitlines()[-1].split()[1]
        self.assertNotEqual(reworded, digest)
        self.run_cli("publish", directory, reworded)

    def test_drafts_wait_for_atomic_delivery(self):
        directory, digest = self.prepare_packet()
        waiting = (directory / "round.json").rename(directory / "private")
        deliver = threading.Timer(0.4, waiting.rename, args=(directory / "round.json",))
        deliver.start()
        self.addCleanup(deliver.join)
        self.assertEqual(self.approve(directory), digest)

    def test_reviewed_title_and_description_are_applied_unless_they_moved(self):
        directory, digest = self.prepare_packet(title="New", body="New body")
        self.data["body"] = "Someone else's edit"
        self.run_cli("publish", directory, digest, status=2)
        self.assertEqual((self.data.get("title"), self.data["general"]), (None, []))

        directory, digest = self.prepare_packet(title="New", body="New body")
        self.data.update(body="Old body")
        self.run_cli("publish", directory, digest)
        self.assertEqual((self.data["title"], self.data["body"]), ("New", "New body"))

    def test_unconfirmed_description_stops_before_the_summary(self):
        directory, digest = self.prepare_packet(body="New body")
        self.data["lost_body"] = True
        self.run_cli("publish", directory, digest, status=2)
        self.assertEqual(self.data["general"], [])

    def test_publication_requires_reviewed_text_target_and_head(self):
        directory, digest = self.prepare_packet()
        for key, value in [("head", "b"*40), ("repo", "other/repo")]:
            self.data[key] = value
            self.refuse(directory, digest)
            self.data.update(head=self.packet["head"], repo="demo/repo")
        self.draft(directory, summary="changed " + self.packet["summary"])
        self.refuse(directory, digest)

    def test_publication_keeps_reviewed_bytes_and_refuses_replay(self):
        directory, digest = self.prepare_packet()
        text = self.run_cli("publish", directory, digest)
        self.assertIn('"threads":{"1":"open"},"requested":["reader"]', text)
        self.assertEqual(self.data["requests"], ["reader"])
        self.assertEqual([row["body"] for row in self.data["general"]], [self.packet["summary"]])
        row = json.loads((directory / "writes.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((row["body"], row["thread_id"]), ("exact\n", "T1"))
        self.run_cli("publish", directory, digest, status=2)
        self.assertEqual(len(self.data["general"]), 1)

    def test_review_routing_follows_the_reviewer_identity(self):
        users = {9: ("reader", "User"), 10: ("app[bot]", "Bot"), 11: ("Author", "User")}
        directory, _ = self.prepare_packet()
        (directory / "reviews.json").write_text(json.dumps(
            [dict(id=i, user=dict(login=login, type=kind)) for i, (login, kind) in users.items()]), encoding="utf-8")
        for ids in ([], [99], [9, 11]):
            self.draft(directory, review_ids=ids)
            self.run_cli("drafts", "--assess", directory, status=2, stdin="assessed")
        self.draft(directory, review_ids=[9, 10, 11, 9],
                   summary="Re-requesting review from @Author.\n" + self.packet["summary"])
        digest = self.approve(directory)
        self.data["reviews"] = json.loads((directory / "reviews.json").read_text(encoding="utf-8"))
        self.run_cli("publish", directory, digest)
        self.assertEqual(self.data["requests"], ["reader"])

    def test_unknown_reply_destination_is_refused(self):
        directory, _ = self.prepare_packet()
        self.draft(directory, replies=[dict(id="one", comment_id=999, body="exact", action="none")])
        self.run_cli("drafts", "--assess", directory, status=2, stdin="assessed")

    def test_summary_answers_preserve_the_addressed_question_ids(self):
        directory, _ = self.prepare_packet()
        head = self.packet["head"]
        review = self.data["reviews"][0]
        review["body"] = (f"## Open questions\nPast the end?\n<!-- question id=past-end head={head} -->\n"
                          f"Next page?\n<!-- question id=question/next head={head} action=question -->")
        self.data["reviews"].append(dict(review, id=10, body=review["body"].replace("past-end", "question/past-end")))
        (directory / "reviews.json").write_text(json.dumps(self.data["reviews"]), encoding="utf-8")
        summary = (f"Empty.\n<!-- reply to=past-end disposition=answered head={head} -->\n"
                   f"None.\n<!-- reply to=question/next disposition=answered head={head} -->\n"
                   f"<!-- addressed head={head} -->")
        for wrong in (summary.replace("past-end", "question/past-end"), summary.replace("question/next", "next")):
            self.draft(directory, summary=wrong)
            self.run_cli("drafts", "--assess", directory, status=2, stdin="Both answers checked.")
        self.draft(directory, summary=summary)
        self.run_cli("publish", directory, self.approve(directory))
        self.assertEqual(self.data["general"][0]["body"], summary)

    def minor_review(self, *ids, submitted="2026-09-02T00:00:00Z", **changes):
        head = self.git("rev-parse", "HEAD")
        trailers = [f"<!-- finding id={i} head={head} priority=P3 action=consider blocking=false kind=bug -->" for i in ids]
        body = "\n\n".join(["**Approved** — no must-fix findings.", *trailers, f"<!-- review-run head={head} workflow=v5b-61 -->"])
        return dict(dict(id=9, user={"type": "User", "login": "reader"}, body=body, submitted_at=submitted), **changes)

    def pending(self):
        return json.loads(self.run_cli("pending", "demo", "repo", "17"))["minor findings without a disposition"]

    def test_pending_lists_minor_findings_the_latest_review_left_unanswered(self):
        self.data["reviews"] = [self.minor_review("queue/a", "queue/b")]
        self.assertEqual(self.pending(), ["queue/a", "queue/b"])
        answer = dict(id=30, created_at="2026-09-02T01:00:00Z", updated_at="2026-09-02T01:00:00Z",
                      body="Done.\n\n<!-- reply to=queue/a disposition=declined head=a -->\n<!-- addressed head=a -->")
        self.data["general"] = [answer]
        self.assertEqual(self.pending(), ["queue/b"])
        self.data["general"] = [dict(answer, body=answer["body"].replace("queue/a", i), id=n) for n, i in enumerate(("queue/a", "queue/b"), 30)]
        self.assertEqual(self.pending(), [])
        # A review that shows an item again, such as a failed fix, needs a new answer. One without it needs none.
        self.data["reviews"].append(self.minor_review("queue/b", submitted="2026-09-03T00:00:00Z", id=10))
        self.assertEqual(self.pending(), ["queue/b"])
        self.data["reviews"].append(self.minor_review(submitted="2026-09-04T00:00:00Z", id=11))
        self.assertEqual(self.pending(), [])
        # Neither an unmarked human review, a quoted trailer nor a more serious finding counts.
        quoted = "```\n" + self.minor_review("queue/quoted")["body"].split("\n\n")[1] + "\n```\n"
        serious = self.minor_review("queue/big")["body"].replace("P3", "P2")
        self.data["reviews"] += [dict(id=12, user={"type": "User", "login": "human"}, body="Thanks", submitted_at="2026-09-05T00:00:00Z"),
                                 self.minor_review(id=13, submitted="2026-09-05T00:00:00Z", body=quoted + serious)]
        self.assertEqual(self.pending(), [])

    def remaining(self, *args, **kwargs):
        lines = self.run_cli("remaining", "--reviewer", "reader", "demo", "repo", "17", *args, **kwargs).splitlines()
        return [json.loads(line) for line in lines]

    def test_remaining_reads_the_named_reviewers_latest_review(self):
        self.data.update(head=self.git("rev-parse", "HEAD"), inline=[{"id": 1, "body": ""}], resolved=True)
        body = ("**Incomplete (advisory)** — no findings.\n\n## Unfinished verification\n\n- `migrate` — Not run. Settled by: a run.\n\n"
                f"<!-- review-run head={self.data['head']} workflow=v5b-63 execution=none files=complete verification=incomplete -->")
        self.data["reviews"] = [self.minor_review(body=body, html_url="review-9")]
        state, missing, others = self.remaining()
        self.assertEqual(state, {"head": self.data["head"], "review": {
            "url": "review-9", "status": "Incomplete", "head": self.data["head"], "execution": "none", "submitted_at": "2026-09-02T00:00:00Z"},
            "latest summary": None})
        self.assertEqual((missing, others), ({"missing verification": ["`migrate` — Not run. Settled by: a run."]}, {"other open items": []}))
        self.data["resolved"] = False
        self.assertEqual([list(item) for item in self.remaining()[2]["other open items"]], [["unresolved thread"]])
        self.run_cli("remaining", "demo", "repo", "17", status=2)
        self.run_cli("remaining", "--reviewer", "stranger", "demo", "repo", "17", status=2)
        self.data["fail"] = "reviews"
        self.assertIn("incomplete", self.run_cli("remaining", "--reviewer", "reader", "demo", "repo", "17", status=1))

    def test_remaining_lists_feedback_that_arrived_while_the_round_published(self):
        """`publish` replies on threads before it posts the summary, so a comment can predate the summary and still be unread."""
        directory, digest = self.prepare_packet()
        self.data["arriving"] = {"general": {"id": 40, "html_url": "late", "body": "The export drops a column.", "user": {"login": "human", "type": "User"},
                                             "created_at": "2026-09-02T02:00:00Z", "updated_at": "2026-09-02T02:00:00Z"}}
        self.run_cli("publish", directory, digest)
        for created in ("2026-09-02T01:59:59Z", "2026-09-02T02:00:00Z", "2026-09-02T02:00:01Z"):
            with self.subTest(created):
                next(row for row in self.data["general"] if row["id"] == 88).update(created_at=created, updated_at="2026-09-02T02:00:05Z")
                self.data["reviews"] = [self.minor_review(submitted="2026-09-02T01:00:00Z"),
                                        self.minor_review(id=10, submitted="2026-09-02T03:00:00Z")]
                state, _, others = self.remaining()
                self.assertEqual(state["latest summary"], "summary")
                self.assertIn(40, [item["feedback"]["id"] for item in others["other open items"] if "feedback" in item])

    def test_the_summary_answers_every_minor_finding_once(self):
        directory, _ = self.prepare_packet()
        head = self.packet["head"]
        self.data["reviews"] = [self.minor_review("queue/a", "queue/b")]
        (directory / "reviews.json").write_text(json.dumps(self.data["reviews"]), encoding="utf-8")
        self.assertIn('{"minor findings without a disposition":["queue/a","queue/b"]}', self.run_cli("brief", directory))

        def summary(*answers):
            return "\n".join(["Answers.", *(f"<!-- reply to={i} disposition={d} head={head} -->" for i, d in answers),
                              f"<!-- addressed head={head} -->"])
        done = ("queue/a", "implemented")
        for answers in ([], [done], [done, ("queue/b", "answered")], [done, ("queue/b", "declined"), ("queue/b", "blocked")]):
            self.draft(directory, summary=summary(*answers), replies=[])
            self.assertEqual(self.run_cli("drafts", "--assess", directory, status=2, stdin="Checked."), "")
        self.draft(directory, summary=summary(done, ("queue/b", "declined")), replies=[])
        self.run_cli("publish", directory, self.approve(directory))
        self.assertEqual([row["body"] for row in self.data["general"]], [self.packet["summary"]])
        self.data["general"][0].update(created_at="2026-09-02T01:00:00Z")
        self.assertEqual(self.pending(), [])

    def test_same_head_summary_arriving_after_inventory_stops_before_writes(self):
        directory, digest = self.prepare_packet()
        self.data["general"] = [{"id": 31, "body": self.packet["summary"]}]
        self.refuse(directory, digest)

    def test_changed_feedback_blocks_resolution_before_any_write(self):
        directory, digest = self.prepare_packet(
            replies=[dict(id="one", comment_id=1, body="exact\n", action="resolve")])
        self.data["inline"][0]["body"] = "updated question"
        self.refuse(directory, digest)
        self.data["inline"][0]["body"] = "first"
        self.data["inline"].append(dict(id=3, in_reply_to_id=1, body="still broken"))
        self.refuse(directory, digest)

    def test_app_status_comments_do_not_block_or_count_as_feedback(self):
        directory, digest = self.prepare_packet()
        status = dict(id=40, body="Coverage 90%", html_url="status", user=dict(login="ci[bot]", type="Bot"))
        self.data["general"] = [status]
        output = self.run_cli("publish", directory, digest)
        self.assertIn('"new":"general-comments"', output)
        self.assertEqual(self.data["general"][1]["body"], self.packet["summary"])

    def test_ambiguous_summary_leaves_one_journal_entry(self):
        directory, digest = self.prepare_packet()
        self.data["ambiguous"] = True
        self.run_cli("publish", directory, digest, status=2)
        self.run_cli("publish", directory, digest, status=2)
        log = (directory / "publication.jsonl").read_text(encoding="utf-8")
        self.assertEqual(json.loads(log), {"posting": digest})

    def test_refused_request_keeps_the_reconciled_summary(self):
        directory, digest = self.prepare_packet()
        self.data.update(late="\nCan we add coverage?", refuse_request=True)
        self.run_cli("publish", directory, digest, status=2)
        self.assertIn("**Unaddressed**", self.data["general"][0]["body"])
        log = (directory / "publication.jsonl").read_text(encoding="utf-8")
        self.assertIn('"requesting": "reader"', log)
        self.assertNotIn('"requested"', log)

    def test_late_edit_reopens_its_thread_and_heads_the_summary(self):
        self.data["resolved"] = True
        directory, digest = self.prepare_packet()
        self.data["late"] = "\nCan we add coverage?"
        output = self.run_cli("publish", directory, digest)
        self.assertIn('"threads":{"1":"reopened"}', output)
        self.assertFalse(self.data["resolved"])
        reply = json.loads((directory / "late/writes.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((reply["comment_id"], reply["action"]), (1, "reopen"))
        body = self.data["general"][0]["body"]
        self.assertTrue(body.startswith("**Unaddressed**"))
        self.assertIn("[Edited feedback from reader](https://example.test/demo/repo/pull/17#discussion_r1)", body)
        self.assertIn("> Can we add coverage?", body)
        self.assertTrue(body.endswith(self.packet["summary"]))

    def test_every_late_arrival_is_listed_and_open_threads_stay_untouched(self):
        directory, digest = self.prepare_packet()
        other = dict(type="User", login="other")
        self.data["arriving"] = {
            "inline": dict(id=70, in_reply_to_id=1, body="Still broken for tuples.", html_url="u70", user=other),
            "general": dict(id=71, body="Second thought.", html_url="u71", user=other),
            "reviews": dict(id=72, body="Please hold.", html_url="u72", user=other)}
        output = self.run_cli("publish", directory, digest)
        self.assertIn('"threads":{"1":"open"}', output)
        self.assertFalse((directory / "late").exists())
        self.assertEqual(self.data["general"][0]["body"].count("New feedback from other"), 3)

    def test_late_markup_is_linked_without_being_quoted(self):
        directory, digest = self.prepare_packet()
        self.data["late"] = "\n@reader <!-- addressed head=fake -->"
        self.run_cli("publish", directory, digest)
        body = self.data["general"][0]["body"]
        self.assertIn("[Edited feedback from reader]", body)
        self.assertNotIn("fake", body)

    def test_lost_summary_update_is_reported_and_not_replayed(self):
        directory, digest = self.prepare_packet()
        self.data.update(late="\nCan we add coverage?", lost_patch=True)
        self.run_cli("publish", directory, digest, status=2)
        self.run_cli("publish", directory, digest, status=2)
        log = (directory / "publication.jsonl").read_text(encoding="utf-8")
        self.assertEqual(log.count('"amending"'), 1)
        self.assertNotIn("requests", self.data)

    def test_check_before_shows_whether_the_fix_is_what_passes(self):
        self.env.pop("PYTHONDONTWRITEBYTECODE", None)
        self.env.pop("PYTHONPYCACHEPREFIX", None)
        self.data["head"] = self.commit(source="value = 1\n", other="same = 1\n")
        directory = self.inventory()
        head = self.commit(source="value = 2\n", added="new = 1\n")
        cmd = [sys.executable, "-c", "import source; assert source.value == 2"]
        output = self.run_cli("check", "--before", "source.py", "--before", "added.py", directory, *cmd)
        entries = [json.loads(line) for line in output.splitlines() if line.startswith('{"head"')]
        self.assertIn("AssertionError", Path(entries[1]["output"]).read_text(encoding="utf-8"))
        self.assertEqual([entry["exit"] for entry in entries], [0, 1])
        self.assertEqual(entries[1]["original"]["paths"], ["source.py", "added.py"])
        self.assertEqual((self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")), ("", head))
        self.assertIn('"candidate"', self.run_cli("evidence", directory))
        self.run_cli("check", "--before", "other.py", directory, *cmd, status=1)
        self.run_cli("check", "--before", "missing.py", directory, *cmd, status=2)
        (self.repo / "source.py").write_text("value = 3\n", encoding="utf-8")
        self.run_cli("check", "--before", "source.py", directory, *cmd, status=2)
        self.assertEqual((self.repo / "source.py").read_text(encoding="utf-8"), "value = 3\n")

    def test_check_before_takes_repository_paths_in_a_subdirectory(self):
        package = self.repo / "pkg"
        package.mkdir()
        self.data["head"] = self.commit(**{"config": "value = 'old root'\n", "pkg/config": "value = 'old package'\n"})
        output = self.run_cli("inventory", "demo", "repo", "17")
        directory = Path(output.splitlines()[-1].removeprefix("inventory "))
        for printed in (output.partition("\n## ")[0], output.partition("Next commands:\n")[2].partition(" brief ")[0]):
            self.assertIn("repository-relative", printed)
        self.commit(**{"config": "value = 'new root'\n", "pkg/config": "value = 'new package'\n"})
        show = [sys.executable, "-c", "import pathlib; seen = [pathlib.Path(p).read_text() for p in ('config.py', '../config.py')]; "
                                      "print(seen); assert 'old' not in str(seen)"]
        for path, restored in (("pkg/config.py", ("old package", "new root")), ("config.py", ("new package", "old root"))):
            with self.subTest(path):
                shown = self.run_cli("check", "--before", path, directory, *show, cwd=package)
                compared = [json.loads(line) for line in shown.splitlines() if line.startswith('{"head"')][1]
                seen = Path(compared["output"]).read_text(encoding="utf-8")
                self.assertTrue(all(text in seen for text in restored), seen)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_check_before_ignores_existing_bytecode(self):
        self.data["head"] = self.commit(source="value = 1\n")
        directory = self.inventory()
        self.env["PYTHONPYCACHEPREFIX"] = str(self.root / "cache")
        subprocess.run([sys.executable, "-m", "compileall", "-q", "--invalidation-mode", "unchecked-hash", "source.py"],
                       cwd=self.repo, env=self.env, check=True)
        self.commit(source="value = 2\n")
        self.run_cli("check", "--before", "source.py", directory, sys.executable, "-c",
                     "import source; assert source.value == 2")

    def inspect(self, status=0):
        output = self.run_cli("inventory", "--execution", "none", "demo", "repo", "17", status=status)
        return output, Path(output.splitlines()[-1].partition(" ")[2])

    def test_only_none_prints_the_inspection_rules_and_drops_the_check_command(self):
        self.data["head"] = self.commit(source="value = 1\n")
        default = self.run_cli("inventory", "demo", "repo", "17")
        explicit = self.run_cli("inventory", "--execution", "auto", "demo", "repo", "17")
        private = Path(default.splitlines()[-1].removeprefix("inventory "))
        self.assertEqual(default.replace(str(private), "DIR"),
                         explicit.replace(explicit.splitlines()[-1].removeprefix("inventory "), "DIR"))
        self.assertRegex(default, r"\n# .*[Ss]kip.*\npython3 " + re.escape(str(SCRIPT)) + " check --before <")
        brief = self.run_cli("brief", private)
        self.assertNotRegex(default + brief, "Inspection only|execution=none")
        self.assertTrue(default.startswith("## Skipped checks\n"), default[:80])
        self.assertEqual(default.count("\n## Skipped checks\n"), 0, "the rule prints once")
        for rules in ("## Skipped checks\n", "## Reused and CI evidence\n"):
            self.assertEqual(brief.count("\n" + rules), 1, rules)
        output, directory = self.inspect()
        self.assertRegex(output, r"\AThis round uses execution=none\..+\n\n## Inspection only\n")
        self.assertIn("\n## Reused and CI evidence\n", output)
        self.assertNotIn("round.py check", output)
        brief = self.run_cli("brief", directory)
        self.assertNotIn("Skipped checks", output + brief)
        for rules in ("\n## Inspection only\n", "\n## Reused and CI evidence\n", "\n## Independent review\n"):
            self.assertIn(rules, brief)
        notice = brief.splitlines()[0]
        self.assertTrue(notice.startswith("This round uses execution=none."), notice)
        self.assertEqual(brief.splitlines()[-2], notice)

    def test_none_refuses_every_check_in_the_round(self):
        self.data["head"] = self.commit(source="value = 1\n")
        _, directory = self.inspect()
        ran = self.root / "ran"
        cmd = [sys.executable, "-c", f"open({str(ran)!r}, 'w').close()"]
        for value in (2, 3):  # the fix, then a correction after review
            head = self.commit(source=f"value = {value}\n")
            self.run_cli("check", directory, *cmd, status=2)
            self.run_cli("check", "--before", "source.py", directory, *cmd, status=2)
            self.assertEqual((self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")), ("", head))
            self.assertNotIn('{"check":', self.run_cli("brief", directory))
        self.assertFalse(ran.exists())
        self.assertFalse((directory / "checks.jsonl").exists())

    def test_none_survives_an_incomplete_inventory(self):
        self.data["fail"] = "reviews"
        output, directory = self.inspect(status=1)
        self.assertIn("## Inspection only\n", output)
        self.run_cli("check", directory, sys.executable, "-c", "pass", status=2)

    def test_the_skip_rule_survives_an_incomplete_inventory(self):
        self.data["fail"] = "reviews"
        self.assertIn("## Skipped checks\n", self.run_cli("inventory", "demo", "repo", "17", status=1))

    def test_none_holds_with_a_relative_temporary_directory(self):
        self.env["TMPDIR"] = "../"
        self.data["head"] = self.git("rev-parse", "HEAD")
        _, directory = self.inspect()
        self.assertFalse(directory.is_absolute())
        self.run_cli("check", directory, sys.executable, "-c", "pass", status=2)
        self.assertIn("This round uses execution=none.", self.run_cli("brief", directory))

    def test_none_carries_into_the_reconciled_copy(self):
        for setting, status in (("none", 2), ("auto", 0)):
            output = self.run_cli("inventory", "--execution", setting, "demo", "repo", "17")
            output = self.run_cli("reconcile", output.splitlines()[-1].partition(" ")[2])
            fresh = output.splitlines()[-1].removeprefix("reconciled ")
            self.run_cli("check", fresh, sys.executable, "-c", "pass", status=status)

    def test_none_reuses_an_earlier_check_only_at_its_head_and_inputs(self):
        self.data["head"] = self.commit(source="value = 1\n")
        earlier = self.inventory()
        self.run_cli("check", earlier, sys.executable, "-c", "pass")
        _, directory = self.inspect()
        self.assertEqual(self.run_cli("evidence", directory), "")
        self.assertIn('"candidate"', self.run_cli("evidence", earlier))
        self.commit(source="value = 2\n")
        self.assertEqual(self.run_cli("evidence", earlier), "")

    def test_check_history_excludes_changed_inputs_failures_and_old_heads(self):
        cmd = [sys.executable, "-c", "import os, sys; sys.exit(int(os.environ['CHECK_RC']))"]
        self.env["CHECK_RC"] = "0"
        self.run_cli("check", self.root, *cmd)
        self.assertIn('"candidate"', self.run_cli("evidence", self.root))
        (self.repo / "fixture").write_text("dirty", encoding="utf-8")
        self.assertEqual(self.run_cli("evidence", self.root), "")
        self.git("add", "fixture")
        self.git("commit", "-qm", "next")
        self.assertEqual(self.run_cli("evidence", self.root), "")
        self.run_cli("check", self.root, *cmd)
        self.env["CHECK_RC"] = "7"
        self.assertIn('"exit":7', self.run_cli("check", self.root, *cmd, status=1))
        self.assertEqual(self.run_cli("evidence", self.root), "")
        self.run_cli("check", self.root, "nonexistent-check-command", status=2)
        self.run_cli("check", self.root, sys.executable, "-c", "open('generated','w').close()")
        (self.repo / "generated").unlink()
        self.assertEqual(self.run_cli("evidence", self.root), "")


if __name__ == "__main__":
    unittest.main()
