#!/usr/bin/env python3
"""Check that Git display settings cannot hide a change from review_context.py.

Usage: python3 tests/review-code/test_raw_diff.py
Inputs: disposable local repositories, with no network access.
Exit 0: checks pass; 1: assertion failure; 2: a subprocess cannot run.
"""
from __future__ import annotations

import codecs
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "review-code" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import render_review as rr
import review_context as rc

BINARY = b"\x89PNG\0\1\2"


class RawDiff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        self.root.mkdir()
        self.store = Path(temp.name) / "store.json"
        self.ran = Path(temp.name) / "helper-ran"
        self.env = dict(os.environ)
        self.prefix = []
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.root, env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, **files):
        """Commit files named with `__` for a dot; None deletes."""
        for name, content in files.items():
            path = self.root / name.replace("__", ".")
            if content is None:
                path.unlink()
            else:
                path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        self.git("add", "-A")
        self.git("commit", "-qm", "change")
        return self.git("rev-parse", "HEAD")

    def helper(self, output=""):
        """A display helper that records its run and prints `output` instead of the change."""
        script = self.ran.with_name("helper")
        script.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(self.ran))}\n{output}\n", encoding="utf-8")
        script.chmod(0o755)
        return shlex.quote(str(script))

    def run_script(self, *args):
        result = subprocess.run([*self.prefix, sys.executable, str(SCRIPTS / "review_context.py"), *args], cwd=self.root, env=self.env,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.ran.exists(), "a display helper ran")
        return result.stdout

    def context(self, base, head, *args):
        return json.loads(self.run_script("--merge-base", base, "--head", head, "--json", *args))

    def stored(self, base, head, *args):
        output = self.run_script("--base", base, "--head", head, "--store", str(self.store), *args)
        return output, json.loads(self.store.read_text(encoding="utf-8"))

    def counts(self, context):
        return {row["path"]: (row["insertions"], row["deletions"]) for row in context["manifest"]}

    def all_reviewed(self, store):
        for chunk in store["chunks"]:
            chunk["consumed"] = True
        report, composition = rr.Report(), {"run": {}, "record": {"files": "all-reviewed"}}
        rr.expand_compact(report, composition, store, None, None)
        return report, composition["record"]["files"]

    def test_textconv_cannot_hide_reordered_lines(self):
        self.git("config", "diff.sorted.textconv", self.helper('sort "$1"'))
        base = self.commit(steps__txt="lint\ncompile\ntest\n", __gitattributes="steps.txt diff=sorted\n")
        head = self.commit(steps__txt="lint\ntest\ncompile\n")
        self.assertEqual(self.git("diff", base, head), "", "the fixture does not hide the change")
        self.ran.unlink()
        context = self.context(base, head, "--prior-head", base)
        for shown in (context, context["delta"]):
            self.assertIn("\n lint\n-compile\n test\n+compile\n", shown["diff"])
            self.assertEqual(self.counts(shown), {"steps.txt": ("1", "1")})

    def test_external_diff_helpers_never_run(self):
        base = self.commit(run__py="a = 1\n", __gitattributes="*.py diff=python\n")
        head = self.commit(run__py="a = 2\n")
        helper = self.helper()
        settings = {"diff.external": ("config", "diff.external", helper), "driver": ("config", "diff.python.command", helper)}
        for name in (*settings, "GIT_EXTERNAL_DIFF"):
            with self.subTest(name):
                if name in settings:
                    self.git(*settings[name])
                else:
                    self.env["GIT_EXTERNAL_DIFF"] = helper
                self.assertEqual(self.git("diff", base, head), "", "the fixture does not hide the change")
                self.ran.unlink()
                self.assertIn("-a = 1\n+a = 2\n", self.context(base, head)["diff"])
                output, _ = self.stored(base, head)
                self.assertIn("+a = 2\n", output)
                if name in settings:
                    self.git("config", "--unset", settings[name][1])

    def test_text_behind_a_binary_attribute_is_shown(self):
        body = "".join(f"line_{n} = {n}\n" for n in range(1, 9))
        base = self.commit(kept__py=body, old__py=body + "moved = True\n", gone__py="gone = 1\n", logo__png=BINARY,
                           __gitattributes="*.py -diff\n")
        self.git("mv", "old.py", "new.py")
        head = self.commit(kept__py=body.replace("line_4 = 4\n", "line_4 = 0\nextra = 1\n"), gone__py=None, added__py="added = 1\n",
                           new__py=body + "moved = False\n", logo__png=BINARY + b"\3")
        self.assertNotIn("extra", self.git("diff", base, head), "the fixture does not hide the change")
        context = self.context(base, head, "--prior-head", base)
        for shown in (context, context["delta"]):
            self.assertEqual(self.counts(shown), {"added.py": ("1", "0"), "gone.py": ("0", "1"), "kept.py": ("2", "1"),
                                                  "new.py": ("1", "1"), "logo.png": ("-", "-")})
            for text in ("-line_4 = 4\n+line_4 = 0\n+extra = 1\n", "rename from old.py\nrename to new.py\n",
                         "-moved = True\n+moved = False\n", "-gone = 1\n", "+added = 1\n",
                         "Binary files a/logo.png and b/logo.png differ\n"):
                self.assertIn(text, shown["diff"])
            self.assertEqual(shown["diff"].count("Binary files"), 1)
            self.assertNotIn("PNG", shown["diff"])
            self.assertFalse([note for note in shown["notes"] if rc.HIDDEN_NOTE.match(note)])
        self.assertIn({"path": "kept.py", "start": 1, "end": 7 + 1, "side": "head"}, context["ranges"])
        output, store = self.stored(base, head)
        self.assertRegex(output, r"(?m)^ *5 \+extra = 1$")
        self.assertRegex(output, r"(?m)^ *b4 -line_4 = 4$")
        report, files = self.all_reviewed(store)
        self.assertEqual(report.lines, [])
        self.assertEqual(len(files), 5)

    def test_files_below_a_directory_named_like_the_old_file_stay_apart(self):
        base = self.commit(tool="run = 1\n", __gitattributes="* -diff\n")
        (self.root / "tool").unlink()
        (self.root / "tool").mkdir()
        for name in ("a", "b"):
            (self.root / "tool" / name).write_text(f"{name} = 1\n", encoding="utf-8")
        context = self.context(base, self.commit())
        self.assertEqual([block["path"] for block in rc.split_blocks(context["diff"])], ["tool", "tool/a", "tool/b"])
        self.assertEqual(context["diff"].count("+a = 1\n"), 1)

    def test_text_without_a_patch_leaves_a_visible_gap(self):
        base = self.commit(big__lock="".join(f"old {n}\n" for n in range(4000)), mixed=BINARY, run__py="def run():\n    return 1\n",
                           __gitattributes="*.lock -diff\n")
        head = self.commit(big__lock="".join(f"new {n}\n" for n in range(4000)), mixed="now = 'text'\n", run__py="def run():\n    return 2\n")
        output, store = self.stored(base, head)
        context = store["context"]
        self.assertNotIn("PNG", context["diff"])
        self.assertNotIn(rc.PLAIN_CONTEXT_NOTE, context["notes"], "a patch left out must not cost the other files their context")
        self.assertEqual(self.counts(context)["big.lock"], ("-", "-"))
        notes = {rc.note_path(note): note for note in context["notes"] if rc.HIDDEN_NOTE.match(note)}
        self.assertEqual(set(notes), {"big.lock", "mixed"})
        for path, text in {"big.lock": "\n+new 3999\n", "mixed": "now = 'text'\n"}.items():
            self.assertIn(notes[path], output)
            command = re.search(r"`(git .*?)`", notes[path])[1]
            shown = subprocess.run(command, shell=True, cwd=self.root, env=self.env, capture_output=True, text=True, encoding="utf-8")
            self.assertIn(text, shown.stdout)
        report, files = self.all_reviewed(store)
        self.assertEqual(files, "all-reviewed")
        self.assertRegex("".join(report.lines), r"record\.files: .*\b(big\.lock, mixed|mixed, big\.lock)\b")
        self.store.unlink()
        self.stored(base, head, "--chunk-bytes", "1500")
        delivered = self.run_script("--from", str(self.store), "--next")
        self.assertIn(notes["mixed"], delivered + self.run_script("--from", str(self.store), "--next"))
        self.assertIn("+new 3999\n", self.context(base, head)["diff"], "an unbounded build has room for every patch")

    def test_utf_16_text_leaves_a_note_with_a_command_that_decodes_it(self):
        old, new = "select 'caf\xe9';\nselect 1;\n", "select 'caf\xe9';\nselect 2;\n"
        big_endian = codecs.BOM_UTF16_BE + "added\n".encode("utf-16-be")
        base = self.commit(both__sql=old.encode("utf-16"), converted__sql=old.encode("utf-16"), logo__png=BINARY)
        head = self.commit(both__sql=new.encode("utf-16"), converted__sql=new, added__sql=big_endian, logo__png=BINARY + b"\3")
        output, store = self.stored(base, head)
        self.assertNotIn("\0", output)
        for shown in (store["context"], self.context(base, head, "--prior-head", base)["delta"]):
            notes = {rc.note_path(note): note for note in shown["notes"] if rc.HIDDEN_NOTE.match(note)}
            self.assertEqual(set(notes), {"both.sql", "converted.sql", "added.sql"})
            for path, expected in {"both.sql": "\n select 'caf\xe9';\n-select 1;\n+select 2;\n",
                                   "converted.sql": "\n select 'caf\xe9';\n-select 1;\n+select 2;\n", "added.sql": "added\n"}.items():
                command = re.search(r"`(.*?)`", notes[path])[1]
                text = subprocess.run(["bash", "-c", command], cwd=self.root, env=self.env, capture_output=True).stdout.decode("utf-8")
                self.assertTrue(text.endswith(expected), text)
        report, files = self.all_reviewed(store)
        self.assertEqual(files, "all-reviewed")
        self.assertIn("both.sql", "".join(report.lines))

    def test_hidden_paths_longer_than_one_command_are_all_shown(self):
        """Uses tree entries without working files, because no file system accepts names this long everywhere."""
        (self.root / ".gitattributes").write_text("* -diff\n", encoding="utf-8")
        folder = "/".join(["d" * 200] * 14)
        body = "".join(f"line {n}\n" for n in range(20))
        blobs = []
        for text in (body, body + "changed\n"):
            (self.root / "blob").write_text(text, encoding="utf-8")
            blobs.append(self.git("hash-object", "-w", "blob"))
        commits = []
        for blob, moved in zip(blobs, ("old", "new")):
            names = [f"{folder}/{n:02}" for n in range(60)] + [f"{moved}/{folder}"]
            index = "".join(f"100644 {blob}\t{name}\n" for name in names)
            self.git("read-tree", "--empty")
            subprocess.run(["git", "update-index", "--index-info"], cwd=self.root, env=self.env, input=index, text=True, check=True)
            commits.append(self.git("commit-tree", "-m", "change", *(["-p", commits[0]] if commits else []), self.git("write-tree")))
        # A small stack makes Linux accept only 128 KiB of arguments. macOS always accepts 1 MiB.
        self.prefix = ["sh", "-c", 'ulimit -s 512 && exec "$@"', "sh"]
        context = json.loads(self.run_script("--merge-base", commits[0], "--head", commits[1], "--json"))
        self.assertEqual(set(self.counts(context).values()), {("1", "0")})
        self.assertEqual(context["diff"].count("\n+changed\n"), 61)
        self.assertIn(f"rename from old/{folder}\nrename to new/{folder}\n", context["diff"])

    def test_ignored_submodule_is_listed(self):
        modules = '[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = all\n'
        self.commit(__gitmodules=modules)
        commits = []
        for digit in "12":
            self.git("update-index", "--add", "--cacheinfo", f"160000,{digit * 40},sub")
            self.git("commit", "-qm", "bump")
            commits.append(self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("diff", *commits), "", "the fixture does not hide the change")
        context = self.context(*commits)
        self.assertEqual(self.counts(context), {"sub": ("1", "1")})
        self.assertIn(f"+Subproject commit {'2' * 40}\n", context["diff"])

    def test_display_settings_change_nothing(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "note").write_text("note\n", encoding="utf-8")
        self.commit(run__py="a = 1\n", mixed=BINARY, late=b"x" * 9000 + b"\0", __gitattributes="*.py -diff\nlate binary\n")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        self.git("commit", "-qm", "add submodule")
        base = self.git("rev-parse", "HEAD")
        for name, content in {"run.py": b"a = 2\n", "mixed": b"text\n", "late": b"y" * 9000 + b"\0"}.items():
            (self.root / name).write_bytes(content)
        self.git("add", "run.py", "mixed", "late")
        self.git("update-index", "--cacheinfo", f"160000,{'2' * 40},sub")
        self.git("commit", "-qm", "change")
        head = self.git("rev-parse", "HEAD")
        expected = self.context(base, head)
        self.assertEqual([block["path"] for block in rc.split_blocks(expected["diff"])], ["late", "mixed", "run.py", "sub"])
        self.assertIn("+a = 2\n", expected["diff"])
        self.assertIn("Binary files a/late and b/late differ", expected["diff"])
        self.assertTrue(any(rc.note_path(note) == "mixed" and rc.HIDDEN_NOTE.match(note) for note in expected["notes"]))
        for setting in ("color.ui=always", "diff.submodule=log", "diff.relative=true"):
            self.git("config", *setting.split("="))
        self.root /= "docs"
        self.assertEqual(self.context(base, head), expected)

    def test_working_tree_snapshot_keeps_clean_filters(self):
        self.git("config", "filter.lower.clean", "tr A-Z a-z")
        self.git("config", "diff.sorted.textconv", self.helper('sort "$1"'))
        self.commit(steps="one\ntwo\n", hidden="one\n", __gitattributes="steps filter=lower diff=sorted\nhidden filter=lower -diff\n")
        (self.root / "steps").write_text("TWO\nONE\n", encoding="utf-8")
        (self.root / "hidden").write_text("TWO\n", encoding="utf-8")
        shown = json.loads(self.run_script("--worktree", "--json"))["diff"]
        self.assertIn("-one\n+two\n", shown)
        self.assertIn(" two\n+one\n", shown)
        self.assertNotIn("TWO", shown)

    def test_reader_command_shows_the_committed_lines(self):
        self.git("config", "diff.sorted.textconv", self.helper('sort "$1"'))
        rows = [f"row {n:05}\n" for n in range(9000)]
        base = self.commit(steps__txt="".join(rows), __gitattributes="steps.txt diff=sorted\n")
        head = self.commit(steps__txt="".join(reversed(rows)))
        self.stored(base, head)
        brief = self.run_script("--from", str(self.store), "--brief", "A", "--reader")
        command = re.search(r"`(git .*?)`", brief)[1]
        self.assertTrue(command.endswith(f" {base}...{head}"))
        shown = self.git(*shlex.split(command)[1:])
        self.assertIn("\n+row 00000", shown)
        self.assertFalse(self.ran.exists())


if __name__ == "__main__":
    unittest.main()
