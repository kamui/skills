#!/usr/bin/env python3
"""Drive the search, tightening and decision steps through the command line in a scratch repository.

Usage: python3 tests/review-code/test_candidates.py
Exit 0: checks pass; 1: assertion failure.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[2] / "skills" / "review-code"
CONTEXT = SKILL / "scripts" / "review_context.py"
RENDER = SKILL / "scripts" / "render_review.py"
sys.path.insert(0, str(SKILL / "scripts"))

import forge_fixtures
import forge_packet as fp
import render_review as rr
import review_context as rc

RELEASED = "Brief B: start from the people who depend on it"

BASE = {"cart.py": "".join(f"def f{n}(x):\n    y = x + {n}\n    z = y\n    a = z\n    b = a\n    c = b\n    return c\n\n\n" for n in range(6)),
        "old.py": "def gone():\n    return 1\n", "notes.md": "notes\n"}


def head_files() -> dict:
    text = BASE["cart.py"].replace("return c", "return b", 1).replace("y = x + 5", "y = x - 5")
    return {"cart.py": text, "notes.md": "changed notes\n"}


def line(place="cart.py:7", trigger="A caller passes 1.", result="`f0` returns the wrong value.", fix="Return `c`.", *doubt) -> str:
    return " | ".join([place, trigger, result, fix, *doubt])


class Candidates(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.commit(BASE, "Base")
        self.git("checkout", "-qb", "topic")
        (self.repo / "old.py").unlink()
        self.commit(head_files(), "Change")
        self.runs = 0

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()

    def commit(self, files, message):
        for name, text in files.items():
            (self.repo / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def script(self, path, *args, stdin="", code=0):
        result = subprocess.run([sys.executable, str(path), *map(str, args)], cwd=self.repo, input=stdin, capture_output=True,
                                text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def build(self, *extra, base="main"):
        self.runs += 1
        self.private = self.root / f"private-{self.runs}"
        self.private.mkdir()
        self.store = self.private / "review-context.json"
        return self.script(CONTEXT, "--base", base, "--head", "topic", "--store", self.store, *extra)

    def step(self, *args, stdin="", code=0):
        return self.script(CONTEXT, "--from", self.store, *args, stdin=stdin, code=code)

    def record(self, letter, *lines, reader=False, code=0):
        return self.step("--record", letter, *(["--reader"] if reader else []), stdin="\n".join(lines) + "\n", code=code)

    def lists(self):
        return json.loads(self.store.read_text(encoding="utf-8")).get("candidates", {})

    def both(self, first=(line(),), second=("none | the callers",)):
        self.build()
        self.record("A", *first, reader=True)
        self.record("B", *second, reader=True)

    def finalize(self, decisions, *extra, code=0, status="Approved", again=False, **changes):
        value = {"run": {"issues": [], "specs": []},
                 "summary": {"status": status, "intent": "Change f0.", "issue_fit": "Matches.", "coverage": "Full diff.", "check_details": []},
                 "decisions": decisions, "prior_items": [],
                 "record": {"repository": "acme/cart", "requirements": [], "files": "all-reviewed", "check_evidence": [], "verification": {"tasks": [], "outstanding": []}},
                 **changes}
        return self.script(RENDER, "--store", self.store, *extra, *([] if again else ["--stdin"]), self.private, stdin=json.dumps(value), code=code)

    def payload(self):
        return json.loads((self.private / "payload.json").read_text(encoding="utf-8"))["items"]

    # --- searching ------------------------------------------------------------

    def test_second_brief_is_released_only_by_the_first_list(self):
        setup = self.build("--brief", "A")
        self.assertIn("## Brief A: start from the lines", setup)
        self.assertLess(setup.index("## diff"), setup.index("## Brief A"))
        self.assertNotIn(RELEASED, setup)
        self.assertIn("--record A <<'LIST'", setup)
        for args in (("--brief", "B"), ("--record", "B")):
            self.assertIn("record list A first", self.step(*args, stdin=line(), code=1))
        self.assertEqual(self.lists(), {})
        self.assertIn("list A is not recorded", self.step("--candidates", code=1))
        reply = self.record("A", line())
        self.assertIn("Recorded in list A: A1.", reply)
        self.assertIn("Your next message must open code.", reply)
        self.assertIn(RELEASED, reply)
        self.assertNotIn("## Tighten", reply)
        self.assertIn("list B is not recorded", self.step("--candidates", code=1))
        reply = self.record("B", line("cart.py:47", fix="Add 5."))
        self.assertIn("## Tighten", reply)
        self.assertEqual(reply, self.step("--candidates"))

    def test_two_readers_record_in_parallel(self):
        self.build()
        for letter in "AB":
            shown = self.step("--brief", letter, "--reader")
            self.assertIn("The reviewer who sent you", shown)
            self.assertIn(f"--record {letter} --reader <<'LIST'", shown)
            self.assertIsNone(re.search(r"\{[a-z_]+\}", shown))
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(lambda letter: self.record(letter, line(), line(fix="Undo it."), reader=True), "AB"))
        for letter, reply in zip("AB", replies):
            self.assertIn(f"Reply with `{letter}: 2 recorded` and nothing else.", reply)
            self.assertNotIn("Brief", reply)
        self.assertEqual([item["id"] for letter in "AB" for item in self.lists()[letter]["items"]], ["A1", "A2", "B1", "B2"])

    def test_simultaneous_recording_loses_no_line(self):
        self.build()
        rounds = 15
        with ThreadPoolExecutor(2) as pool:
            for number in range(rounds):
                list(pool.map(lambda letter: self.record(letter, line(fix=f"Fix {letter}{number}."), reader=True), "AB"))
        for letter in "AB":
            self.assertEqual([item["fix"] for item in self.lists()[letter]["items"]], [f"Fix {letter}{n}." for n in range(rounds)])

    def test_setup_says_when_no_repository_was_found(self):
        note = "note: no repository was found; set `record.repository` to `owner/name` or the checkout's absolute path"
        shown = self.build("--brief", "A")
        self.assertEqual(shown.count(note), 1)
        self.assertLess(shown.index(note), shown.index("## Brief A"))
        self.assertNotIn("repository", json.loads(self.store.read_text(encoding="utf-8"))["context"])
        json.loads(self.build("--json"))
        self.git("remote", "add", "origin", "https://github.com/acme/cart.git")
        self.assertNotIn("no repository was found", self.build())

    def commit_awkward_files(self):
        """Lines that look like diff syntax, blank lines, a missing final newline, an added file and a deleted one."""
        rows = [f"row {n}" for n in range(300)]
        base = {"a.sql": "-- one\n\n" + "\n".join(rows) + "\n++ end", "gone.txt": "x\n\ny\n", "same.txt": "s\n", "long.txt": "one\n"}
        kept = [row for n, row in enumerate(rows) if n not in (4, 5, 20)]
        head = {"a.sql": "-- 1\n@@ -1 +1 @@\n\n" + "\n".join(kept[:100] + [f"new {n}" for n in range(200)] + kept[100:]) + "\n++ end\nlast\n",
                "new.txt": "n1\n\nn3", "same.txt": "s\n", "long.txt": "one\n" + "é" * 3000 + "\nthree\n"}
        self.git("checkout", "-q", "main")
        self.commit(base, "Before")
        self.git("checkout", "-qB", "topic")
        (self.repo / "gone.txt").unlink()
        self.commit(head, "After")
        return base, head

    def numbered_rows(self, shown, base, head):
        """Check every numbered line against its file; return the places seen on each side."""
        seen = {"head": set(), "base": set()}
        path = ""
        for row in shown.split("\n"):
            if row.startswith("diff --git "):
                path = row.rsplit(" b/", 1)[1]
            elif re.match(r"#+ (?!diff|delta)\S+#\d+/\d+$", row):
                path = row.split(" ")[1].rsplit("#", 1)[0]
            match = re.fullmatch(r" *(b?)(\d+) ([ +-]?)(.*)", row)
            if match and path:
                side, files = ("base", base) if match[1] else ("head", head)
                self.assertEqual(match[1] == "b", match[3] == "-", row)
                line_text = files[path].split("\n")[int(match[2]) - 1]
                self.assertTrue(line_text == match[4] or len(line_text) > 1000 and line_text.startswith(match[4]), (path, row[:80]))
                self.assertNotIn((path, int(match[2])), seen[side], "a line is numbered once")
                seen[side].add((path, int(match[2])))
        return seen

    def test_line_numbers_match_the_files(self):
        base, head = self.commit_awkward_files()
        inserted = {("a.sql", 1), ("a.sql", 2), ("a.sql", 104), ("a.sql", 303), ("new.txt", 1), ("new.txt", 3), ("long.txt", 2)}
        removed = {("a.sql", 1), ("a.sql", 7), ("a.sql", 23), ("gone.txt", 2), ("gone.txt", 3)}
        note = "note: each line starts with its number at the head."
        for setting in ("false", "true"):
            with self.subTest(suppressBlankEmpty=setting):
                self.git("config", "diff.suppressBlankEmpty", setting)
                setup = self.build("--brief", "A")
                views = {"setup": setup, "reader": self.step("--brief", "A", "--reader"),
                         "path": "".join(self.step(f"--path={path}") for path in ("a.sql", "new.txt", "gone.txt", "long.txt"))}
                stored = json.loads(self.store.read_text(encoding="utf-8"))
                self.assertNotIn(note, json.dumps(stored))
                self.assertNotIn(note, self.build("--json"))
                self.build("--chunk-bytes", "4600")
                views["next"] = ""
                while "(0 remaining)" not in views["next"]:
                    views["next"] += self.step("--next")
                chunks = json.loads(self.store.read_text(encoding="utf-8"))["chunks"]
                self.assertGreater(sum(chunk["path"] == "long.txt" for chunk in chunks), 1)
                views["chunk"] = "".join(self.step(f"--path={c['path']}", "--chunk", c["index"]) for c in chunks)
                for name, shown in views.items():
                    with self.subTest(view=name):
                        self.assertIn(note, shown)
                        seen = self.numbered_rows(shown, base, head)
                        if name == "next":  # a call packed to the bound has no room for numbers
                            self.assertTrue(seen["head"])
                            continue
                        self.assertLessEqual(inserted, seen["head"])
                        self.assertLessEqual(removed, seen["base"])

    def test_numbers_never_change_what_a_call_delivers(self):
        self.commit_awkward_files()
        kinds = set()
        for bound in range(2600, 4600, 160):
            self.build("--chunk-bytes", bound)
            store = json.loads(self.store.read_text(encoding="utf-8"))
            while True:
                left = [c for c in store["chunks"] if not c["consumed"]]
                if not left:
                    break
                shown = self.step("--next")
                self.assertLessEqual(len(shown.encode("utf-8")), bound)
                kinds.add("each line starts" in shown)
                now = json.loads(self.store.read_text(encoding="utf-8"))
                delivered = [c for c, d in zip(now["chunks"], store["chunks"]) if c["consumed"] and not d["consumed"]]
                missing = [c for c in store["chunks"] if not c["consumed"]]
                data = store["context"]["diff"].encode("utf-8")
                self.assertEqual(len(delivered), len(rc.pack_batch(store, "diff", missing, data, False)[1]))
                self.assertEqual(now["context"], store["context"])
                self.assertEqual([{**c, "consumed": 0} for c in now["chunks"]], [{**c, "consumed": 0} for c in store["chunks"]])
                store = now
        self.assertEqual(kinds, {True, False}, "some calls have room for the numbers and some do not")

    def test_setup_without_room_for_numbers_prints_the_same_diff(self):
        numbered = self.build("--brief", "A")
        self.assertIn("\n 47 +    y = x - 5\n", numbered)
        plain = self.build("--brief", "A", "--chunk-bytes", len(numbered.encode()) - 1)
        self.assertIn("\n+    y = x - 5\n", plain)
        self.assertNotIn("each line starts", plain)
        self.assertIn("diff coverage: complete", plain)

    def test_reader_gets_a_large_diff_in_parts(self):
        files = {f"f{k}.py": "".join(f"value_{k}_{n} = {n}\n" for n in range(300)) for k in range(9)}
        self.git("checkout", "-q", "topic")
        self.commit(files, "Grow")
        self.build()
        before = self.store.read_bytes()
        first = self.step("--brief", "B", "--reader")
        note = re.search(r"note: part 1 of (\d+)\. Print the rest in one message with `(.*?)(?: \d+| K)`", first)
        count = int(note[1])
        self.assertGreater(count, 1)
        self.assertIn(f"## {RELEASED}", first)
        self.assertNotIn("git diff", first)
        self.assertTrue(note[2].endswith("--brief B --reader --part"), note[2])
        parts = [first, *(self.step("--brief", "B", "--reader", "--part", k) for k in range(2, count + 1))]
        for part in parts:
            self.assertLessEqual(len(part.encode("utf-8")), 28_000)
            self.assertIn("each line starts with its number", part)
        self.assertNotIn(RELEASED, "".join(parts[1:]))
        seen = self.numbered_rows("".join(parts), {**BASE}, {**head_files(), **files})
        self.assertLessEqual({(path, n) for path in files for n in range(1, 301)}, seen["head"])
        self.assertEqual(self.store.read_bytes(), before)
        self.assertIn("out of range", self.step("--brief", "B", "--reader", "--part", count + 1, code=2))
        # `git diff` prints up to 30,000 characters a call, so smaller parts would cost the reader more calls.
        self.build("--chunk-bytes", "8000")
        self.assertIn("Print the change with `git diff", self.step("--brief", "B", "--reader"))
        self.assertIn("has no parts", self.step("--brief", "B", "--reader", "--part", "2", code=2))
        self.assertIn("--part requires", self.step("--brief", "B", "--part", "2", code=2))

    def test_reviewer_follows_the_brief_of_a_reader_that_failed(self):
        for recorded, absent in (("A", "B"), ("B", "A")):
            with self.subTest(absent=absent):
                self.build()
                reader_brief = self.step("--brief", absent, "--reader")
                first = line("cart.py:b7", "A caller retries.", "The retry prints `{hunks}`.", "Reuse the key.")
                self.record(recorded, first + " | Can it expire?", line("notes.md"), reader=True)
                self.assertEqual(reader_brief, self.step("--brief", absent, "--reader"))
                self.assertIn(f"--brief {absent}", self.step("--candidates", code=1))
                shown = self.step("--brief", absent)
                self.assertIn(f"## Brief {absent}", shown)
                self.assertIn(f"{recorded}1 {first} | doubt: Can it expire?", shown)
                self.assertIn(f"{recorded}2 {line('notes.md')}", shown)
                self.assertIn(f"add only failures that list {recorded} lacks", shown)
                self.assertIn("Take them first: cart.py:47, old.py:1-2.", shown)
                self.assertIn(f"--record {absent} <<'LIST'", shown)
                self.assertIn("## Tighten", self.record(absent, "none | every changed file"))

    def test_first_route_waits_for_the_diff(self):
        self.build("--chunk-bytes", "900")
        self.assertIn("not printed yet", self.record("A", line(), code=1))
        self.assertEqual(self.lists(), {})
        while "(0 remaining)" not in self.step("--next"):
            pass
        self.assertIn(RELEASED, self.record("A", line()))

    def test_brief_shares_the_output_bound(self):
        self.commit({f"big{k}.py": "".join(f"value_{n} = {n}\n" for n in range(60)) for k in range(40)}, "Grow")
        plain = self.build()
        with_brief = self.build("--brief", "A")
        self.assertGreater(len(plain), 26_500)
        self.assertLessEqual(len(with_brief.encode()), 28_000)
        self.assertIn("## Brief A", with_brief)

    def test_uncovered_places_are_named(self):
        self.build()
        reply = self.record("A", line())
        places = re.search(r"have no candidate\. Take them first: (.*)\.\n", reply)[1].split(", ")
        self.assertEqual(places, ["cart.py:47", "notes.md:1", "old.py:1-2"])
        self.build()
        reply = self.record("A", line(), line("cart.py:45-48"), line("notes.md"), line("old.py:2"))
        self.assertIn("Every changed place has a candidate nearby.", reply)

    # --- recording ------------------------------------------------------------

    def test_lines_are_kept_as_written_and_bad_ones_named(self):
        self.build()
        reply = self.record(
            "A", line("cart.py:7", "A caller passes `a | b`", "It fails", "Accept both", "Is it reachable?"),
            "cart.py:7 | too few", code=1)
        self.assertIn("Recorded A1.", reply)
        self.assertIn("got 2", reply)
        self.assertNotIn(RELEASED, reply)
        item = self.lists()["A"]["items"][0]
        self.assertEqual((item["trigger"], item["result"], item["fix"], item["doubt"]),
                         ("A caller passes `a | b`.", "It fails.", "Accept both.", "Is it reachable?"))
        self.assertIn(RELEASED, self.record("A", line("cart.py:47")))
        self.assertEqual([i["id"] for i in self.lists()["A"]["items"]], ["A1", "A2"])
        # A resent line is not a second candidate.
        self.record("A", line("cart.py:47"), line("notes.md"))
        self.assertEqual([i["path"] for i in self.lists()["A"]["items"]], ["cart.py", "cart.py", "notes.md"])

    def test_unchanged_location_is_kept_until_the_answer_names_changed_lines(self):
        self.both((line("docs/guide.md:3", "A reader opens the guide.", "It is stale.", "Update it."), line("cart.py:900"),
                   line("cart.py:7", fix="Fix both.")))
        shown = self.step("--candidates")
        self.assertIn("\nA1 docs/guide.md:3 | ", shown)
        self.assertIn("Needed for: A1, A2.", shown)
        keep = {"keep": "P3 consider bug normal"}
        out = self.finalize({"A1": keep, "A2": keep, "A3": keep}, code=1)
        for name in ("A1", "A2"):
            self.assertIn(f"decisions.{name}: `", out)
        self.assertIn("add `at` with the changed lines", out)
        self.assertNotIn("decisions.A3", out)
        self.assertIn("decisions.A1: `docs/guide.md` is not a changed file", self.finalize({"A1": {**keep, "at": "docs/guide.md"}, "A2": {"drop": "x"}, "A3": keep}, code=1))
        self.finalize({"A1": {**keep, "at": "cart.py:7"}, "A2": {"drop": "x"}, "A3": keep})
        self.assertEqual([item["anchor"]["start_line"] for item in self.payload()], [7, 7])

    def test_a_place_outside_the_change_is_not_moved(self):
        """A line past the end, or an unchanged file with a changed file's name, needs the reviewer's correction."""
        self.commit({"open.txt": "one\ntwo", "..notes": "dots\n"}, "No final newline")
        self.both((line("notes.md:2"), line("notes.md:1-2"), line("notes.md:0"), line("old.py:3"), line("sub/cart.py:7"), line("/elsewhere/cart.py:7"),
                   line("cart.py:b900"), line("open.txt:3"), line("open.txt:2"), line("..notes:1")))
        self.assertEqual([item["placed"] for item in self.lists()["A"]["items"]], [False] * 8 + [True] * 2)
        drop = {f"A{n}": {"drop": "x"} for n in range(2, 11)}
        out = self.finalize({"A1": {"keep": "P3 consider bug normal", "at": "open.txt:3"}, **drop}, code=1)
        self.assertIn("`open.txt:3` is no line range of the file, which has 2 lines", out)

    def test_removed_line_is_anchored_in_the_old_version(self):
        self.git("mv", "notes.md", "renamed.md")
        self.commit({"renamed.md": "changed notes\n"}, "Rename")
        extra = "\n".join(f"added {n}" for n in range(20)) + "\n"
        self.commit({"cart.py": extra + head_files()["cart.py"]}, "Shift the lines")
        self.build()
        self.assertIn("\nb47 -    y = x + 5\n", self.step("--brief", "A", "--reader"))
        reply = self.record("A", line("cart.py:b47"), line("cart.py:3", fix="Two."), line("old.py:b1", fix="Three."))
        self.assertNotIn("cart.py:67", reply, "a candidate on the removed line covers that place")
        shown = self.record("B", "none | the callers")
        self.assertIn("\nA1 cart.py:b47 | ", shown)
        self.assertIn("\nA3 old.py:1 | ", shown)
        keep = {"keep": "P2 consider bug normal"}
        self.finalize({"A1": {**keep, "seen": ["cart.py:b47"], "holds": "x.py:b3"}, "A2": {**keep, "at": "cart.py:b7-b7"}, "A3": keep})
        self.assertEqual([(i["anchor"]["start_line"], i["anchor"]["end_line"], i["anchor"]["side"]) for i in self.payload()],
                         [(47, 47, "LEFT"), (7, 7, "LEFT"), (1, 1, "LEFT")])
        batch = json.loads((self.private / "batch.json").read_text(encoding="utf-8"))
        self.assertEqual([(c["path"], c["line"], c["side"]) for c in batch["comments"]][0], ("cart.py", 47, "LEFT"))

    def test_every_line_of_a_range_on_the_old_side_is_deleted(self):
        quoted = 'we"ird.py'
        self.git("checkout", "-q", "main")
        self.commit({quoted: "one\ntwo\nthree\nfour\nfive\n", "link.py": "one\n"}, "Quoted name")
        self.git("checkout", "-qB", "topic")
        (self.repo / "link.py").unlink()
        (self.repo / "link.py").symlink_to("cart.py")
        self.commit({quoted: "one\nfour\nfive\n", "cart.py": BASE["cart.py"].replace("    y = x + 5\n    z = y\n", "")}, "Delete")
        self.both((line(f"{quoted}:b2-b3"), line(f"{quoted}:b3-b5", fix="Two."), line(f"{quoted}:b1", fix="Three."), line("cart.py:b47-b48", fix="Four."),
                   line("cart.py:b48-b49", fix="Five."), line("cart.py:b49", fix="Six."), line("link.py:b1")))
        self.assertEqual([(item["start"], item["end"]) if item["placed"] else None for item in self.lists()["A"]["items"]],
                         [(2, 3), None, None, (47, 48), None, None, (1, 1)])
        keep, drop = {"keep": "P3 consider bug normal"}, {f"A{n}": {"drop": "x"} for n in range(2, 8)}
        self.assertIn("`cart.py:b49` holds a line that the diff does not delete", self.finalize({"A1": {**keep, "at": "cart.py:b49"}, **drop}, code=1))
        self.finalize({"A1": {**keep, "at": f"{quoted}:b2-b3"}, **drop})
        self.assertEqual(self.payload()[0]["anchor"], {"type": "line", "path": quoted, "start_line": 2, "end_line": 3, "side": "LEFT"})

    def test_a_carriage_return_is_no_line_of_its_own(self):
        for name, text in {"cr.txt": b"a\rb\n", "crlf.txt": b"a\r\nb\r\n", "open.txt": b"a\rb\nc"}.items():
            (self.repo / name).write_bytes(text)
        self.commit({}, "Line endings")
        self.build()
        self.record("A", *(line(place) for place in ("cr.txt:1", "cr.txt:2", "crlf.txt:2", "crlf.txt:3", "open.txt:2", "open.txt:3")))
        self.assertEqual([item["placed"] for item in self.lists()["A"]["items"]], [True, False, True, False, True, False])

    def test_a_carriage_return_keeps_the_numbers_of_deleted_lines(self):
        self.git("checkout", "-q", "main")
        for name, text in {"cr.txt": b"first\r second\nremoved\n", "crlf.txt": b"a\r\nb\r\n"}.items():
            (self.repo / name).write_bytes(text)
        self.commit({}, "Line endings")
        self.git("checkout", "-qB", "topic")
        for name, text in {"cr.txt": b"first\r second\n", "crlf.txt": b"a\r\n"}.items():
            (self.repo / name).write_bytes(text)
        self.commit({}, "Delete")
        self.build()
        shown = subprocess.run([sys.executable, str(CONTEXT), "--from", str(self.store), "--brief", "A", "--reader"], cwd=self.repo,
                               check=True, capture_output=True).stdout
        self.assertIn(b"\n 1  first\r second\nb2 -removed\n", shown)
        self.assertIn(b"\n 1  a\nb2 -b\n", shown)
        self.record("A", *(line(place) for place in ("cr.txt:b2", "cr.txt:b3", "crlf.txt:b2")))
        self.assertEqual([item["placed"] for item in self.lists()["A"]["items"]], [True, False, True])

    def test_the_stored_diff_ignores_the_context_setting(self):
        """Git applies `diff.context` to a diff with function context too, which would split its hunks."""
        body = [f"x{n} = {n}\n" for n in range(40)]
        self.git("checkout", "-q", "main")
        self.commit({"long.py": "".join(body)}, "A long file")
        self.git("checkout", "-qB", "topic")
        self.commit({"long.py": "".join(text for n, text in enumerate(body) if n not in (2, 7, 30))}, "Delete three")
        for extra in ((), ("--chunk-bytes", "500")):
            shown = []
            for setting in ("3", "0", "9"):
                self.git("config", "diff.context", setting)
                self.build(*extra)
                shown.append(json.loads(self.store.read_text(encoding="utf-8"))["context"]["diff"])
            with self.subTest(extra=extra):
                self.assertEqual(shown[0].count("\n@@ "), 2)
                self.assertEqual(shown, shown[:1] * 3)

    def test_a_location_has_one_reading(self):
        """A folder named like git's `a/`, or a file named like a line, never decides what a location means."""
        (self.repo / "a").mkdir()
        self.git("checkout", "-q", "main")
        self.commit({"a/cart.py": BASE["cart.py"], "nested": "x\n", "foo": "x\n", "both": "x\n"}, "Odd names")
        self.git("checkout", "-qB", "topic")
        self.commit({**head_files(), "a/nested": "y\n", "foo:1": "y\n", "both": "y\n", "both:1-2": "y\n"}, "Change")
        wanted = {"cart.py:7": ("cart.py", 7), "a/nested:1": ("a/nested", 1), "nested:1": None, "foo:1": None, "foo:1:1": ("foo:1", 1),
                  "both:1": ("both", 1), "both:1-2": None, "both:1-1": ("both", 1), "both:1-2:1": ("both:1-2", 1), "a/cart.py:7": None,
                  "b/cart.py:7": None, "./cart.py:7": None, f"{self.repo}/cart.py:7": None, "`cart.py:7`": None, "cart.py:L7": None,
                  "cart.py:7,47": None, "cart.py:b7-8": None}
        self.both([line(place, f"Case {n}.") for n, place in enumerate(wanted)])
        items = self.lists()["A"]["items"]
        self.assertEqual({place: (item["path"], item["start"]) if item["placed"] else None for place, item in zip(wanted, items)}, wanted)
        self.assertEqual([item["path"] for item in items if not item["placed"]], [place for place, found in wanted.items() if not found])
        # The answer reads a location as the list did, and no message offers another spelling.
        keep = {"keep": "P3 consider bug normal"}
        out = self.finalize({f"A{n}": {**keep, "at": place} for n, place in enumerate(wanted, 1)}, code=1)
        self.assertEqual(re.findall(r"decisions\.A(\d+): `", out), [str(n) for n, found in enumerate(wanted.values(), 1) if not found])
        self.assertEqual(out.count("add `at` with the changed lines that cause the failure, as `path:start-end`\n"), list(wanted.values()).count(None))
        self.finalize({f"A{n}": {**keep, "at": place if found else "foo:1:1"} for n, (place, found) in enumerate(wanted.items(), 1)})
        self.assertEqual([(item["anchor"]["path"], item["anchor"]["start_line"]) for item in self.payload()],
                         [found or ("foo:1", 1) for found in wanted.values()])

    def test_locations_are_literal_before_row_and_code_formatting(self):
        names = ["|name", " name", "~~~guide", "```guide"]
        self.commit({name: "one\n" for name in ["name", *names]}, "Literal paths")
        self.both([line(f"{name}:1", "A caller passes `a | b`.") for name in names])
        items = self.lists()["A"]["items"]
        self.assertEqual([(i["path"], i["placed"]) for i in items], [(name, True) for name in names])
        keep = {"keep": "P3 consider bug normal"}
        for explicit in (False, True):
            self.finalize({f"A{n}": {**keep, "at": f"{name}:1"} if explicit else keep for n, name in enumerate(names, 1)})
            self.assertEqual([item["anchor"]["path"] for item in self.payload()], names)

        self.both([line("|cart.py:7"), line(" cart.py:7")])
        self.assertEqual([(i["path"], i["placed"]) for i in self.lists()["A"]["items"]], [("|cart.py:7", False), (" cart.py:7", False)])
        out = self.finalize({"A1": keep, "A2": keep}, code=1)
        self.assertEqual(out.count("add `at`"), 2)

    def test_backslash_pairs_before_code_leave_the_pipe_in_its_field(self):
        self.build()
        expected = []
        rows = []
        for count in range(5):
            prefix = "It calls " + "\\" * count
            rows.append(line(trigger=prefix + "`a | b` first.", result="Wrong.", fix="Fix it."))
            if count % 2:
                expected.append((prefix + "`a.", "b` first.", "Wrong.", "Fix it."))
            else:
                expected.append((prefix + "`a | b` first.", "Wrong.", "Fix it.", ""))
        self.record("A", *rows)
        self.assertEqual([(i["trigger"], i["result"], i["fix"], i["doubt"]) for i in self.lists()["A"]["items"]], expected)

    def test_a_row_with_the_fields_of_a_candidate_is_one(self):
        """The file a row names may look like list syntax, and may be changed or not. The row reads the same."""
        rows = [row for name in ("none", "A1") for row in (line(name), line(name, "Again.", "Wrong.", "Fix it.", "Is it?"))]
        for files in ({}, {"none": "a\n", "A1": "b\n"}):
            with self.subTest(changed=bool(files)):
                if files:
                    self.commit(files, "Odd names")
                self.build()
                self.assertIn("got 3", self.record("A", *rows, "none | one | two", code=1))
                items = self.lists()["A"]["items"]
                self.assertEqual([(item["path"], item["fix"], item["doubt"]) for item in items],
                                 [(name, *rest) for name in ("none", "A1") for rest in (("Return `c`.", ""), ("Fix it.", "Is it?"))])
                self.assertEqual({item["placed"] for item in items}, {bool(files)})
                self.record("A", rows[0])
                self.assertIn("## Tighten", self.record("B", "none | the callers"))

    def test_a_delta_reads_the_answer_as_it_read_the_list(self):
        """A file that only the delta changes is no place for a comment, and its name never stands for another file."""
        (self.repo / "a").mkdir()
        self.commit({"none": "a\n", "a/cart.py": "c\n"}, "Odd names")
        old = self.git("rev-parse", "HEAD")
        for name in ("none", "a/cart.py"):
            (self.repo / name).unlink()
        self.commit({"cart.py": "# more\n" + head_files()["cart.py"]}, "Remove them")
        self.build("--prior-head", old, "--base-ref", "main")
        places = ["none", "a/cart.py:1", "a/cart.py", "cart.py:1"]
        section = ("--section", "delta-diff")
        self.step(*section, "--record", "A", "--reader", stdin="\n".join(map(line, places)) + "\n")
        self.step(*section, "--record", "B", "--reader", stdin="none | the callers\n")
        self.assertEqual([(item["path"], item["placed"]) for item in self.lists()["A"]["items"]],
                         [*((place, False) for place in places[:3]), ("cart.py", True)])
        keep, run = {"keep": "P3 consider bug normal"}, {"issues": [], "specs": [], "prior_head": old}
        for answers in ({f"A{n}": keep for n in range(1, 5)}, {f"A{n}": {**keep, "at": place} for n, place in enumerate(places, 1)}):
            out = self.finalize(answers, code=1, run=run)
            self.assertEqual(re.findall(r"decisions\.(A\d): `(.*?)` is not a changed file", out), [("A1", "none"), ("A2", "a/cart.py"), ("A3", "a/cart.py")])
        files = [{"path": path, "state": "reviewed"} for path in ("cart.py", "notes.md", "old.py")]
        record = {"repository": "acme/cart", "requirements": [], "files": files, "check_evidence": [], "verification": {"tasks": [], "outstanding": []}}
        self.finalize({**{f"A{n}": {"drop": "x"} for n in (1, 3)}, "A2": {**keep, "at": "cart.py:1"}, "A4": keep}, run=run, record=record)
        self.assertEqual([(item["anchor"]["path"], item["anchor"]["start_line"]) for item in self.payload()], [("cart.py", 1)] * 2)

    def test_code_in_an_answer_is_published_as_written(self):
        self.both((line(result="It prints `a  b`  and   stops.", fix="Print `x  y`."), line(fix="Two."), line(fix="Three.")))
        self.assertEqual(self.lists()["A"]["items"][0]["result"], "It prints `a  b` and stops.")
        block = "```suggestion\n    if x:\n        return  c\n```"
        keep = {"keep": "P2 consider bug normal"}
        self.finalize({"A1": keep, "A2": {**keep, "fix": f"Return   `a  b\r\nc`\n\n{block}\nThen test\nit"},
                       "A3": {**keep, "fix": f"Return `c`.\n~~~diff\n-  never\n~~~", "result": "It fails:\n```\nnever  ends\n```", "fix_at": "lib/x.py:3"}})
        batch = json.loads((self.private / "batch.json").read_text(encoding="utf-8"))
        first, second, third = (comment["body"] for comment in batch["comments"])
        self.assertIn("**[P2] [consider] Print `x  y`**\n\nA caller passes 1. It prints `a  b` and stops.", first)
        self.assertIn(f"**[P2] [consider] Return `a  b c`**\n\nA caller passes 1. `f0` returns the wrong value. Then test it.\n\n{block}\n", second)
        self.assertIn("**[P2] [consider] Return `c`**\n\nA caller passes 1. It fails: In `lib/x.py`:\n\n```\nnever  ends\n```\n\n~~~diff\n-  never\n~~~\n", third)

    def test_only_code_that_is_clearly_code_is_skipped(self):
        """A claim after a block is checked. A mark that leaves open where code begins has the whole text checked."""
        self.both((line(), line(fix="Two."), line(fix="Three."), line(fix="Four.")))
        keep = {"keep": "P2 consider bug normal"}
        block = "```\n```~\n    keep  me\n```"
        answers = {"A1": {**keep, "result": "It fails:\r\n```\r\nx\r\n```\r\nIt always fails."}, "A2": {**keep, "fix": f"Return `c`.\n{block}"},
                   "A3": {**keep, "fix": "Print `a  b`\n  now."}, "A4": {**keep, "trigger": "A stray ` mark.", "result": "It never ends, unlike `x."}}
        out = self.finalize(answers, code=1)
        self.assertEqual(re.findall(r"decisions\.(A\d): the final text says (.*?);", out), [("A1", "`always`"), ("A4", "`never`")])
        ask = {"question": "Is it meant?", "settled_by": "The author."}
        out = self.finalize({"A1": {**keep, "result": "It fails:\n```\nx\n```\u00a0\nIt always fails."}, "A2": {**ask, "evidence": "- One ` mark.\n- It always fails ` here."},
                             "A3": {**ask, "evidence": "1. One ` mark.\n2. It never fails ` here."}, "A4": {**ask, "evidence": "- A span `it\n  always` here."}}, code=1)
        self.assertEqual(re.findall(r"decisions\.(A\d): the final text says (.*?);", out), [("A1", "`always`"), ("A2", "`always`"), ("A3", "`never`"), ("A4", "`always`")])
        inside = ("`it always` fails.", "``it ` always`` fails.", "It fails:\n```\nalways\n```\nand `never` here.", "It fails:\n~~~~\n~~~\nalways\n~~~~")
        claims = ("It fails `x`always.", "It always`x` fails.", "One ` mark.\n***\nIt always fails ` here.", "One ` mark.\n---\nIt always fails ` here.", "One ` mark.\n\nIt always fails ` here.",
                  "> A `span\n> always` here.", "A span `with\n2. always` here.", "One ` mark\n`always` c", "\\`It always fails\\`.",
                  r"It calls \\`always` here.",
                  "- ```\n  x\n  ```\nIt always fails.\n- ```\n  y\n  ```", "- One\n  ```\n  x\nIt always fails.\n```", "- ~~~\n  x\n  ~~~\nIt always fails.")
        for evidence, words in (*((text, []) for text in inside), *((text, ["`always`"]) for text in claims)):
            with self.subTest(evidence=evidence):
                out = self.finalize({"A1": {**ask, "evidence": evidence}, **dict.fromkeys(("A2", "A3"), {"drop": "x"}), "A4": {"prior": "gone/id"}}, code=1)
                self.assertEqual(re.findall(r"decisions\.A1: the final text says (.*?);", out), words)
        self.finalize({name: {**answer, "holds": "Read cart.py:7."} for name, answer in answers.items()})
        bodies = [comment["body"] for comment in json.loads((self.private / "batch.json").read_text(encoding="utf-8"))["comments"]]
        self.assertIn(f"\n\n{block}\n", bodies[1])
        self.assertIn("**[P2] [consider] Print `a  b` now**", bodies[2])

    def test_a_question_opens_its_code_on_a_new_line(self):
        self.both((line(), line(fix="Two."), line(fix="Three.")))
        ask, block = {"question": "Is it meant?", "evidence": "Nothing says.", "settled_by": "The author."}, "```\nx  y\n```"
        self.finalize({"A1": {**ask, "result": f"{block}\nIt stops."}, "A2": {**ask, "trigger": f"{block}\nA caller runs it."}, "A3": ask})
        shown = [item["markdown"].partition("**Why it matters:** ")[2].partition("\n\n")[0] for item in self.payload()]
        self.assertEqual(shown, [f"Possible failure: A caller passes 1.\n{block}\nIt stops.",
                                 f"Possible failure:\n{block}\nA caller runs it.\n`f0` returns the wrong value.",
                                 "Possible failure: A caller passes 1. `f0` returns the wrong value."])

    def test_no_bytecode_is_written_beside_the_scripts(self):
        """The skill may be part of the checkout under review."""
        copy = self.root / "skill"
        shutil.copytree(SKILL, copy, ignore=shutil.ignore_patterns("__pycache__"))
        environment = {key: value for key, value in os.environ.items() if key not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        for name in ("review_context.py", "render_review.py", "forge_packet.py"):
            subprocess.run([sys.executable, str(copy / "scripts" / name), "--help"], check=True, capture_output=True, env=environment)
        packet = self.root / "packet.json"
        packet.write_text("{}", encoding="utf-8")
        shortcut = ("shortcut", packet, "--review", "1", "--merge-base", "a" * 40, "--supplied-inputs", "no")
        subprocess.run([sys.executable, str(copy / "scripts" / "forge_packet.py"), *map(str, shortcut)], capture_output=True, env=environment)
        self.assertEqual(sorted(path.name for path in (copy / "scripts").iterdir()),
                         ["candidates.py", "forge_packet.py", "render_review.py", "review_context.py"])

    def test_scripts_run_isolated(self):
        self.build()
        result = subprocess.run([sys.executable, "-I", str(CONTEXT), "--from", str(self.store), "--brief", "A"], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_empty_list_says_what_was_searched(self):
        self.build()
        for text in ("", "none"):
            self.record("A", text, code=1)
        self.assertIn(RELEASED, self.record("A", "none | both files and their callers"))
        self.assertIn('`"decisions": {}`', self.record("B", "none | every kind of user"))
        self.finalize({})

    def test_flags_point_at_wording_and_drop_nothing(self):
        wordy = " ".join(["word"] * 60) + "."
        texts = ["It never returns, for any input.", "It no longer adds.", "It skips the check.", wordy]
        self.build()
        self.record("A", *(line(result=text) for text in texts))
        shown = self.record("B", "none | the callers")
        self.assertIn("## Candidates (flagged words in brackets; a question also publishes its trigger and result)\n", shown)
        for number, mark in enumerate(("[never, any] ", "[no longer] ", "[skips] ", ""), 1):
            self.assertIn(f"\nA{number} {mark}cart.py:7 | A caller passes 1. | {texts[number - 1]} | ", shown)
        self.assertNotIn("Flagged:", shown)
        self.assertIn("shorten. Too long: A4.", shown)
        self.assertIsNone(re.search(r"\{[a-z_]+\}", shown))
        holds = {"holds": "No other branch, cart.py:7."}
        self.finalize({f"A{n}": {"keep": "P2 consider bug normal", **(holds if n < 4 else {})} for n in range(1, 5)})
        published = " ".join(item["markdown"] for item in self.payload())
        for text in texts:
            self.assertIn(text, published)

    def test_harmless_wording_is_not_flagged(self):
        texts = ["`any(x)` and `only` are code.", "It fails if any row is empty.", "It does not return at all.", "A read-only file or `x` with --skip-tests fails.",
                 "It prints \"all files were skipped forever\" and stops.", "`forever` and --permanently-off are names, as is run-forever.", "all(rows) is false, and src/any/only.py is stale.", "The key is used to sign it."]
        self.build()
        self.record("A", *(line(result=text) for text in texts))
        shown = self.record("B", "none | the callers")
        for number in range(1, len(texts) + 1):
            self.assertIn(f"\nA{number} cart.py:7 | ", shown)
        self.finalize({f"A{n}": {"keep": "P2 consider bug normal"} for n in range(1, len(texts) + 1)})

    def test_flagged_final_text_needs_holds(self):
        self.both((line(result="It never returns."), line(fix="Always return `c`, for any input."), line(trigger="A caller passes 2.", fix="Two."),
                   line(result="It stays wrong forever.", fix="Three.")))
        proven = {"keep": "P1 must-fix bug normal", "seen": ["cart.py:7"], "trace": "main() calls it."}
        keep = {"keep": "P2 consider bug normal"}
        ask = {"question": "Is it always so?", "evidence": "All callers pass 2, in every case.", "settled_by": "Ask any author."}
        # `seen` and `trace` prove a must-fix finding. They do not answer for its wording.
        out = self.finalize({"A1": proven, "A2": {**keep, "result": "It skips the only check permanently."}, "A3": {**ask, "seen": ["cart.py:7"]}, "A4": {"keep": "P9 bug"}}, code=1)
        for name, words in (("A1", "`never`"), ("A2", "`only`, `permanently`, `skips`"), ("A3", "`all`, `every`"), ("A4", "`forever`")):
            self.assertEqual(out.count(f"decisions.{name}: the final text says {words}; name the case you traced instead, or add `holds`"), 1)
        self.assertIn("decisions.A4: `keep` is a priority", out)
        holds = {"holds": "Looked for a caller that returns, main.py:12 and cart.py:7-9."}
        rest = {"A2": keep, "A4": {**keep, "result": "It stays wrong after a retry."}}
        out = self.finalize({"A1": {**proven, "holds": "I looked."}, "A3": {**ask, "holds": "Read main:py."}, **rest}, code=1)
        for name in ("A1", "A3"):
            self.assertIn(f"decisions.{name}: `holds` names where you looked", out)
        # One that nothing needs is no error, whatever it says and whichever answer it is on.
        self.finalize({"A1": {"drop": "main.py:3 stops it.", "holds": "x"}, "A2": {**keep, "holds": "I looked."}, "A3": {"same_as": "A2", "holds": ""},
                       "A4": {**rest["A4"], "holds": ""}})
        # One `holds` covers the whole answer, and narrowed text needs none.
        self.finalize({"A1": {**proven, **holds}, "A3": {**ask, **holds}, **rest, "A2": {**keep, **holds}}, status="Changes Requested")
        self.assertIn("It never returns.", self.payload()[0]["markdown"])
        self.assertIn("Looked for a caller", (self.private / "decisions.json").read_text(encoding="utf-8"))
        for name in ("composition.json", "payload.json", "record.json", "batch.json", "report.md"):
            text = (self.private / name).read_text(encoding="utf-8")
            self.assertNotIn("Looked for a caller", text)
            self.assertNotIn('"holds"', text)
        # A proven finding still needs its own lines.
        self.assertIn("needs `seen`", self.finalize({"A1": {"keep": "P1 must-fix bug normal", **holds}, "A3": {**ask, **holds}, **rest}, code=1))

    def test_reader_gets_the_diff_in_one_call_when_it_fits(self):
        self.build("--chunk-bytes", "9000")
        shown = self.step("--brief", "B", "--reader")
        self.assertIn("\n 47 +    y = x - 5\n", shown)
        self.assertIn("\nb47 -    y = x + 5\n", shown)
        self.assertIn("note: each line starts with its number at the head.", shown)
        self.assertLess(shown.index("## Reader"), shown.index("## diff"))
        self.assertLess(shown.index("## diff"), shown.index(f"## {RELEASED}"))
        self.assertNotIn("## Large change", shown)
        self.assertNotIn("## diff", self.step("--brief", "A"))
        # Between the two sizes the reader still gets the diff, without numbers.
        numbered = len(shown.encode())
        self.build("--chunk-bytes", str(numbered - 1))
        shown = self.step("--brief", "B", "--reader")
        self.assertIn("\n+    y = x - 5\n", shown)
        self.assertNotIn("each line starts with its number", shown)
        self.assertLess(len(shown.encode()), numbered)
        self.build("--chunk-bytes", "2000")
        before = self.store.read_bytes()
        shown = self.step("--brief", "B", "--reader")
        self.assertNotIn("+    y = x - 5", shown)
        self.assertIn(f"Print the change with `git diff {self.git('rev-parse', 'main')}...{self.git('rev-parse', 'topic')}`", shown)
        self.assertEqual(self.store.read_bytes(), before)

    # --- deciding -------------------------------------------------------------

    def test_answers_become_the_review(self):
        self.both((line(), line("notes.md", "A reader opens the notes.", "They are wrong.", "Restore the notes. Then link them."), line()[:-1] + " now."),
                  (line("old.py:1", fix="Keep `gone`."), line("cart.py:47", fix="Add 5."), line("cart.py:46", fix="Add 6.")))
        out = self.finalize({
            "A1": {"keep": "P1 must-fix bug normal", "seen": ["cart.py:7", "lib/x.py:3-9"], "trace": "main() calls `f0`"},
            "A2": {"keep": "P3 maintainability consider normal", "result": "They are stale.", "at": "notes.md:1", "source": "README."},
            "A3": {"same_as": "A1"},
            "B1": {"keep": "P2 consider compatibility normal", "seen": "old.py:1", "trace": "A plugin imports it."},
            "B2": {"question": "Is 5 subtracted on purpose?", "evidence": "The commit does not say.", "settled_by": "The author."},
            "B3": {"drop": "cart.py:46 is unchanged"}}, status="Changes Requested")
        self.assertIn("status Changes Requested", out)
        items = {item["id"]: item for item in self.payload()}
        self.assertEqual(list(items), ["cart/return-c", "old/keep-gone", "notes/restore-the-notes", "cart/is-5-subtracted-on-purpose"])
        self.assertEqual(items["cart/return-c"]["markdown"],
                         "**[P1] [must-fix] Return `c`**\n\nA caller passes 1. `f0` returns the wrong value.")
        notes = items["notes/restore-the-notes"]
        self.assertIn("A reader opens the notes. They are stale. Then link them. README.", notes["markdown"])
        self.assertEqual(notes["anchor"]["start_line"], 1)
        self.assertEqual(items["old/keep-gone"]["anchor"]["side"], "LEFT")
        self.assertIn("**Why it matters:** Possible failure: A caller passes 1.", items["cart/is-5-subtracted-on-purpose"]["markdown"])
        record = json.loads((self.private / "record.json").read_text(encoding="utf-8"))
        self.assertEqual([(task["id"], task["evidence"]) for task in record["record"]["verification"]["tasks"]],
                         [("cart/return-c", "main() calls `f0`. Lines: cart.py:7, lib/x.py:3-9."),
                          ("old/keep-gone", "A plugin imports it. Lines: old.py:1.")])

    def test_outputs_match_a_composition_written_by_hand(self):
        """Only the input changed: the generated composition alone gives the same record, payload and batch."""
        self.both()
        self.finalize({"A1": {"keep": "P1 must-fix bug normal", "seen": ["cart.py:7"], "trace": "main() calls it."}}, status="Changes Requested")
        names = ("record.json", "payload.json", "batch.json", "report.md")
        built = {name: (self.private / name).read_bytes() for name in names}
        composition = json.loads((self.private / "composition.json").read_text(encoding="utf-8"))
        self.assertEqual(set(composition["findings"][0]), {"id", "title", "priority", "action", "kind", "likelihood", "trigger", "impact", "change", "anchor", "proof"})
        self.assertNotIn("decisions", composition)
        (self.private / "decisions.json").unlink()
        self.assertIn("recorded candidates; answer them", self.script(RENDER, "--store", self.store, self.private, code=1))
        store = json.loads(self.store.read_text(encoding="utf-8"))
        del store["candidates"]
        self.store.write_text(json.dumps(store), encoding="utf-8")
        self.script(RENDER, "--store", self.store, self.private)
        self.assertEqual({name: (self.private / name).read_bytes() for name in names}, built)
        self.script(RENDER, "--check", self.private)

    def test_every_problem_arrives_in_one_reply(self):
        self.both((line(), line(fix="Two."), line(fix="Three."), line(fix="Four."), line(fix="Five."), line(fix="Six."), line(fix="Seven.")))
        out = self.finalize({
            "A1": {"keep": "P1 must-fix bug normal"}, "A2": {"keep": "P2 consider security normal", "trace": "No lines."}, "A3": {"keep": "P9 bug"},
            "A4": {"same_as": "A4"}, "A5": {"prior": "gone/id"}, "A6": {"drop": " "}, "C1": {"drop": "x"}},
            code=1, record={"repository": "acme/cart", "requirements": [], "files": "all-reviewed", "check_evidence": [], "verification": {"tasks": []}})
        self.assertIn("decisions failed with exit 1; later stages did not run:", out)
        for text in ("no answer for A7", "decisions.C1: never recorded", "decisions.A3: `keep` is a priority", "decisions.A4: `same_as` must lead",
                     "decisions.A5: `gone/id` is not in `prior_items`", "decisions.A6: write text in drop", "`outstanding` is required"):
            self.assertIn(text, out)
        for name in ("A1", "A2"):
            self.assertEqual(out.count(f"decisions.{name}: a must-fix, security or compatibility finding needs `seen`"), 1)
        self.assertNotIn("candidate task", out)
        self.assertFalse((self.private / "report.md").exists())
        for status, wanted in (("Approve", 1), ("Approved", 0)):  # a contradiction may only repeat the missing proof
            out = self.finalize({f"A{n}": {"keep": "P1 must-fix bug normal"} for n in range(1, 8)}, code=1, status=status)
            self.assertEqual(out.count("status-consistency"), wanted)
        # The repair is made in place.
        fixed = json.loads((self.private / "decisions.json").read_text(encoding="utf-8"))
        fixed["decisions"] = {f"A{n}": {"drop": "Not a fault."} for n in range(1, 8)}
        fixed["record"]["verification"]["outstanding"] = []
        (self.private / "decisions.json").write_text(json.dumps(fixed), encoding="utf-8")
        self.finalize({}, again=True)

    def test_admission_follows_the_answer(self):
        """The rating rules reach a recorded candidate, and every private reason stays out of what is published."""
        self.both((line(), line(fix="Two."), line(fix="Three."), line(fix="Four.")))
        proof = {"seen": ["cart.py:7"], "trace": "main() calls it."}
        rest = {f"A{n}": {"drop": "cart.py:7 guards it."} for n in range(2, 5)}
        for answer, wanted in (
            ({"keep": "P2 consider bug"}, "`keep` is a priority, an action, a kind and a likelihood"),
            ({"keep": "P3 must-fix bug rare", **proof}, "priority-action"),
            ({"keep": "P2 consider bug contrived"}, "a `contrived` finding must have priority"),
            ({"keep": "P1 must-fix bug contrived", **proof}, "requires `kind` set to `security` or `harm`"),
            ({"keep": "P1 must-fix bug contrived", "harm": "formatting", **proof}, "`harm` must be one of"),
            ({"keep": "P2 must-fix requirement normal", "source": "Issue #1.", **proof}, "must set `requirement_source`"),
            ({"question": "Is it?", "evidence": "x", "settled_by": "y", "harm": "corruption"}, "`question` takes no harm"),
            ({"left_out": " "}, "write text in left_out"),
            ({"left_out": "Harmless.", "drop": "x"}, "give exactly one of"),
        ):
            with self.subTest(answer=answer):
                out = self.finalize({"A1": answer, **rest}, code=1, status="Changes Requested")
                self.assertIn("decisions.A1: ", out)
                self.assertIn(wanted, out)
        reason = "Contrived. Only a hand-edited cache reaches it."
        self.finalize({"A1": {"keep": "P1 must-fix bug contrived", "harm": "corruption", **proof}, "A2": {"left_out": reason},
                       "A3": {"keep": "P2 must-fix requirement rare", "source": "Issue #1.", "requirement_source": "issue", **proof},
                       "A4": {"keep": "P3 consider bug rare"}}, status="Changes Requested")
        self.assertEqual([item["priority"] for item in self.payload()], ["P1", "P2", "P3"])
        self.assertIn(reason, (self.private / "decisions.json").read_text(encoding="utf-8"))
        for name in ("payload.json", "batch.json", "record.json", "report.md"):
            self.assertNotRegex((self.private / name).read_text(encoding="utf-8"), r'hand-edited cache|"(likelihood|harm|requirement_source)"')

    def test_skill_example_answers_are_accepted(self):
        """The input SKILL.md shows is one the finalizer takes, once its placeholders name real lines."""
        example = json.loads((RENDER.parent.parent / "SKILL.md").read_text(encoding="utf-8").split("<<'JSON'\n", 1)[1].split("\nJSON", 1)[0])
        answers = json.loads(json.dumps(example["decisions"]).replace("path:start-end", "cart.py:7-8").replace("path:line", "cart.py:7"))
        self.both((line(), line(fix="Two."), line(fix="Three.")), (line(), line(fix="Five."), line(fix="Six.")))
        self.finalize(answers, status="Changes Requested")
        self.assertEqual([(item["priority"], item["action"]) for item in self.payload() if item["type"] == "finding"], [("P1", "must-fix"), ("P3", "consider")])

    def test_question_text_that_opens_with_a_fence_stays_a_block(self):
        self.both()
        for fence in ("~~~", "```"):
            block = f"{fence}\nIt always fails.\n{fence}"
            self.finalize({"A1": {"question": "Is it meant?", "evidence": f"{block}\nThe log shows this.", "settled_by": f"{block}\nThe author."}},
                          status="Needs Information")
            markdown = self.payload()[0]["markdown"]
            self.assertIn(f"**Evidence:**\n{block}\nThe log shows this.\n\n**Why it matters:** Possible failure:", markdown)
            self.assertIn(f".**\n{block}\nThe author.", markdown)

    def test_unusable_repair_site_is_named(self):
        self.both((line(), line(fix="Two."), line(fix="Three.")))
        keep = {"keep": "P2 consider bug normal"}
        out = self.finalize({"A1": {**keep, "fix_at": "cart.py:7\nlib/x.py:3"}, "A2": {**keep, "fix_at": "cart.py:b7"}, "A3": {"keep": "P9 bug"}}, code=1)
        for name in ("A1", "A2"):
            self.assertIn(f"decisions.{name}: `fix_at` is one place at the head", out)
        self.assertIn("decisions.A3: `keep` is a priority", out)

    def test_stage_problems_name_the_candidate(self):
        self.both()
        out = self.finalize({"A1": {"keep": "P2 consider typo normal"}}, code=1)
        self.assertIn("decisions.A1: priority-action: `kind` must be one of", out)
        out = self.finalize({"A1": {"drop": "x"}}, code=1, findings=[{"id": "a/b"}])
        self.assertIn("findings: these come from the recorded candidates", out)

    def test_seen_without_a_line_is_named(self):
        self.both()
        answer = {"keep": "P1 must-fix bug normal", "trace": "main() calls it."}
        out = self.finalize({"A1": {**answer, "seen": ["cart.py:7", "cart.py", "lib/x.py", "notes.md:"]}}, code=1, status="Changes Requested")
        self.assertIn("decisions.A1: `seen` needs a line for `cart.py`, `lib/x.py`, `notes.md:`; write each entry as `path:line`", out)
        self.assertNotIn("candidate task", out)
        self.assertIn("`seen` needs a line for `cart.py`;", self.finalize({"A1": {**answer, "seen": "cart.py"}}, code=1))
        self.assertIn("`seen` lists the lines you opened", self.finalize({"A1": {**answer, "seen": [7]}}, code=1))

    def issues(self, *entries, code=0, repository="acme/cart"):
        record = {"repository": repository, "requirements": [], "files": "all-reviewed", "check_evidence": [],
                  "verification": {"tasks": [], "outstanding": []}}
        out = self.finalize({"A1": {"drop": "x"}}, code=code, run={"issues": list(entries), "specs": []}, record=record)
        if code:
            return out
        saved = json.loads((self.private / "record.json").read_text(encoding="utf-8"))
        self.assertIn(f" issues={','.join(saved['run']['issues']) or 'none'} ", saved["summary"]["trailer"])
        return saved["run"]["issues"]

    def test_issue_addresses_become_coordinates(self):
        self.both()
        self.assertEqual(self.issues("https://github.com/acme/cart/issues/12", "http://www.github.com/other/lib.js/pull/3/files#r1", "#7", " acme/cart#7 ",
                                     "https://github.com/acme/cart/issues/12#issuecomment-5", "x/y#1"),
                         ["acme/cart#12", "acme/cart#7", "other/lib.js#3", "x/y#1"])
        self.assertEqual(self.issues(), [])

    def test_other_trackers_are_named(self):
        self.both()
        others = ["CART-42", "https://tracker.example/browse/CART-42", "https://github.com/acme/cart/discussions/4",
                  "https://github.com.example/acme/cart/issues/9", "12"]
        out = self.issues("#7", *others, code=1)
        for entry in others:
            self.assertEqual(out.count(f"run.issues: trailer-grammar: `{entry}` is not a GitHub issue or pull request; leave it out of `issues` "
                                       "and mention it in `summary.issue_fit`"), 1)
        self.assertEqual(out.count("run.issues"), len(others))
        # An address with a login or token is refused without repeating either.
        for entry in ("https://dummy@github.com/acme/cart/issues/9", "https://us/er:dummy@github.com/acme/cart/issues/9",
                      "https://tracker.example/T-1?token=dummy", "https://tracker.example/T-1#dummy", "//tracker.example/T-1?token=dummy",
                      "//us:dummy@tracker.example/T-1", "dummy@tracker.example:acme/cart", "dummy@tracker.example:acme/cart#7",
                      "tracker.example/T-1?token=dummy", "tracker.example/T-1#dummy"):
            with self.subTest(entry=entry):
                out = self.issues("#7", entry, code=1)
                self.assertIn("is not a GitHub issue or pull request", out)
                self.assertNotIn("dummy", out)
        self.assertIn("run.issues: trailer-grammar: entry 2 is not a GitHub issue", out)
        out = self.issues("#7", "acme/cart#8", code=1, repository=str(self.repo))
        self.assertIn("`#7` does not say which repository; write `owner/repo#7`", out)
        self.assertEqual(out.count("run.issues"), 1)
        out = self.issues(7, "CART-42", "#8", None, code=1)
        for text in ("entry 1 is not text; write `owner/repo#number`", "`CART-42` is not a GitHub issue", "entry 4 is not text"):
            self.assertIn(text, out)
        self.assertEqual(out.count("run.issues"), 3)
        out = self.finalize({"A1": {"drop": "x"}}, code=1, run={"issues": "#7", "specs": []})
        self.assertIn("must be a list of `owner/repo#number`", out)
        # The packet has its own issues, and comparing them must not repeat the address.
        packet = self.root / "packet.json"
        packet.write_text(fp.packet_text(fp.normalize([("root", forge_fixtures.sample_root())])), encoding="utf-8")
        for value in ("https://tracker.example/T-1?token=dummy", {"dummy": 1}):
            out = self.finalize({"A1": {"drop": "x"}}, "--packet", packet, code=1, run={"issues": value, "specs": []})
            self.assertIn("must be a list of `owner/repo#number`", out)
            self.assertNotIn("dummy", out)

    def test_issue_numbers_follow_the_repository_name_rules(self):
        """A short number is completed only from a name the context builder or the accounting check accepts."""
        def name(record=None, stored=None, url=None):
            return rr.known_repository({"repository": record}, {"repository_url": url}, {"context": {"repository": stored}})

        self.assertEqual(name(stored="@acme/cart"), ("@acme/cart", None))
        self.assertEqual(name(record="My%20Team/cart")[0], "My%20Team/cart")
        self.assertEqual(name(record="acme/other", stored="acme/cart")[0], "acme/cart")
        self.assertEqual(name(stored="acme/cart", url="https://git.example:8443/group/sub/lib.git"), ("sub/lib", "git.example:8443"))
        self.assertEqual(name(url="https://dummy@git.example:443/acme/cart"), ("acme/cart", "git.example"))
        self.assertEqual(rr.web_host("https://[2001:DB8::1]:8443/acme/cart"), "[2001:db8::1]:8443")
        for host, link, wanted in (("git.example:8443", "https://git.example:8443/acme/cart/issues/7", ["acme/cart#7"]),
                                   ("git.example", "https://GIT.example:443/acme/cart/pull/7", ["acme/cart#7"]),
                                   ("git.example:8443", "https://git.example/acme/cart/issues/7", []),
                                   ("git.example", "https://git.example:8443/acme/cart/issues/7", []),
                                   ("[2001:db8::1]:8443", "https://[2001:db8::1]:8443/acme/cart/issues/7", ["acme/cart#7"]),
                                   ("[2001:db8::1]:8443", "https://[2001:db8::1:8443]/acme/cart/issues/7", []),
                                   (None, "https://github.com?next=/cc/dd/issues/5", []),
                                   (None, "https://github.com#/ee/ff/issues/6", []),
                                   (None, "https://github.com/acme/cart/issues/7?next=/cc/dd/issues/5", ["acme/cart#7"]),
                                   (None, "https://git.example:port/acme/cart/issues/7", [])):
            with self.subTest(host=host, link=link):
                report, run = rr.Report(), {"issues": [link]}
                rr.normalize_issues(report, run, "acme/cart", host)
                self.assertEqual((run["issues"], len(report.lines)), (wanted, 0 if wanted else 1))
        for value in ("dummy@example.invalid/cart", "example.invalid:2222/cart", "user%3Adummy/cart", "file:/cart", "/srv/cart", "/cart", "cart", None):
            with self.subTest(value=value):
                self.assertEqual(name(record=value), (None, None))
                self.assertEqual(name(stored=value), (None, None))
        self.assertEqual(name(url="https://example.invalid/dummy@host/cart"), (None, None))
        self.git("remote", "add", "origin", "https://dummy:dummy@git.example/acme/cart.git/")
        self.both()
        self.assertEqual(json.loads(self.store.read_text(encoding="utf-8"))["context"]["repository"], "acme/cart")
        self.assertEqual(self.issues("#7", repository=str(self.repo)), ["acme/cart#7"])

    def test_both_lists_are_required(self):
        self.build()
        self.assertIn("list A is not recorded", self.finalize({}, code=1))
        self.record("A", line(), reader=True)
        self.assertIn("list B is not recorded", self.finalize({"A1": {"drop": "x"}}, code=1))

    def test_late_candidate_needs_an_answer(self):
        self.both()
        self.assertIn("Recorded B1. Answer every candidate", self.record("B", line("notes.md")))
        self.assertIn("no answer for B1", self.finalize({"A1": {"drop": "x"}}, code=1))

    # --- follow-ups -----------------------------------------------------------

    def test_prior_item_keeps_its_id(self):
        self.both()
        self.finalize({"A1": {"keep": "P1 must-fix bug normal", "seen": ["cart.py:7"], "trace": "main() calls it."}}, status="Changes Requested")
        prior, old = self.private / "record.json", self.git("rev-parse", "HEAD")
        self.commit({"notes.md": "more notes\n"}, "Follow up")
        self.build("--prior-head", old, "--base-ref", "main")
        files = [{"path": path, "state": "reviewed"} for path in ("cart.py", "notes.md", "old.py")]
        section = ("--section", "delta-diff")
        shown = self.step(*section, "--brief", "A")
        self.assertIn("--section delta-diff --record A", shown)
        reply = self.step(*section, "--record", "A", stdin=line())
        self.assertIn("Take them first: notes.md:1.", reply)
        self.step(*section, "--record", "B", stdin=line(trigger="Another caller passes 2.") + "\n")
        open_item = {"id": "cart/return-c", "classification": "still-open", "action": "must-fix", "note": "Still returns b."}
        changes = dict(status="Changes Requested", prior_items=[open_item], run={"issues": [], "specs": [], "prior_head": old},
                       record={"repository": "acme/cart", "requirements": [], "files": files, "check_evidence": [],
                               "verification": {"tasks": [], "outstanding": []}})
        proof = {"seen": ["cart.py:7"], "trace": "main() still calls it."}
        out = self.finalize({"A1": {"prior": "cart/return-c"}, "B1": {"drop": "x"}}, "--prior-record", prior, code=1, **changes)
        self.assertIn("renders it again under its id", out)
        self.finalize({"A1": {"keep": "P1 must-fix bug normal", "id": "cart/return-c", **proof}, "B1": {"keep": "P2 consider bug normal"}},
                      "--prior-record", prior, **changes)
        self.assertEqual([item["id"] for item in self.payload()], ["cart/return-c", "cart/return-c-2"])
        self.finalize({"A1": {"keep": "P1 must-fix bug normal", "id": "cart/return-c", **proof}, "B1": {"left_out": "Old wording. Outside re-review scope."}},
                      "--prior-record", prior, **changes)
        self.assertEqual([item["id"] for item in self.payload()], ["cart/return-c"])
        changes["run"]["prior_head"] = self.git("rev-parse", "main")
        out = self.finalize({"A1": {"drop": "x"}, "B1": {"drop": "x"}}, "--prior-record", prior, code=1, **changes)
        self.assertIn("the store was built for prior head", out)

    def test_recovery_commands_keep_the_section(self):
        old = self.git("rev-parse", "HEAD")
        self.commit({"notes.md": "changed notes\nmore\n"}, "Follow up")
        delta, full = ("--section", "delta-diff"), ()
        for section, prior in ((delta, old), (full, None)):
            for recorded, absent in (("A", "B"), ("B", "A")):
                with self.subTest(section=section, absent=absent):
                    self.build("--prior-head", old, "--base-ref", "main", "--chunk-bytes", "900")
                    while "(0 remaining)" not in self.step(*(section or delta), "--next"):  # the other section stays unread
                        pass
                    self.step(*section, "--record", recorded, "--reader", stdin=line("notes.md:2") + "\n")
                    flag = " --section delta-diff" if section else ""
                    run = {"issues": [], "specs": [], **({"prior_head": prior} if prior else {})}
                    shown = self.step(*section, "--candidates", code=1)
                    self.assertIn(f"--from {self.store}{flag} --brief {absent}\n", shown)
                    out = self.finalize({"A1": {"drop": "x"}, "C1": {"drop": "x"}}, code=1, run=run, findings=[{"id": "a/b"}])
                    self.assertIn(f"`review_context.py --from <store>{flag} --brief {absent}`", out)
                    self.assertEqual(out.count(f"`review_context.py --from <store>{flag} --record B`"), 2 if recorded == "A" else 3)
                    if section:
                        command = shlex.split(shown.partition("run this script with ")[2])
                        record = shlex.split(re.search(r"^python3 (.*) <<'LIST'$", self.script(CONTEXT, *command), re.MULTILINE)[1])
                        self.assertIn("## Tighten", self.script(*record, stdin="none | the callers\n"))
                    else:
                        self.assertNotIn("--section", shown + out)
                        self.assertIn("read them with --next and finish", self.step("--record", absent, stdin="none | x", code=1))
        self.build("--prior-head", old, "--base-ref", "main", "--chunk-bytes", "900")
        self.assertIn("read them with --next --section delta-diff and finish", self.step(*delta, "--record", "A", stdin="none | x", code=1))
        self.assertIn("--section delta-diff --brief A`", self.finalize({}, code=1, run={"issues": [], "specs": [], "prior_head": old}))

    def test_a_delta_numbers_deleted_lines_at_the_prior_head(self):
        self.commit({"old.py": "# new\n" + BASE["old.py"]}, "Keep the file for now")
        old = self.git("rev-parse", "HEAD")
        (self.repo / "old.py").unlink()
        self.commit({"cart.py": head_files()["cart.py"].replace("y = x + 1", "y = x")}, "Follow up")
        self.build("--prior-head", old, "--base-ref", "main")
        section = ("--section", "delta-diff")
        rows = [line(place) for place in ("cart.py:b11", "old.py:b2", "old.py:2", "old.py", "cart.py:11")]
        self.step(*section, "--record", "A", "--reader", stdin="\n".join(rows) + "\n")
        self.step(*section, "--record", "B", "--reader", stdin="none | the callers\n")
        self.assertEqual([item["placed"] for item in self.lists()["A"]["items"]], [False, False, False, True, True])
        run = {"issues": [], "specs": [], "prior_head": old}
        keep, places = {"keep": "P3 consider bug normal"}, ("cart.py:b11", "old.py:b2", "old.py:2", "old.py", "cart.py:11")
        for answers in ({f"A{n}": keep for n in range(1, 6)}, {f"A{n}": {**keep, "at": place} for n, place in enumerate(places, 1)}):
            out = self.finalize(answers, code=1, run=run)
            for number, place in enumerate(places[:3], 1):
                self.assertIn(f"decisions.A{number}: `{place}` is a deleted line, which a delta counts from the prior head; use a line at the head "
                              "or the path alone; add `at`", out)

    def test_build_with_prior_head_leaves_the_scope_to_the_reviewer(self):
        out = self.script(CONTEXT, "--base", "main", "--head", "topic", "--store", self.root / "s.json", "--brief", "A", "--prior-head", "main", code=2)
        self.assertIn("choose the scope first", out)


if __name__ == "__main__":
    unittest.main()
