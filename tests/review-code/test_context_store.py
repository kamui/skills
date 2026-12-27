#!/usr/bin/env python3
"""Run python3 tests/review-code/test_context_store.py to check the context CLI in a scratch repository.

No arguments. Exit 0 on success or 1 on a fixture or setup failure.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import Any, Optional

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "review-code" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from review_context import DEFAULT_CHUNK_BYTES, STORE_FORMAT, GitError, chunk_label, chunk_lines, chunk_text, split_blocks


def section_of(output: str, name: str) -> str:
    """Return one Markdown section's body, fences and all."""
    marker = f"## {name}\n"
    if not output.startswith(marker):
        start = output.find(f"\n{marker}")
        if start < 0:
            return ""
        start += 1
    else:
        start = 0
    start += len(marker)
    end = output.find("\n## ", start)
    return output[start:] if end < 0 else output[start:end]


def fenced_body(section: str) -> Optional[str]:
    """Return the text inside a section's first fence, trailing newline kept."""
    lines = section.split("\n")
    fence: Optional[str] = None
    inner: list[str] = []
    for line in lines:
        if fence is None:
            if line.startswith("```"):
                fence = line[: len(line) - len(line.lstrip("`"))]
            continue
        if line == fence:
            return "\n".join(inner) + "\n"
        inner.append(line)
    return None


def main() -> int:
    """Drive the command line against a scratch repository. Exit 1 on mismatch."""
    base_file = "def f():\n    x = 1\n    return x\n\n\ndef g():\n    y = 2\n    return y\n"
    head_file = "def f():\n    x = 1\n    return x\n\n\ndef g():\n    y = 3\n    return y\n"
    third_file = "def f():\n    x = 1\n    return x\n\n\ndef g():\n    y = 3\n    return y + 1\n"
    odd_name = "-dash file [1]*?.txt"
    big_lines = 400

    def big_text(fill: str) -> str:
        """The chunking fixture, with a form-feed page break inside one line."""
        lines = [f"line {n:04d} " + fill * 50 + "\n" for n in range(big_lines)]
        lines[100] = "line 0100 \x0c" + fill * 50 + "\n"
        return "".join(lines)

    failures: list[str] = []
    passed: list[str] = []

    with tempfile.TemporaryDirectory() as repository:
        environment = dict(os.environ)
        environment.update(
            {
                "HOME": repository,
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Review Context",
                "GIT_AUTHOR_EMAIL": "review-context@example.invalid",
                "GIT_COMMITTER_NAME": "Review Context",
                "GIT_COMMITTER_EMAIL": "review-context@example.invalid",
            }
        )

        def git(*arguments: str) -> str:
            completed = subprocess.run(
                ["git", *arguments],
                cwd=repository,
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            if completed.returncode != 0:
                raise GitError(" ".join(["git", *arguments]), completed.stderr.strip())
            return completed.stdout

        def write(name: str, text: str) -> None:
            with open(os.path.join(repository, name), "w", encoding="utf-8") as handle:
                handle.write(text)

        try:
            git("init", "-q", "--template=")
            git("config", "diff.python.xfuncname", "^def ")
            git("config", "diff.renames", "false")
            # A hostile prefix config the script must pin away: every assertion
            # below reads `a/` and `b/` headers, so the whole run tests the pin.
            git("config", "diff.srcPrefix", "src/")
            git("config", "diff.dstPrefix", "dst/")
            write(".gitattributes", "*.py diff=python\n")
            write("a.py", base_file)
            write("old.txt", "alpha\nbeta\ngamma\n")
            write("c.txt", "1\n2\n3\n")
            write("gone.txt", "to be deleted\n")
            write(odd_name, "odd one\nodd two\n")
            write("big.txt", big_text("x"))
            git("add", ".")
            git("commit", "-q", "-m", "Add the base files")
            git("branch", "-M", "trunk")
            git("checkout", "-q", "-b", "topic")
            merge_base = git("rev-parse", "HEAD").strip()
            write("a.py", head_file)
            write("b.py", "def h():\n    return 0\n")
            write("new.txt", "alpha\nbeta\ndelta\n")
            os.remove(os.path.join(repository, "old.txt"))
            os.remove(os.path.join(repository, "gone.txt"))
            write("c.txt", "1\n2\n4\n")
            write(odd_name, "odd one\nodd two changed\n")
            write("big.txt", big_text("y"))
            write("long.txt", "z" * 5000 + "\n")
            git("add", "-A", ".")
            git("commit", "-q", "-m", "Change g, add b.py, rename old.txt, edit c.txt")
            head = git("rev-parse", "HEAD").strip()
        except GitError as error:
            print(f"test setup failed: {error}")
            return 1

        def invoke(*arguments: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(SCRIPTS / "review_context.py"), *arguments],
                cwd=repository,
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

        def run(
            *extra: str, pinned_merge_base: Optional[str] = None
        ) -> Optional[str]:
            """Run the script; return its stdout, or None after recording the failure."""
            completed = invoke("--merge-base", pinned_merge_base or merge_base, *extra)
            if completed.returncode != 0:
                failures.append(
                    f"expected exit 0 from {' '.join(extra)}, got "
                    f"{completed.returncode}: {completed.stderr.strip()}"
                )
                return None
            return completed.stdout

        def expect_exit(case: str, code: int, fragment: str, *arguments: str) -> None:
            completed = invoke(*arguments)
            if completed.returncode != code:
                failures.append(
                    f"{case}: expected exit {code} from {' '.join(arguments)}, got "
                    f"{completed.returncode}: {completed.stderr.strip()}"
                )
            elif fragment not in completed.stderr:
                failures.append(f"{case}: stderr lacks `{fragment}`: {completed.stderr.strip()}")

        def expect_conditions(case: str, output: str, expected: dict[str, str]) -> None:
            conditions = section_of(output, "delta-conditions")
            for name, value in expected.items():
                if f"{name}: {value}\n" not in conditions:
                    failures.append(f"{case}: delta-conditions lacks `{name}: {value}`")

        output = run("--head", head)
        if output is None:
            print(failures[0])
            return 1

        manifest = section_of(output, "manifest")
        diff = section_of(output, "diff")
        ranges = section_of(output, "ranges")
        history = section_of(output, "history")

        if not re.search(r"^M a\.py .*new=no ", manifest, re.MULTILINE):
            failures.append("manifest is missing an `M a.py ... new=no` line")
        if not re.search(r"^A b\.py .*new=yes ", manifest, re.MULTILINE):
            failures.append("manifest is missing an `A b.py ... new=yes` line")
        if not re.search(r"^D gone\.txt .*lines=0$", manifest, re.MULTILINE):
            failures.append("manifest is missing a `D gone.txt ... lines=0` line")

        a_py_diff = diff.split("diff --git a/b.py")[0]
        if "a/a.py" not in a_py_diff or "def g():" not in a_py_diff:
            failures.append("the diff section's hunk for a.py does not contain `def g():`")

        if not re.search(r"^R new\.txt <- old\.txt ", manifest, re.MULTILINE):
            failures.append("manifest is missing an `R new.txt <- old.txt` line")
        if "rename from old.txt" not in diff:
            failures.append("the diff section does not detect the old.txt -> new.txt rename")

        if "note: no function context for b.py" in diff:
            failures.append("the diff section notes the added file b.py")
        if "note: no function context for c.txt; read enclosing ranges by hand" not in diff:
            failures.append("the diff section is missing the note for c.txt")

        if not re.search(r"^a\.py:\d+-\d+ @head$", ranges, re.MULTILINE):
            failures.append("ranges is missing an `a.py:<start>-<end> @head` line")
        if not re.search(r"^a\.py:\d+-\d+ @merge-base$", ranges, re.MULTILINE):
            failures.append("ranges is missing an `a.py:<start>-<end> @merge-base` line")
        if "## delta-conditions" in output:
            failures.append("the delta sections appear without --prior-head")
        for name in ("selection", "chunks"):
            if f"## {name}" in output:
                failures.append(f"the no-option output carries a `## {name}` section")
        if not output.startswith("## manifest\n"):
            failures.append("the no-option output does not start with `## manifest`")
        if [m.group(0) for m in re.finditer(r"^## .*$", output, re.MULTILINE)] != [
            "## manifest", "## diff", "## ranges", "## history"
        ]:
            failures.append("the no-option output does not carry exactly the four sections in order")

        a_py_history = [line for line in history.splitlines() if line.startswith("a.py: ")]
        if len(a_py_history) != 1:
            failures.append(f"expected one history line for a.py, got {len(a_py_history)}")
        odd_history = [line for line in history.splitlines() if line.startswith(f"{odd_name}: ")]
        if len(odd_history) != 1:
            failures.append(
                f"expected one history line for `{odd_name}` (literal pathspec), got {len(odd_history)}"
            )

        # Selection: --path is literal, keeps the full manifest, and filters the diff.
        case = "path selection (literal paths, full manifest, filtered diff)"
        before = len(failures)
        output = run("--head", head, "--path", "a.py", f"--path={odd_name}", "--path", "old.txt")
        if output is not None:
            headings = [m.group(0) for m in re.finditer(r"^## .*$", output, re.MULTILINE)]
            if headings != ["## manifest", "## selection", "## diff", "## ranges", "## history"]:
                failures.append(f"{case}: unexpected sections {headings}")
            selected_manifest = section_of(output, "manifest")
            for path in ("b.py", "c.txt", "gone.txt", "big.txt"):
                if f" {path} " not in selected_manifest:
                    failures.append(f"{case}: full manifest no longer lists {path}")
            selection = section_of(output, "selection")
            for fragment in ("M a.py ", f"M {odd_name} ", "R new.txt <- old.txt ", "unselected: 5 of 8"):
                if fragment not in selection:
                    failures.append(f"{case}: selection lacks `{fragment}`")
            selected_diff = section_of(output, "diff")
            for fragment in ("diff --git a/a.py b/a.py", f"a/{odd_name} b/{odd_name}", "rename from old.txt"):
                if fragment not in selected_diff:
                    failures.append(f"{case}: selected diff lacks `{fragment}`")
            for fragment in ("b/b.py", "b/c.txt", "gone.txt", "big.txt"):
                if fragment in selected_diff:
                    failures.append(f"{case}: selected diff still contains `{fragment}`")
            if "note: no function context for c.txt" in selected_diff:
                failures.append(f"{case}: selected diff carries the note for unselected c.txt")
            if "b.py:" not in section_of(output, "ranges"):
                failures.append(f"{case}: ranges dropped unselected b.py")
        expect_exit(case, 2, "unknown path `*.py`", "--merge-base", merge_base, "--head", head, "--path", "*.py")
        expect_exit(case, 2, "unknown path `nope.txt`", "--merge-base", merge_base, "--head", head, "--path", "nope.txt")
        expect_exit(case, 2, "unknown path `-dash file [1]*?.tx`", "--merge-base", merge_base, "--head", head, "--path=-dash file [1]*?.tx")
        if len(failures) == before:
            passed.append(case)

        # The reviewer's diff.srcPrefix / diff.dstPrefix cannot rename the blocks.
        case = "prefix config pinned (diff.srcPrefix / diff.dstPrefix)"
        before = len(failures)
        output = run("--head", head, "--path", "a.py")
        if output is not None:
            selected_diff = section_of(output, "diff")
            if "diff --git a/a.py b/a.py" not in selected_diff:
                failures.append(f"{case}: the block header is not `a/a.py b/a.py`")
            if "src/a.py" in output or "dst/a.py" in output:
                failures.append(f"{case}: the reviewer's prefixes reached the output")
            if "def g():" not in selected_diff:
                failures.append(f"{case}: --path a.py printed no diff under the prefix config")
        if len(failures) == before:
            passed.append(case)

        # Chunking splits on `\n` alone; other Unicode line breaks are diff text.
        case = "chunks split on newline only (form feed, U+2028)"
        before = len(failures)
        if chunk_lines("a\x0cb\nc\n", 4000) != [(1, 2, 6, False)]:
            failures.append(f"{case}: a form feed inside a line was treated as a break")
        if chunk_lines("x\u2028y\n", 4000) != [(1, 1, 6, False)]:
            failures.append(f"{case}: U+2028 inside a line was treated as a break")
        if chunk_lines("a\nb", 4000) != [(1, 2, 3, False)]:
            failures.append(f"{case}: an unterminated last line is miscounted")
        if chunk_lines("", 4000) != []:
            failures.append(f"{case}: empty text produced chunks")
        if len(failures) == before:
            passed.append(case)

        # Store: complete context persisted privately; bounded output; exact chunk recovery.
        case = "store round trip (persisted diff, bounded reads, byte-exact recovery)"
        before = len(failures)
        store_directory = tempfile.mkdtemp()
        store_path = os.path.join(store_directory, "review-context.json")
        output = run("--head", head, "--store", store_path, "--chunk-bytes", "4000")
        persisted: dict[str, Any] = {}
        try:
            with open(store_path, encoding="utf-8") as handle:
                persisted = json.load(handle)
            mode = stat.S_IMODE(os.stat(store_path).st_mode)
            if mode != 0o600:
                failures.append(f"{case}: store mode is {oct(mode)}, not 0o600")
        except (OSError, ValueError) as error:
            failures.append(f"{case}: cannot read the store: {error}")
        if output is not None and persisted:
            if persisted.get("format") != STORE_FORMAT:
                failures.append(f"{case}: store format is {persisted.get('format')!r}")
            if "withheld:" not in section_of(output, "diff"):
                failures.append(f"{case}: a diff over the bound was not withheld")
            if " b.py " not in section_of(output, "manifest"):
                failures.append(f"{case}: the bounded output lacks the full manifest")
            inventory = section_of(output, "chunks")
            if "diff coverage: incomplete (0/" not in inventory:
                failures.append(f"{case}: fresh store is not reported as 0 chunks consumed")
            if not re.search(r"^diff big\.txt#1/\d+ lines=1-\d+ bytes=\d+ missing$", inventory, re.MULTILINE):
                failures.append(f"{case}: inventory lacks a missing big.txt#1 line")
            if "oversized" in inventory or len(re.findall(r"^diff long\.txt#", inventory, re.MULTILINE)) < 3:
                failures.append(f"{case}: long.txt's 5002-byte line was not cut into bounded chunks")
            full_diff = persisted["context"]["diff"]
            if full_diff.rstrip("\n") not in diff:
                failures.append(f"{case}: the persisted diff differs from the no-option diff")
            chunks = persisted["chunks"]
            if sum(c["bytes"] for c in chunks) != len(full_diff.encode("utf-8")):
                failures.append(f"{case}: chunk byte counts do not sum to the persisted diff size")
            if any(c["bytes"] > 4000 and not c["oversized"] for c in chunks):
                failures.append(f"{case}: a non-oversized chunk exceeds the bound")
            # big.txt carries a form feed inside a line: labels count `\n` lines,
            # and no chunk boundary falls inside one.
            big_block = next((b for b in split_blocks(full_diff) if b["path"] == "big.txt"), None)
            big_chunks = [c for c in chunks if c["section"] == "diff" and c["path"] == "big.txt"]
            if big_block is None or len(big_chunks) < 2:
                failures.append(f"{case}: big.txt is not inventoried in several chunks")
            elif "\x0c" not in big_block["text"]:
                failures.append(f"{case}: the big.txt block carries no form feed to split on")
            else:
                text = big_block["text"]
                expected = text.count("\n") + (0 if text.endswith("\n") else 1)
                if big_chunks[-1]["end_line"] != expected:
                    failures.append(
                        f"{case}: big.txt's last chunk ends at line {big_chunks[-1]['end_line']}, "
                        f"the block has {expected} newline-terminated lines"
                    )
                if [c["start_line"] for c in big_chunks[1:]] != [
                    c["end_line"] + 1 for c in big_chunks[:-1]
                ]:
                    failures.append(f"{case}: big.txt's chunk line labels are not contiguous")
                encoded = full_diff.encode("utf-8")
                if not all(chunk_text(encoded, c).endswith("\n") for c in big_chunks[:-1]):
                    failures.append(f"{case}: a big.txt chunk boundary fell inside a diff line")
            # Overview from the store: no diff text, everything else present.
            overview = invoke("--from", store_path)
            if overview.returncode != 0:
                failures.append(f"{case}: --from overview exited {overview.returncode}: {overview.stderr}")
            else:
                headings = [m.group(0) for m in re.finditer(r"^## .*$", overview.stdout, re.MULTILINE)]
                if headings != ["## manifest", "## ranges", "## history", "## chunks"]:
                    failures.append(f"{case}: overview sections are {headings}")
                if "diff --git" in overview.stdout:
                    failures.append(f"{case}: the overview printed diff text")
            # Whole-path read that exceeds the bound is withheld and consumes nothing.
            big = invoke("--from", store_path, "--path", "big.txt")
            if big.returncode != 0 or "withheld:" not in section_of(big.stdout, "diff"):
                failures.append(f"{case}: reading big.txt without --chunk was not withheld")
            elif "consumed" in section_of(big.stdout, "chunks").replace("chunks consumed", ""):
                failures.append(f"{case}: a withheld read marked chunks consumed")
            expect_exit(case, 2, "out of range", "--from", store_path, "--path", "big.txt", "--chunk", "99")
            expect_exit(case, 2, "unknown path `*.txt`", "--from", store_path, "--path", "*.txt")
            expect_exit(case, 2, "no delta-diff section", "--from", store_path, "--section", "delta-diff", "--path", "a.py")
            # Consume every chunk exactly once, in inventory order, and recover the diff.
            recovered: list[str] = []
            emitted = 0
            for chunk in chunks:
                arguments = ["--from", store_path, "--path", chunk["path"]]
                if chunk["count"] > 1:
                    arguments += ["--chunk", str(chunk["index"])]
                read = invoke(*arguments)
                if read.returncode != 0:
                    failures.append(f"{case}: reading {chunk_label(chunk)} exited {read.returncode}: {read.stderr}")
                    break
                shown = fenced_body(section_of(read.stdout, "diff"))
                if shown is None:
                    failures.append(f"{case}: no fenced diff when reading {chunk_label(chunk)}")
                    break
                # Markdown adds line numbers for the reader. JSON gives the stored text byte for byte.
                body = json.loads(invoke(*arguments, "--json").stdout)["diff"]["text"]
                if len(body.encode("utf-8")) != chunk["bytes"]:
                    failures.append(
                        f"{case}: {chunk_label(chunk)} printed {len(body.encode('utf-8'))} bytes, "
                        f"inventory says {chunk['bytes']}"
                    )
                stored_rows = body[:-1].split("\n") if body.endswith("\n") else body.split("\n")  # the fence ends a partial line
                shown_rows = shown[:-1].split("\n")
                if len(shown_rows) != len(stored_rows) or not all(
                    row.endswith(stored) and re.fullmatch(r"(?: *b?\d+ | +)?", row[:len(row) - len(stored)])
                    for row, stored in zip(shown_rows, stored_rows)
                ):
                    failures.append(f"{case}: {chunk_label(chunk)} in Markdown is not the stored text with line numbers")
                recovered.append(body)
                emitted += 1
                inventory = section_of(read.stdout, "chunks")
                if chunk["path"] == "big.txt" and chunk["index"] == 1:
                    if not re.search(r"^diff big\.txt#1/\d+ .* consumed$", inventory, re.MULTILINE):
                        failures.append(f"{case}: big.txt#1 is not consumed after its read")
                    if not re.search(r"^diff big\.txt#2/\d+ .* missing$", inventory, re.MULTILINE):
                        failures.append(f"{case}: big.txt#2 is not missing after reading #1")
                    if "diff coverage: incomplete" not in inventory:
                        failures.append(f"{case}: coverage not incomplete with big.txt chunks missing")
                    if "a.py" in inventory.split("diff coverage")[0]:
                        failures.append(f"{case}: a single-path read listed other paths' chunks")
            if emitted != len(chunks):
                failures.append(f"{case}: emitted {emitted} chunks, inventory has {len(chunks)}")
            if "".join(recovered) != full_diff:
                failures.append(f"{case}: concatenated chunks do not reproduce the persisted diff")
            final = invoke("--from", store_path)
            if final.returncode != 0 or f"diff coverage: complete ({len(chunks)}/{len(chunks)} chunks consumed)" not in final.stdout:
                failures.append(f"{case}: coverage is not complete after every chunk was read")
            # A store whose diff fits the bound prints it and marks everything consumed.
            small_store = store_path + ".small"
            output = run("--head", head, "--store", small_store, "--path", "a.py")
            if output is not None:
                if "diff --git a/a.py b/a.py" not in section_of(output, "diff"):
                    failures.append(f"{case}: a selection under the bound was not printed")
                inventory = section_of(output, "chunks")
                if not re.search(r"^diff a\.py#1/1 .* consumed$", inventory, re.MULTILINE):
                    failures.append(f"{case}: a printed selection was not marked consumed")
                if "diff coverage: incomplete" not in inventory:
                    failures.append(f"{case}: unselected chunks were not left missing")
        if len(failures) == before:
            passed.append(case)

        # The store is opened privately: no symlink, no other user's file, mode 0600.
        case = "store opened privately (symlink refused, pre-created file re-privatised)"
        before = len(failures)
        planted = tempfile.mkdtemp()
        target = os.path.join(planted, "target.json")
        link = os.path.join(planted, "link.json")
        with open(target, "w", encoding="utf-8"):
            pass
        os.symlink(target, link)
        expect_exit(
            case, 2, "cannot write store",
            "--merge-base", merge_base, "--head", head, "--path", "a.py", "--store", link,
        )
        if os.path.getsize(target) != 0:
            failures.append(f"{case}: the symlink's target received the diff")
        loose = os.path.join(planted, "loose.json")
        with open(loose, "w", encoding="utf-8") as handle:
            handle.write("pre-created\n")
        os.chmod(loose, 0o666)
        if run("--head", head, "--path", "a.py", "--store", loose) is not None:
            mode = stat.S_IMODE(os.stat(loose).st_mode)
            if mode != 0o600:
                failures.append(f"{case}: a pre-created store kept mode {oct(mode)}")
        shutil.rmtree(planted, ignore_errors=True)
        if len(failures) == before:
            passed.append(case)

        # The bound covers the whole build call, not the diff alone.
        case = "build call charges its other sections against the bound"
        before = len(failures)
        bounded_store = store_path + ".bounded"
        output = run("--head", head, "--path", "a.py", "--store", bounded_store, "--chunk-bytes", "500")
        if output is not None:
            selected: list[dict[str, Any]] = []
            try:
                with open(bounded_store, encoding="utf-8") as handle:
                    selected = [c for c in json.load(handle)["chunks"] if c["path"] == "a.py"]
            except (OSError, ValueError, KeyError) as error:
                failures.append(f"{case}: cannot read the bounded store: {error}")
            if not selected or sum(c["bytes"] for c in selected) >= 500:
                failures.append(f"{case}: a.py's diff is not under the 500-byte bound, so this proves nothing")
            if "withheld:" not in section_of(output, "diff"):
                failures.append(f"{case}: a diff under the bound was printed although the other sections exceed it")
            if "consumed" in section_of(output, "chunks").replace("chunks consumed", ""):
                failures.append(f"{case}: a chunk was consumed by a call whose whole output exceeds the bound")
        if len(failures) == before:
            passed.append(case)

        # Delta case 1: a third commit on top of the second, changing a line inside g.
        case = "delta ancestor case (third commit on top of the second)"
        before = len(failures)
        try:
            write("a.py", third_file)
            write("c.txt", "1\n2\n4\n5\n")
            git("commit", "-q", "-am", "Change g's return")
            third = git("rev-parse", "HEAD").strip()
        except GitError as error:
            print(f"test setup failed: {error}")
            return 1
        output = run("--head", third, "--prior-head", head, "--base-ref", "trunk")
        if output is not None:
            expect_conditions(
                case,
                output,
                {"ancestor": "yes", "merge-base-unchanged": "yes", "prior-head-reachable": "yes"},
            )
            delta_manifest = section_of(output, "delta-manifest")
            if not re.search(r"^M a\.py .*new=no ", delta_manifest, re.MULTILINE):
                failures.append(f"{case}: delta-manifest is missing an `M a.py` line")
            if "b.py" in delta_manifest:
                failures.append(f"{case}: delta-manifest lists b.py, which the delta leaves alone")
            delta_diff = section_of(output, "delta-diff")
            if "def g():" not in delta_diff or "+    return y + 1" not in delta_diff:
                failures.append(f"{case}: delta-diff does not show the change inside g")
            delta_overlap = section_of(output, "delta-overlap")
            if not re.search(
                r"^a\.py:\d+-\d+ overlaps a\.py:\d+-\d+$", delta_overlap, re.MULTILINE
            ):
                failures.append(f"{case}: delta-overlap does not pair the g hunk with the full diff")
            if re.search(r"^a\.py:\d+-\d+ overlaps none$", delta_overlap, re.MULTILINE):
                failures.append(f"{case}: delta-overlap reports the g hunk as overlapping none")
        output = run("--head", third, "--prior-head", head)
        if output is not None:
            expect_conditions(case, output, {"merge-base-unchanged": "unknown (no --base-ref)"})
        # Selection applies to the delta diff too, and the delta manifest stays complete.
        output = run("--head", third, "--prior-head", head, "--base-ref", "trunk", "--path", "a.py")
        if output is not None:
            delta_diff = section_of(output, "delta-diff")
            if "+    return y + 1" not in delta_diff:
                failures.append(f"{case}: selected delta-diff lacks the a.py change")
            if "c.txt" in delta_diff:
                failures.append(f"{case}: selected delta-diff still contains c.txt")
            if " c.txt " not in section_of(output, "delta-manifest"):
                failures.append(f"{case}: delta-manifest dropped unselected c.txt")
        expect_exit(
            case, 2, "unknown path `b.py`: not a path or old path in the delta-diff manifest",
            "--merge-base", merge_base, "--head", third, "--prior-head", head, "--path", "b.py",
        )
        # A stored re-review: the large full diff is withheld while the small delta fits.
        delta_store = store_path + ".delta"
        output = run("--head", third, "--prior-head", head, "--base-ref", "trunk", "--store", delta_store, "--chunk-bytes", "6000")
        if output is not None:
            inventory = section_of(output, "chunks")
            if "withheld:" not in section_of(output, "diff"):
                failures.append(f"{case}: the full diff over the bound was not withheld in the delta store")
            if "+    return y + 1" not in section_of(output, "delta-diff"):
                failures.append(f"{case}: the delta-diff under the bound was not printed")
            if not re.search(r"^delta-diff a\.py#1/1 .* consumed$", inventory, re.MULTILINE):
                failures.append(f"{case}: the printed delta-diff a.py chunk is not consumed")
            if "delta-diff coverage: complete (2/2 chunks consumed)" not in inventory:
                failures.append(f"{case}: delta-diff coverage after printing is not complete")
            if "\ndiff coverage: incomplete" not in inventory:
                failures.append(f"{case}: diff coverage is not incomplete while the full diff is withheld")
        # A tighter bound withholds the delta too; chunks are read back one at a time.
        tiny_store = store_path + ".tiny"
        output = run("--head", third, "--prior-head", head, "--base-ref", "trunk", "--store", tiny_store, "--chunk-bytes", "80")
        if output is not None:
            inventory = section_of(output, "chunks")
            first = re.search(r"^delta-diff a\.py#1/(\d+) .* missing$", inventory, re.MULTILINE)
            if first is None:
                failures.append(f"{case}: tiny delta store inventory lacks a missing delta-diff a.py#1 chunk")
            if "delta-diff coverage: incomplete (0/" not in inventory:
                failures.append(f"{case}: tiny delta store does not start at 0 delta chunks consumed")
            count = int(first.group(1)) if first else 0
            if count < 2:
                failures.append(f"{case}: expected a.py's delta to need at least 2 chunks at 80 bytes, got {count}")
            pieces: list[str] = []
            for index in range(1, count + 1):
                read = invoke("--from", tiny_store, "--section", "delta-diff", "--path", "a.py", "--chunk", str(index))
                if read.returncode != 0:
                    failures.append(f"{case}: delta chunk {index} read exited {read.returncode}: {read.stderr}")
                    break
                body = fenced_body(section_of(read.stdout, "delta-diff"))
                if body is None:
                    failures.append(f"{case}: delta chunk {index} read printed no fenced diff")
                    break
                pieces.append(body)
                inventory = section_of(read.stdout, "chunks")
                if "\ndiff coverage" in inventory or inventory.startswith("diff "):
                    failures.append(f"{case}: a delta-diff read reported the diff section")
                if re.search(r"^delta-diff c\.txt#", inventory, re.MULTILINE):
                    failures.append(f"{case}: a single-path delta read listed c.txt's chunks")
                if not re.search(rf"^delta-diff a\.py#{index}/{count} .* consumed$", inventory, re.MULTILINE):
                    failures.append(f"{case}: delta chunk {index} is not consumed after its read")
                if index < count and not re.search(rf"^delta-diff a\.py#{index + 1}/{count} .* missing$", inventory, re.MULTILINE):
                    failures.append(f"{case}: delta chunk {index + 1} is not missing after reading {index}")
            if "+    return y + 1" not in "".join(pieces):
                failures.append(f"{case}: the delta chunks of a.py do not contain the g change")
            if pieces and "delta-diff coverage: incomplete" not in inventory:
                failures.append(f"{case}: delta coverage is complete although c.txt's delta chunk is unread")
        if len(failures) == before:
            passed.append(case)

        # Delta case 2: the branch is rewritten with --amend, so the prior head is no ancestor.
        case = "delta amend case (branch rewritten with git commit --amend)"
        before = len(failures)
        try:
            git("commit", "-q", "--amend", "-m", "Change g's return (amended)")
            amended = git("rev-parse", "HEAD").strip()
        except GitError as error:
            print(f"test setup failed: {error}")
            return 1
        output = run("--head", amended, "--prior-head", third, "--base-ref", "trunk")
        if output is not None:
            expect_conditions(
                case,
                output,
                {"ancestor": "no", "merge-base-unchanged": "yes", "prior-head-reachable": "yes"},
            )
        if len(failures) == before:
            passed.append(case)

        # Delta case 3: the base ref moves by a commit on trunk, and topic merges it.
        case = "delta merge-base case (base ref moved by a commit on another branch)"
        before = len(failures)
        try:
            git("checkout", "-q", "trunk")
            write("d.txt", "trunk moved\n")
            git("add", "d.txt")
            git("commit", "-q", "-m", "Move trunk")
            git("checkout", "-q", "topic")
            git("merge", "-q", "--no-edit", "trunk")
            merged = git("rev-parse", "HEAD").strip()
            current_merge_base = git("merge-base", "trunk", merged).strip()
        except GitError as error:
            print(f"test setup failed: {error}")
            return 1
        if current_merge_base == merge_base:
            failures.append(f"{case}: moving trunk did not move the merge-base")
        output = run(
            "--head",
            merged,
            "--prior-head",
            amended,
            "--base-ref",
            "trunk",
            pinned_merge_base=current_merge_base,
        )
        if output is not None:
            expect_conditions(
                case,
                output,
                {"ancestor": "yes", "merge-base-unchanged": "no", "prior-head-reachable": "yes"},
            )
        if len(failures) == before:
            passed.append(case)

        # An unreachable prior head is reported, not a failure.
        output = run(
            "--head", merged, "--prior-head", "0" * 40, "--base-ref", "trunk"
        )
        if output is not None:
            expect_conditions(
                "unreachable prior head",
                output,
                {
                    "ancestor": "no",
                    "merge-base-unchanged": "no",
                    "prior-head-reachable": "no",
                },
            )
            if section_of(output, "delta-overlap").strip() != "```\n\n```":
                failures.append("unreachable prior head: delta-overlap is not empty")

        # --help documents the selection and recovery calls.
        case = "--help documents selection and recovery"
        before = len(failures)
        help_output = invoke("--help")
        if help_output.returncode != 0:
            failures.append(f"{case}: --help exited {help_output.returncode}")
        for option in ("--path", "--store", "--from", "--chunk", "--section", "--chunk-bytes"):
            if option not in help_output.stdout:
                failures.append(f"{case}: --help does not mention {option}")
        expect_exit(case, 2, "--chunk requires exactly one --path", "--from", store_path, "--chunk", "1")
        expect_exit(case, 2, "--from cannot be combined", "--from", store_path, "--head", head)
        if len(failures) == before:
            passed.append(case)

        # A bound a --from read cannot honour is refused rather than ignored:
        # the chunk offsets were fixed when the store was written, so a read
        # that quietly printed a whole chunk past the reviewer's limit would
        # mark it consumed anyway.
        case = "--chunk-bytes is only used with --store"
        before = len(failures)
        expect_exit(
            case, 2, "cannot be combined with --from",
            "--from", store_path, "--path", "big.txt", "--chunk", "1", "--chunk-bytes", "100",
        )
        expect_exit(case, 2, "--next requires --from", "--next", "--chunk-bytes", "100")
        expect_exit(
            case, 2, "only used with --store",
            "--merge-base", merge_base, "--head", head, "--chunk-bytes", "100",
        )
        expect_exit(
            case, 2, "only used with --store",
            "--merge-base", merge_base, "--head", head, "--path", "a.py", "--chunk-bytes", "100",
        )
        default_store = store_path + ".default"
        if run("--head", head, "--path", "a.py", "--store", default_store) is not None:
            with open(default_store, encoding="utf-8") as handle:
                if json.load(handle)["chunk_bytes"] != DEFAULT_CHUNK_BYTES:
                    failures.append(f"{case}: a build without --chunk-bytes did not use the default")
        if len(failures) == before:
            passed.append(case)
        shutil.rmtree(store_directory, ignore_errors=True)

    for case in passed:
        print(f"ok: {case}")
    for failure in failures:
        print(failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
