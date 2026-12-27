#!/usr/bin/env python3
"""Build the local review context for review-code in one call.

Emits, for the pinned merge-base and head of one review target, the changed-file
manifest, the merge-base diff with function context when it fits, the head and
merge-base line ranges of every hunk, and the last commits before the merge-base
that touched each changed path. It never calls `gh` or prints file contents
outside the diff.
With --worktree it writes unreferenced loose objects and a temporary index,
leaving the real index, refs, and working files unchanged; configured clean
filters run (including on untracked files) and retain their normal side effects.
The temporary GIT_INDEX_FILE is seeded with ``git read-tree HEAD``, then ``git
add -A``, ``git write-tree``, and ``git commit-tree``, so working files win over
staging (staged deletions with the file still on disk, staged-then-edited
files); submodules enter as gitlinks at their checked-out commits. The snapshot
objects survive the configured ``gc.pruneExpire`` but ``git gc --prune=now``
can remove them; the saved record keeps the snapshot identity and manifest.

Usage:
    python3 scripts/review_context.py --base REF --head REF [--store FILE] [--json]
    python3 scripts/review_context.py --worktree [--merge-base SHA] [--json]
    python3 scripts/review_context.py --merge-base SHA --head SHA [--json]
    python3 scripts/review_context.py --merge-base SHA --head SHA \
        --prior-head SHA [--base-ref NAME] [--json]
    python3 scripts/review_context.py --merge-base SHA --head SHA [...] \
        --path P [--path P ...]
    python3 scripts/review_context.py --merge-base SHA --head SHA [...] \
        --store FILE [--chunk-bytes N]
    python3 scripts/review_context.py --from FILE
    python3 scripts/review_context.py --from FILE --next [--section diff|delta-diff] [--json]
    python3 scripts/review_context.py --from FILE [--section diff|delta-diff] \
        --path P [--path P ...] [--chunk K]
    python3 scripts/review_context.py --from FILE [--section diff|delta-diff] --brief A|B [--reader]
    python3 scripts/review_context.py --from FILE [--section diff|delta-diff] --record A|B [--reader] < LIST
    python3 scripts/review_context.py --from FILE --candidates

Run it from inside the clone under review. Default output is Markdown with one
fenced block per section, in this order: `## manifest`, `## diff`, `## ranges`,
`## history`. `--json` emits the same content as one JSON object. With no
selection or store option the output is exactly the four sections above.

On a re-review, `--prior-head SHA` (the `head=` of the earlier review's run
trailer) appends four sections after `## history`. The script reports; it does
not decide the review's scope.

- `## delta-conditions`: `ancestor: yes|no` (`git merge-base --is-ancestor
  <prior-head> <head>`), `merge-base-unchanged: yes|no` (compare `git
  merge-base <base-ref> <prior-head>` with `git merge-base <base-ref> <head>`,
  or `unknown (no --base-ref)` when `--base-ref NAME` is not given), and
  `prior-head-reachable: yes|no` (`git cat-file -e <prior-head>`).
- `## delta-manifest`: the manifest format below, for `<prior-head>...<head>`.
- `## delta-diff`: the diff for `<prior-head>...<head>`. The same rules
  for context and notes apply as in `## diff`.
- `## delta-overlap`: one line per delta hunk, `<path>:<start>-<end> overlaps
  <path>:<start>-<end>` for each `## ranges` line on the `@head` side that
  shares at least one line with it, or `<path>:<start>-<end> overlaps none`.

When the prior head is not reachable, the three sections after
`## delta-conditions` are empty, since no delta can be computed against it.

Manifest lines read `<status> <path> [<- <old path>] +<ins> -<del> new=<yes|no>
lines=<n>`. The `status` is `A`, `M`, `D`, or `R`. `new=yes` marks an added
file. Read it separately only if the diff omits its text. `lines` counts
lines at head and is `0` for a deletion. `+- --` means the diff still shows
Git's binary marker.

Range lines read `<path>:<start>-<end> @head` and `<path>:<start>-<end>
@merge-base`, one pair per hunk, covering the lines the function-context hunk
spans on that side. A side a hunk covers no lines on -- the merge-base side of a
pure addition, the head side of a pure deletion -- has no line.

The diff is followed by `note: no function context for <path>; read enclosing
ranges by hand` for each modified path whose every hunk header carries an empty
section. Files added or deleted in full need no enclosing context.

The manifest and patches use `-M` regardless of `diff.renames`. All review
diffs use `git -c diff.relative=false diff --no-ext-diff --no-textconv
--no-color --submodule=short --ignore-submodules=none`.

When Git reports a binary change, the script recognizes UTF-16 text by its
byte order mark. Without that mark, any NUL byte means binary. The script
keeps Git's marker if either side is binary or UTF-16. Otherwise it restores
the patch and line counts unless the patch with three context lines exceeds
`--chunk-bytes` in a stored build. A `note: no patch` line gives a command
to read omitted text. For UTF-16, the command uses `iconv` to decode the
text. If both sides are text, it compares them with `diff` in bash or zsh.

Selection and bounded recovery (large diffs):

`--path P`, repeatable, restricts `## diff` (and `## delta-diff` when present)
to the named repo-relative paths and adds a `## selection` section listing the
selected manifest lines. `## manifest`, `## ranges`, `## history`, and the
other delta sections stay complete, so unselected files remain accounted for.
A selection is a literal path, never a pattern or an option: it must equal a
manifest path, or the old path of a rename, byte for byte, and any other value
is an input error (exit 2). Write `--path=<path>` for a path that begins with
`-`. Git never sees a selection as a pathspec. The script wraps each
pathspec it passes to Git in `:(top,literal)`, so spaces,
leading dashes, brackets, and wildcard characters in a filename are neither
options nor globs.

`--store FILE` persists the complete context to FILE before any output, as one
private JSON object, and turns on bounded output: one call prints at most
`--chunk-bytes` bytes of diff text (default 28000, below the 30,000 characters
after which Claude Code replaces a command's output with a short preview).
A diff whose function-context form exceeds six sevenths of the bound is stored
with git's usual three context lines instead, and a note says so. `## ranges`
and `## delta-overlap` still use the function-context hunks. FILE holds the
target's whole diff, so it is opened without following symlinks, refused
unless it is an unshared regular file this user owns, and set to mode 0600
before the first byte is written; give it a path only this user can reach
(`mktemp -d`), never a predictable name in a shared directory. The store splits each diff section into per-file
blocks and each block into chunks of whole lines within `--chunk-bytes`,
cutting a longer line between characters, and adds a `## chunks` inventory: one line per chunk, `<section>
<path>#<k>/<n> lines=<a>-<b> bytes=<len> consumed|missing`, plus one
`<section> coverage: complete|incomplete` line per section. A chunk is
`consumed` once a bounded call has printed it; nothing else marks it. The build
call charges its unbounded sections -- the manifest, ranges, history, the
inventory itself, and on a re-review build `delta-conditions`,
`delta-manifest`, and `delta-overlap` too -- against the bound before any diff,
so a diff is printed and consumed only when the whole call's output stayed
inside it; otherwise the section reads `withheld: ...` and the diff is read
from the store. Only a store from an earlier version holds an `oversized` chunk,
a longer line kept whole.

`--from FILE` reads the store instead of git and never regenerates the diff.
Alone it prints the manifest, ranges, history, the small delta sections, and
the complete `## chunks` inventory. With `--path P` (repeatable) it prints the
selected blocks of `--section` (`diff` by default, or `delta-diff`) when they
fit the bound, or withholds them and lists their chunks; with exactly one
`--path` and `--chunk K` it prints chunk K of that path. Every bounded print
marks its chunks consumed in the store, so the inventory is an exhaustive
account: concatenating the chunks of a section in inventory order reproduces
the persisted diff byte for byte, and a `missing` chunk is diff text no bounded
call has printed. Use --next to print the next batch of missing chunks in
inventory order. The byte limit includes the labels and formatting of that
batch. A chunk too large to fit with its label needs an explicit --chunk read.
Reads that mark chunks hold a lock on FILE, so --next calls issued together each
print a different batch.

`--execution none` with --store saves the setting for the finalizer and prints the
rules for a review that runs no project code, again with the tightening rules.
Without it the store holds `auto`. Snapshots and data collection do not change.

The search keeps its candidates in the store, as candidates.py describes.
`--brief A` prints the first search brief and the command that records its list,
and a build with --store can add it after the diff, inside the same bound.
`--record A` appends the lines on stdin to list A. Once every line is usable the
reply names the changed places without a candidate and prints brief B, which a
searcher working alone cannot get earlier. `--record B` then prints what
`--candidates` prints: both lists, the rules for tightening them and the wording
to check. `--reader` marks one of two parallel readers: it lifts that order, and
its brief includes the diff without marking it delivered, and its recording ends
with a short reply. A larger diff comes in parts, the rest through `--brief A|B
--reader --part K` as the brief says, unless `git diff` would take fewer calls.
Wording never removes a candidate. A line without four fields is named, the others
are kept, and the exit is 1.

Markdown diffs printed from or into a store carry line numbers: at the head, or in
the old version after a `b` for a deleted line. They are for reading only. The
stored diff, its chunks and `--json` output have none, and a call whose output
would pass the bound with them is printed without.

The --worktree flag snapshots tracked and non-ignored untracked files using a
temporary index seeded from HEAD; working files win over staged versions.
It builds the usual context (merge-base defaults to the source HEAD) and adds
snapshot metadata: head, tree, source_head, parent, chain,
and dirty_submodules (content not captured by their checked-out gitlinks).
Each snapshot has source_head as its parent and records chain as first.
An unborn HEAD or failed snapshot command reports snapshot-failed at exit 2.
Objects are unreachable and subject to Git garbage collection; persist the
metadata and manifest with --store outside the working tree before reviewing.

Exit codes:
    0  the context was written to stdout
    1  --record could not use some lines, or a list is recorded or read out of
       order; each reason is on stdout
    2  a git command failed, or the arguments are unusable (an unknown --path,
       an out-of-range --chunk, an unreadable store); the failing command or
       argument is named on stderr
"""

from __future__ import annotations

import argparse
import codecs
import fcntl
import functools
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
from typing import Any, Callable, Iterable, Iterator, Literal, Mapping, Optional, TextIO, TypedDict, cast
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I leaves the script's directory out
sys.dont_write_bytecode = True  # the skill may be inside the checkout under review
import candidates

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")
REMOTE_HOST = r"(?:\[[^/?#\]]+\]|[^/?#:@\[\]]+)"
REMOTE_ADDRESS = re.compile(
    rf"(?:(?:https?|ftps?|git|ssh|git\+ssh|ssh\+git)://(?:[^/?#]*@)?{REMOTE_HOST}(?::[0-9]+)?/"
    rf"|(?:[^/:\[]*@)?{REMOTE_HOST}:(?!//))"
    r"(?P<path>.+)"
)
URL_PUNCTUATION = re.compile(r"[][@:?#%/]")
# Without these, a repository's or user's Git setup can empty, reorder, recolor or drop what a diff shows.
RAW_DIFF = ("-c", "diff.relative=false", "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--submodule=short", "--ignore-submodules=none")
BINARY_LINE = re.compile(r"^Binary files .* differ$", re.MULTILINE)
INDEX_LINE = re.compile(r"^index ([0-9a-f]+)\.\.([0-9a-f]+)", re.MULTILINE)
NOTE_LINE = re.compile(r"^note: no function context for (?P<path>.*); read enclosing ranges by hand$")
PATHSPEC_BYTES = 60000  # path arguments in one Git call, half of the smallest limit Linux sets on a whole command
HIDDEN_NOTE = re.compile(r"^note: no patch for (?P<path>.*?); read ")
STORE_FORMAT = "review-context-store/1"
DEFAULT_CHUNK_BYTES = 28000
CONTINUES_NOTE = "note: the last line continues in the next chunk"
PLAIN_CONTEXT_NOTE = "note: three context lines per hunk; read enclosing code at the head"
NO_REPOSITORY_NOTE = ("\nnote: no repository was found; set `record.repository` to `owner/name` or the checkout's absolute path "
                      "when you finalize\n")
NUMBERS_NOTE = "note: each line starts with its number at the head. `b` marks a deleted line, numbered in the old version"
OUTPUT_LIMIT = 30000  # characters of command output Claude Code shows in full
DiffSection = Literal["diff", "delta-diff"]
BlobKind = Literal["text", "utf-16", "binary"]
Execution = Literal["auto", "none"]
EXECUTION: tuple[Execution, ...] = ("auto", "none")
SECTIONS: tuple[DiffSection, ...] = ("diff", "delta-diff")


class ManifestMarks(TypedDict, total=False):
    unterminated: bool  # the head's last line has no newline, so `lines` leaves it out


class ManifestEntry(ManifestMarks):
    status: str
    path: str
    old_path: Optional[str]
    insertions: str
    deletions: str
    new: bool
    lines: int


class Hunk(TypedDict):
    base_start: int
    base_count: int
    head_start: int
    head_count: int
    section: str


class FileDiff(TypedDict):
    old_path: Optional[str]
    new_path: Optional[str]
    hunks: list[Hunk]


class Span(TypedDict):
    path: str
    start: int
    end: int


class DiffRange(Span):
    side: Literal["head", "merge-base"]


class Overlap(Span):
    overlaps: list[Span]


class DiffBlock(TypedDict):
    path: str
    old_path: Optional[str]
    text: str
    offset: int
    bytes: int


class Chunk(TypedDict):
    section: DiffSection
    path: str
    old_path: Optional[str]
    index: int
    count: int
    start_line: int
    end_line: int
    offset: int
    bytes: int
    oversized: bool
    consumed: bool


class HistoryEntry(TypedDict):
    path: str
    commits: list[str]


class Snapshot(TypedDict):
    head: str
    tree: str
    source_head: str
    parent: str
    chain: str
    dirty_submodules: list[str]


class DiffData(TypedDict):
    manifest: list[ManifestEntry]
    diff: str
    notes: list[str]


class Delta(DiffData):
    prior_head: str
    base_ref: Optional[str]
    conditions: dict[str, str]
    overlap: list[Overlap]


class TargetFields(TypedDict, total=False):
    repository: str
    base_ref: str
    base_sha: str
    target: str
    commit_messages: str
    execution: Execution
    snapshot: Snapshot
    delta: Delta


class ReviewContext(DiffData, TargetFields):
    merge_base: str
    head: str
    ranges: list[DiffRange]
    history: list[HistoryEntry]


class DeliveryStore(TypedDict):
    format: str
    chunk_bytes: int
    context: ReviewContext
    chunks: list[Chunk]


class Store(DeliveryStore, total=False):
    candidates: dict[str, Any]


class PlainSection(TypedDict):
    name: str
    json: object
    markdown: str


class ViewSection(PlainSection, total=False):
    numbered: str  # the markdown with line numbers, for a section that prints diff text


class GitError(Exception):
    """A git subprocess failed, or could not be started."""

    def __init__(self, command: str, detail: str) -> None:
        super().__init__(f"{command}: {detail}")
        self.command = command
        self.detail = detail


class InputError(Exception):
    """An argument or store the script cannot use; reported on stderr, exit 2."""


class OutOfOrder(Exception):
    """A search step whose earlier step is missing; reported on stdout, exit 1."""


def start_git(
    arguments: list[str], cwd: Optional[str] = None, env: Optional[dict[str, str]] = None
) -> tuple[str, subprocess.CompletedProcess[str]]:
    """Run git and return the printable command with its completed process."""
    command = [
        "git",
        "-c",
        "core.quotepath=false",
        "-c",
        "diff.noprefix=false",
        "-c",
        "diff.mnemonicPrefix=false",
        "-c",
        "diff.srcPrefix=a/",
        "-c",
        "diff.dstPrefix=b/",
        *arguments,
    ]
    printable = " ".join(command)
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            env=env,
        )
    except OSError as error:
        raise GitError(printable, str(error)) from error
    # Decoded here, because text mode would turn a lone carriage return into a line of its own.
    stdout, stderr = (output.decode("utf-8", errors="replace").replace("\r\n", "\n") for output in (completed.stdout, completed.stderr))
    return printable, subprocess.CompletedProcess(command, completed.returncode, stdout, stderr)


def run_git(arguments: list[str], cwd: Optional[str] = None, env: Optional[dict[str, str]] = None) -> str:
    printable, completed = start_git(arguments, cwd, env)
    if completed.returncode != 0:
        raise GitError(printable, completed.stderr.strip() or "exited non-zero")
    return completed.stdout


def git_answers(arguments: list[str], cwd: Optional[str] = None) -> bool:
    """Run a git predicate: True on exit 0, False on exit 1, GitError otherwise."""
    printable, completed = start_git(arguments, cwd)
    if completed.returncode in (0, 1):
        return completed.returncode == 0
    raise GitError(
        printable, completed.stderr.strip() or f"exited {completed.returncode}"
    )


def literal_pathspec(path: str) -> str:
    """Wrap a repo-relative path so git treats it literally, from the top level."""
    return f":(top,literal){path}"


def parse_name_status(output: str) -> list[tuple[str, Optional[str], str]]:
    """Split `git diff --name-status -M -z` into (status, old path, path)."""
    fields = output.split("\0")
    entries: list[tuple[str, Optional[str], str]] = []
    index = 0
    while index < len(fields):
        status = fields[index]
        index += 1
        if not status:
            continue
        if status[0] in ("R", "C") and index + 1 < len(fields):
            entries.append((status[0], fields[index], fields[index + 1]))
            index += 2
        elif index < len(fields):
            entries.append((status[0], None, fields[index]))
            index += 1
    return entries


def parse_numstat(output: str) -> dict[str, tuple[str, str]]:
    """Map each path at head to its (insertions, deletions) from `--numstat -z`."""
    fields = output.split("\0")
    stats: dict[str, tuple[str, str]] = {}
    index = 0
    while index < len(fields):
        record = fields[index]
        index += 1
        if not record:
            continue
        parts = record.split("\t")
        if len(parts) < 3:
            continue
        insertions, deletions, path = parts[0], parts[1], parts[2]
        if path == "" and index + 1 < len(fields):
            path = fields[index + 1]
            index += 2
        stats[path] = (insertions, deletions)
    return stats


def count_lines_at_head(head: str, path: str, cwd: Optional[str]) -> tuple[int, bool]:
    """Count the lines of `path` at `head`, as `git show <head>:<path> | wc -l`, and whether one more has no newline."""
    entry = run_git(["ls-tree", head, "--", literal_pathspec(path)], cwd)
    if entry.startswith("160000 commit "):
        return 1, False  # The diff represents a gitlink as one Subproject commit line.
    # Bytes, because text mode would turn a lone carriage return into a line of its own.
    command = ["git", "show", f"{head}:{path}"]
    completed = subprocess.run(command, cwd=cwd, capture_output=True)
    if completed.returncode != 0:
        raise GitError(" ".join(command), completed.stderr.decode("utf-8", errors="replace").strip() or "exited non-zero")
    return completed.stdout.count(b"\n"), bool(completed.stdout) and not completed.stdout.endswith(b"\n")


def build_manifest(merge_base: str, head: str, cwd: Optional[str]) -> list[ManifestEntry]:
    revisions = f"{merge_base}...{head}"
    name_status = parse_name_status(
        run_git([*RAW_DIFF, "--name-status", "-M", "-z", revisions], cwd)
    )
    numstat = parse_numstat(run_git([*RAW_DIFF, "--numstat", "-M", "-z", revisions], cwd))
    manifest: list[ManifestEntry] = []
    for status, old_path, path in name_status:
        insertions, deletions = numstat.get(path, ("0", "0"))
        lines, unterminated = (0, False) if status == "D" else count_lines_at_head(head, path, cwd)
        entry: ManifestEntry = {
            "status": status,
            "path": path,
            "old_path": old_path,
            "insertions": insertions,
            "deletions": deletions,
            "new": status == "A",
            "lines": lines,
        }
        if unterminated:
            entry["unterminated"] = True
        manifest.append(entry)
    return manifest


def strip_prefix(field: str) -> Optional[str]:
    """Turn a `--- a/path` or `+++ b/path` field into a path, or None for /dev/null."""
    field = field.split("\t")[0]
    if field == "/dev/null":
        return None
    if len(field) > 1 and field[1] == "/":
        return field[2:]
    return field


def parse_diff(diff_text: str) -> list[FileDiff]:
    """Collect each file's paths and hunk headers from a unified diff."""
    files: list[FileDiff] = []
    current: Optional[FileDiff] = None
    in_header = False
    for line in diff_text.split("\n"):
        if line.startswith("diff --git "):
            current = {"old_path": None, "new_path": None, "hunks": []}
            files.append(current)
            in_header = True
            continue
        if current is None:
            continue
        if in_header and line.startswith("--- "):
            current["old_path"] = strip_prefix(line[4:])
            continue
        if in_header and line.startswith("+++ "):
            current["new_path"] = strip_prefix(line[4:])
            continue
        match = HUNK_HEADER.match(line)
        if match:
            in_header = False
            base_start = int(match.group(1))
            base_count = 1 if match.group(2) is None else int(match.group(2))
            head_start = int(match.group(3))
            head_count = 1 if match.group(4) is None else int(match.group(4))
            current["hunks"].append(
                {
                    "base_start": base_start,
                    "base_count": base_count,
                    "head_start": head_start,
                    "head_count": head_count,
                    "section": match.group(5).strip(),
                }
            )
    return files


def build_ranges(files: list[FileDiff]) -> list[DiffRange]:
    ranges: list[DiffRange] = []
    for entry in files:
        head_path = entry["new_path"] or entry["old_path"]
        base_path = entry["old_path"] or entry["new_path"]
        for hunk in entry["hunks"]:
            if hunk["head_count"] > 0 and head_path:
                ranges.append(
                    {
                        "path": head_path,
                        "start": hunk["head_start"],
                        "end": hunk["head_start"] + hunk["head_count"] - 1,
                        "side": "head",
                    }
                )
            if hunk["base_count"] > 0 and base_path:
                ranges.append(
                    {
                        "path": base_path,
                        "start": hunk["base_start"],
                        "end": hunk["base_start"] + hunk["base_count"] - 1,
                        "side": "merge-base",
                    }
                )
    return ranges


def build_notes(files: list[FileDiff]) -> list[str]:
    """Name each path whose every hunk header carries no enclosing context.

    A path the diff adds or deletes in full is skipped: its only hunk header is
    empty by construction, and the diff already holds every line of it, so
    there is no enclosing range left to read.
    """
    notes: list[str] = []
    for entry in files:
        if not entry["hunks"]:
            continue
        if entry["old_path"] is None or entry["new_path"] is None:
            continue
        if any(hunk["section"] for hunk in entry["hunks"]):
            continue
        path = entry["new_path"] or entry["old_path"]
        notes.append(
            f"note: no function context for {path}; read enclosing ranges by hand"
        )
    return notes


def note_path(note: str) -> Optional[str]:
    """The path a note is about, or None for one about the whole diff."""
    match = NOTE_LINE.match(note) or HIDDEN_NOTE.match(note)
    return match["path"] if match else None


def notes_for(notes: list[str], paths: set[str]) -> list[str]:
    """Keep the notes that name one of `paths` or cover the whole diff."""
    return [note for note in notes if note == PLAIN_CONTEXT_NOTE or note_path(note) in paths]


def blob_kind(blob: str, cwd: Optional[str]) -> Optional[BlobKind]:
    """What a blob holds, or None when that side is absent, empty or not a file."""
    completed = subprocess.run(["git", "cat-file", "blob", blob], cwd=cwd, capture_output=True)
    if completed.returncode != 0 or not completed.stdout:
        return None
    if completed.stdout.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    return "binary" if b"\0" in completed.stdout else "text"


def read_command(kinds: dict[str, Optional[BlobKind]]) -> str:
    """A bash or zsh command that prints a change's text as UTF-8, compared when both sides are text."""
    sides = [f"git cat-file blob {blob}" + (" | iconv -f UTF-16 -t UTF-8" if kind == "utf-16" else "")
             for blob, kind in kinds.items() if kind in ("text", "utf-16")]
    return sides[0] if len(sides) == 1 else f"diff -u <({sides[0]}) <({sides[1]})"


def binary_header(text: str) -> Optional[str]:
    """What precedes `Binary files ... differ` in a block, or None for a block with a patch."""
    marker = BINARY_LINE.search(text)
    return text[:marker.start()] if marker else None


def hidden_note(path: str, command: str) -> str:
    return f"note: no patch for {path}; read the omitted text with `{command}`. If you don't read it, list the file as `unreviewed`."


def find_hidden_text(blocks: list[DiffBlock], cwd: Optional[str]) -> tuple[dict[str, DiffBlock], list[str]]:
    """Find text that Git reports as binary: blocks with a readable patch by header, and a note for each without one.

    An attribute such as `-diff`, a driver's `binary` setting or `core.bigFileThreshold`
    hides text this way, and so does the NUL byte in most UTF-16 text. A file whose content
    is binary keeps Git's line.
    """
    readable: dict[str, DiffBlock] = {}
    notes: list[str] = []
    for block in blocks:
        header = binary_header(block["text"])
        index = INDEX_LINE.search(header) if header else None
        if header is None or index is None:
            continue
        kinds = {blob: blob_kind(blob, cwd) for blob in index.groups()}
        present = {kind for kind in kinds.values() if kind}
        if present == {"text"}:
            readable[header] = block
        elif present - {"binary"}:
            notes.append(hidden_note(block["path"], read_command(kinds)))
    return readable, notes


def pathspec_batches(hidden: dict[str, DiffBlock]) -> Iterator[dict[str, DiffBlock]]:
    """Split hidden files into groups whose names fit one command. Both names of a rename share a block, so they stay together."""
    batch: dict[str, DiffBlock] = {}
    size = 0
    for header, block in hidden.items():
        length = sum(len(literal_pathspec(name).encode("utf-8")) + 1 for name in (block["old_path"], block["path"]) if name)
        if batch and size + length > PATHSPEC_BYTES:
            yield batch
            batch, size = {}, 0
        batch[header] = block
        size += length
    if batch:
        yield batch


def text_command(blocks: Iterable[DiffBlock], options: tuple[str, ...], revisions: str) -> list[str]:
    names = dict.fromkeys(name for block in blocks for name in (block["old_path"], block["path"]) if name)
    return [*RAW_DIFF, "--text", "-M", *options, revisions, "--", *map(literal_pathspec, names)]


def count_shown_text(manifest: list[ManifestEntry], diff_text: str) -> None:
    """Fill in the line counts Git leaves out for a file it calls binary, from the patch now shown."""
    uncounted = {entry["path"]: entry for entry in manifest if entry["insertions"] == "-"}
    marks: dict[str, str] = {}
    for block in split_blocks(diff_text) if uncounted else []:
        _, hunk, body = block["text"].partition("\n@@ ")
        if hunk and block["path"] in uncounted:
            marks[block["path"]] = marks.get(block["path"], "") + "".join(line[:1] for line in body.split("\n")[1:])
    for path, column in marks.items():
        uncounted[path]["insertions"], uncounted[path]["deletions"] = str(column.count("+")), str(column.count("-"))


def read_diff(revisions: str, bound: Optional[int], cwd: Optional[str]) -> tuple[str, list[str], list[FileDiff]]:
    """Return the diff text to deliver, its notes, and the function-context hunks behind the ranges.

    Function context can multiply a diff several times over, and output past the
    harness's limit reaches the reviewer as a preview. Text that would crowd one
    bounded call falls back to git's usual context.
    """
    plain, function = ("--unified=3",), ("--unified=3", "--function-context")

    def read(options: tuple[str, ...]) -> list[DiffBlock]:
        return split_blocks(run_git([*RAW_DIFF, "-M", *options, revisions], cwd))

    def patches(options: tuple[str, ...]) -> dict[str, str]:
        """The hidden patches by header. A pathspec also matches files below a directory of that name."""
        found: dict[str, str] = {}
        for batch in pathspec_batches(hidden):
            texts = [block["text"] for block in split_blocks(run_git(text_command(batch.values(), options, revisions), cwd))]
            found.update((header, text) for header in batch for text in texts if text.startswith(header))
        return found

    def join(blocks: list[DiffBlock], shown: dict[str, str]) -> str:
        return "".join(shown.get(binary_header(block["text"]) or "", block["text"]) for block in blocks)

    blocks = read(plain)
    hidden, notes = find_hidden_text(blocks, cwd)
    shown = patches(plain)
    for header, block in list(hidden.items()):
        if header not in shown or (bound is not None and len(shown[header].encode("utf-8")) > bound):
            notes.append(hidden_note(block["path"], shlex.join(["git", *text_command([block], plain, revisions)])))
            del hidden[header]
    text = join(read(function), patches(function))
    files = parse_diff(text)
    if bound is None or len(text.encode("utf-8")) <= bound * 6 // 7:
        return text, [*build_notes(files), *notes], files
    return join(blocks, {header: shown[header] for header in hidden}), [PLAIN_CONTEXT_NOTE, *notes], files


def build_history(
    merge_base: str, manifest: list[ManifestEntry], cwd: Optional[str]
) -> list[HistoryEntry]:
    """List up to three commits before the merge-base for each changed path."""
    history: list[HistoryEntry] = []
    for entry in manifest:
        path = entry["old_path"] or entry["path"]
        output = run_git(
            [
                "log",
                "-3",
                "--format=%h %ad %s",
                "--date=short",
                merge_base,
                "--",
                literal_pathspec(path),
            ],
            cwd,
        )
        history.append(
            {"path": path, "commits": [line for line in output.splitlines() if line]}
        )
    return history


def build_conditions(
    head: str,
    prior_head: str,
    base_ref: Optional[str],
    cwd: Optional[str],
) -> dict[str, str]:
    """Report the three delta conditions without deciding on them."""
    _, probe = start_git(["cat-file", "-e", f"{prior_head}^{{commit}}"], cwd)
    reachable = probe.returncode == 0
    ancestor = reachable and git_answers(
        ["merge-base", "--is-ancestor", prior_head, head], cwd
    )
    if base_ref is None:
        merge_base_unchanged = "unknown (no --base-ref)"
    elif not reachable:
        merge_base_unchanged = "no"
    else:
        pinned = run_git(["merge-base", base_ref, prior_head], cwd).strip()
        current = run_git(["merge-base", base_ref, head], cwd).strip()
        merge_base_unchanged = "yes" if pinned == current else "no"
    return {
        "ancestor": "yes" if ancestor else "no",
        "merge-base-unchanged": merge_base_unchanged,
        "prior-head-reachable": "yes" if reachable else "no",
    }


def build_overlap(
    delta_files: list[FileDiff], full_ranges: list[DiffRange]
) -> list[Overlap]:
    """Pair each delta hunk's head range with the full-diff head ranges it touches.

    A hunk with no head-side lines (a whole-file deletion) is reported as the
    single line its header names, so every delta hunk yields exactly one entry.
    """
    head_ranges = [item for item in full_ranges if item["side"] == "head"]
    overlap: list[Overlap] = []
    for entry in delta_files:
        path = entry["new_path"] or entry["old_path"]
        if not path:
            continue
        for hunk in entry["hunks"]:
            start = hunk["head_start"]
            end = start + max(hunk["head_count"], 1) - 1
            matches: list[Span] = [
                {"path": item["path"], "start": item["start"], "end": item["end"]}
                for item in head_ranges
                if item["path"] == path and item["start"] <= end and start <= item["end"]
            ]
            overlap.append({"path": path, "start": start, "end": end, "overlaps": matches})
    return overlap


def build_delta(
    head: str,
    prior_head: str,
    base_ref: Optional[str],
    full_ranges: list[DiffRange],
    cwd: Optional[str],
    bound: Optional[int] = None,
) -> Delta:
    conditions = build_conditions(head, prior_head, base_ref, cwd)
    delta: Delta = {
        "prior_head": prior_head,
        "base_ref": base_ref,
        "conditions": conditions,
        "manifest": [],
        "diff": "",
        "notes": [],
        "overlap": [],
    }
    if conditions["prior-head-reachable"] != "yes":
        return delta
    diff_text, notes, files = read_diff(f"{prior_head}...{head}", bound, cwd)
    delta["manifest"] = build_manifest(prior_head, head, cwd)
    count_shown_text(delta["manifest"], diff_text)
    delta["diff"] = diff_text
    delta["notes"] = notes
    delta["overlap"] = build_overlap(files, full_ranges)
    return delta


# --- Per-file blocks and bounded chunks -------------------------------------


def unquote_git_path(token: str) -> str:
    """Decode the C-style quoting git applies to paths with `"`, `\\`, or controls."""
    if not (len(token) >= 2 and token.startswith('"') and token.endswith('"')):
        return token
    body = token[1:-1]
    simple = {
        "n": b"\n", "t": b"\t", "r": b"\r", "\\": b"\\", '"': b'"',
        "a": b"\a", "b": b"\b", "f": b"\f", "v": b"\v",
    }
    result = bytearray()
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\":
            result += char.encode("utf-8")
            index += 1
            continue
        index += 1
        if index >= len(body):
            result += b"\\"
            break
        escape = body[index]
        octal = re.match(r"[0-7]{1,3}", body[index:index + 3])
        if escape in simple:
            result += simple[escape]
            index += 1
        elif octal:
            result.append(int(octal.group(0), 8) & 0xFF)
            index += len(octal.group(0))
        else:
            result += escape.encode("utf-8")
            index += 1
    return result.decode("utf-8", errors="replace")


def strip_side(token: str) -> str:
    """Drop the one-character `a/` or `b/` prefix git puts on a header path."""
    if len(token) > 1 and token[1] == "/":
        return token[2:]
    return token


def split_diff_git_line(line: str) -> tuple[Optional[str], Optional[str]]:
    """Recover (old path, new path) from a `diff --git a/X b/Y` line.

    Unquoted paths may contain spaces, so the line is solved symmetrically:
    when both halves name the same path (every non-rename block), the split
    point is fixed by the line's length. Quoted paths are tokenized. A rename
    with unquoted, unequal paths is left to the `rename from`/`rename to` lines.
    """
    rest = line[len("diff --git "):]
    if rest.startswith('"'):
        tokens: list[str] = []
        index = 0
        while index < len(rest):
            if rest[index] == '"':
                end = index + 1
                while end < len(rest) and rest[end] != '"':
                    end += 2 if rest[end] == "\\" else 1
                tokens.append(unquote_git_path(rest[index:end + 1]))
                index = end + 2
            else:
                end = rest.find(" ", index)
                end = len(rest) if end < 0 else end
                tokens.append(rest[index:end])
                index = end + 1
        if len(tokens) == 2:
            return strip_side(tokens[0]), strip_side(tokens[1])
        return None, None
    if len(rest) >= 5 and (len(rest) - 5) % 2 == 0:
        half = (len(rest) - 5) // 2
        left, separator, right = rest[: 2 + half], rest[2 + half], rest[3 + half:]
        if separator == " " and left[1:2] == "/" and right[1:2] == "/" and left[2:] == right[2:]:
            return left[2:], right[2:]
    return None, None


def identify_block(text: str) -> tuple[Optional[str], Optional[str]]:
    """Name a block's (old path, new path) from its extended header."""
    lines = text.split("\n")
    old_path, new_path = split_diff_git_line(lines[0])
    rename_from: Optional[str] = None
    rename_to: Optional[str] = None
    for line in lines[1:]:
        if line.startswith(("--- ", "+++ ", "@@ ", "Binary files ", "GIT binary patch")):
            break
        for prefix in ("rename from ", "copy from "):
            if line.startswith(prefix):
                rename_from = unquote_git_path(line[len(prefix):])
        for prefix in ("rename to ", "copy to "):
            if line.startswith(prefix):
                rename_to = unquote_git_path(line[len(prefix):])
    if rename_from is not None and rename_to is not None:
        return rename_from, rename_to
    return old_path, new_path


def split_blocks(diff_text: str) -> list[DiffBlock]:
    """Split a diff into per-file blocks whose texts concatenate back to it.

    Each block carries its head path (`path`), the old path of a rename, its
    verbatim text, and its byte offset and length in the UTF-8 encoding of the
    whole diff. Text before the first `diff --git` line (git emits none) is
    kept as a `(preamble)` block so no byte is lost.
    """
    if not diff_text:
        return []
    starts = [match.start() for match in re.finditer(r"^diff --git ", diff_text, re.MULTILINE)]
    if not starts or starts[0] != 0:
        starts.insert(0, 0)
    blocks: list[DiffBlock] = []
    offset = 0
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(diff_text)
        text = diff_text[start:end]
        if text.startswith("diff --git "):
            old_path, new_path = identify_block(text)
            path = new_path or old_path or text.split("\n", 1)[0][len("diff --git "):]
            rename = old_path if (old_path and new_path and old_path != new_path) else None
        else:
            path, rename = "(preamble)", None
        length = len(text.encode("utf-8"))
        blocks.append(
            {"path": path, "old_path": rename, "text": text, "offset": offset, "bytes": length}
        )
        offset += length
    return blocks


def chunk_lines(text: str, chunk_bytes: int) -> list[tuple[int, int, int, bool]]:
    """Cut text into chunks within the bound: (start line, end line, bytes, oversized).

    A line longer than the bound is cut between characters into chunks that share
    its number; every other chunk holds as many whole lines as fit. The flag is
    false in new stores and kept for ones that hold a longer line whole. Line numbers are 1-based
    within the text. Lines are `\n`-terminated, the splitting `split_blocks` and
    `identify_block` use: a form feed or a Unicode line break inside a diff line
    is text, not a boundary.
    """
    lines = re.findall(r"[^\n]*\n|[^\n]+$", text)
    chunks: list[tuple[int, int, int, bool]] = []
    start, size, count = 1, 0, 0
    for number, line in enumerate(lines, 1):
        length = len(line.encode("utf-8"))
        if length > chunk_bytes:
            if count:
                chunks.append((start, number - 1, size, False))
            part = 0
            for character in line:
                width = len(character.encode("utf-8"))
                if part and part + width > chunk_bytes:
                    chunks.append((number, number, part, False))
                    part = 0
                part += width
            chunks.append((number, number, part, False))
            start, size, count = number + 1, 0, 0
            continue
        if count and size + length > chunk_bytes:
            chunks.append((start, number - 1, size, False))
            start, size, count = number, 0, 0
        size += length
        count += 1
    if count:
        chunks.append((start, len(lines), size, False))
    return chunks


def build_chunks(section: DiffSection, diff_text: str, chunk_bytes: int) -> list[Chunk]:
    """Inventory one diff section: every block cut into bounded chunks."""
    records: list[Chunk] = []
    for block in split_blocks(diff_text):
        # A quarter of the bound leaves room for the longest pair of code fences a chunk can need.
        pieces = chunk_lines(block["text"], max(1, chunk_bytes // 4))
        cursor = block["offset"]
        for index, (start_line, end_line, size, _) in enumerate(pieces, 1):
            records.append(
                {
                    "section": section,
                    "path": block["path"],
                    "old_path": block["old_path"],
                    "index": index,
                    "count": len(pieces),
                    "start_line": start_line,
                    "end_line": end_line,
                    "offset": cursor,
                    "bytes": size,
                    "oversized": size > chunk_bytes,
                    "consumed": False,
                }
            )
            cursor += size
    return records


def section_text(context: Mapping[str, object], section: DiffSection) -> str:
    source = context if section == "diff" else context.get("delta")
    if source is None:
        return ""
    text = source.get("diff") if isinstance(source, dict) else None
    if not isinstance(text, str):
        raise InputError(f"expected stored {section} text")
    return text


def section_manifest(context: ReviewContext, section: DiffSection) -> list[ManifestEntry]:
    if section == "diff":
        return context["manifest"]
    delta = context.get("delta")
    return [] if delta is None else delta["manifest"]


def validate_manifest(rows: object, section: DiffSection) -> None:
    if not isinstance(rows, list):
        raise InputError(f"expected a {section} manifest array")
    for i, row in enumerate(rows):
        if (not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("status", "path", "insertions", "deletions"))
                or "old_path" not in row or not isinstance(row["old_path"], (str, type(None)))
                or type(row.get("lines")) is not int or not isinstance(row.get("new"), bool)):
            raise InputError(f"invalid {section} manifest entry at index {i}")


def chunk_text(section_bytes: bytes, chunk: Chunk) -> str:
    try:
        return section_bytes[chunk["offset"]: chunk["offset"] + chunk["bytes"]].decode("utf-8")
    except UnicodeDecodeError as error:
        raise InputError(f"invalid UTF-8 boundary for {chunk_label(chunk)}") from error


def resolve_selection(
    selections: list[str],
    manifest: list[ManifestEntry],
    block_paths: list[str],
    section: DiffSection,
    revisions: str,
) -> list[str]:
    """Map literal `--path` values to block paths, in block order, or raise.

    A value must equal a manifest path or a rename's old path byte for byte;
    nothing is globbed, and nothing is treated as an option.
    """
    by_path = {entry["path"]: entry["path"] for entry in manifest}
    by_old = {entry["old_path"]: entry["path"] for entry in manifest if entry["old_path"]}
    known = set(block_paths)
    chosen: list[str] = []
    for value in selections:
        target = by_path.get(value) or by_old.get(value)
        if target is None and value in known:
            target = value
        if target is None:
            raise InputError(
                f"unknown path `{value}`: not a path or old path in the {section} "
                f"manifest for {revisions}; selections are literal, not patterns"
            )
        if target not in chosen:
            chosen.append(target)
    order = {path: position for position, path in enumerate(block_paths)}
    return sorted(chosen, key=lambda path: order.get(path, len(order)))


# --- Rendering ---------------------------------------------------------------


def fence_for(text: str) -> str:
    """Return a backtick fence longer than any backtick run the text contains."""
    longest = 0
    run = 0
    for character in text:
        if character == "`":
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return "`" * max(3, longest + 1)


def render_manifest_line(entry: ManifestEntry) -> str:
    rename = f" <- {entry['old_path']}" if entry["old_path"] else ""
    return (
        f"{entry['status']} {entry['path']}{rename} "
        f"+{entry['insertions']} -{entry['deletions']} "
        f"new={'yes' if entry['new'] else 'no'} lines={entry['lines']}"
    )


def render_diff_section(name: str, diff_text: str, notes: list[str]) -> str:
    diff_fence = fence_for(diff_text)
    section = f"## {name}\n\n{diff_fence}diff\n{diff_text.rstrip(chr(10))}\n{diff_fence}"
    if notes:
        section += "\n\n" + "\n".join(notes)
    return section


@functools.lru_cache(maxsize=2)
def line_labels(diff_text: str) -> dict[int, str]:
    """Map each hunk line's byte offset to its number: at the head, or in the old version with a `b` for a deleted line."""
    labels: dict[int, str] = {}
    offset = base = head = width = 0  # width 0 means outside a hunk
    for row in diff_text.split("\n"):
        hunk = HUNK_HEADER.match(row)
        mark = row[:1]
        if hunk:
            base, head = int(hunk[1]), int(hunk[3])
            width = len(str(max(base + int(hunk[2] or 1), head + int(hunk[4] or 1)))) + 1
        elif mark not in (" ", "", "+", "-", "\\"):
            width = 0  # the next file's header
        elif width:
            label = "" if mark == "\\" else f"b{base}" if mark == "-" else str(head)
            labels[offset] = f"{label:>{width}} "
            base += mark not in ("+", "\\")
            head += mark not in ("-", "\\")
        offset += len(row.encode("utf-8")) + 1
    return labels


def number_lines(diff_text: str, chunks: list[Chunk]) -> str:
    """The text of `chunks` with line numbers. A line cut between two chunks has its number where it starts."""
    labels, data = line_labels(diff_text), diff_text.encode("utf-8")
    shown: list[str] = []
    for chunk in chunks:
        offset = chunk["offset"]
        for row in re.findall(r"[^\n]*\n|[^\n]+", chunk_text(data, chunk)):
            shown.append(labels.get(offset, "") + row)
            offset += len(row.encode("utf-8"))
    return "".join(shown)


def render_verbatim_diff_section(name: str, diff_text: str, notes: list[str]) -> str:
    """Fence diff text without trimming it, so chunks concatenate exactly."""
    diff_fence = fence_for(diff_text)
    terminator = "" if diff_text.endswith("\n") or not diff_text else "\n"
    section = f"## {name}\n\n{diff_fence}diff\n{diff_text}{terminator}{diff_fence}"
    trailer = list(notes)
    if terminator:
        trailer.append("note: the text above has no trailing newline; one was added before the fence")
    if trailer:
        section += "\n\n" + "\n".join(trailer)
    return section


def render_overlap_lines(overlap: list[Overlap]) -> list[str]:
    lines: list[str] = []
    for item in overlap:
        prefix = f"{item['path']}:{item['start']}-{item['end']} overlaps "
        if not item["overlaps"]:
            lines.append(prefix + "none")
        for match in item["overlaps"]:
            lines.append(prefix + f"{match['path']}:{match['start']}-{match['end']}")
    return lines


def render_delta(delta: Delta) -> list[str]:
    conditions_body = "\n".join(
        f"{name}: {value}" for name, value in delta["conditions"].items()
    )
    manifest_body = "\n".join(render_manifest_line(entry) for entry in delta["manifest"])
    overlap_body = "\n".join(render_overlap_lines(delta["overlap"]))
    return [
        f"## delta-conditions\n\n```\n{conditions_body}\n```",
        f"## delta-manifest\n\n```\n{manifest_body}\n```",
        render_diff_section("delta-diff", delta["diff"], delta["notes"]),
        f"## delta-overlap\n\n```\n{overlap_body}\n```",
    ]


def render_markdown(context: ReviewContext) -> str:
    manifest_body = "\n".join(
        render_manifest_line(entry) for entry in context["manifest"]
    )
    range_body = "\n".join(
        f"{item['path']}:{item['start']}-{item['end']} @{item['side']}"
        for item in context["ranges"]
    )
    history_body = "\n".join(
        f"{entry['path']}: {commit}"
        for entry in context["history"]
        for commit in entry["commits"]
    )
    sections = [
        f"## manifest\n\n```\n{manifest_body}\n```",
        render_diff_section("diff", context["diff"], context["notes"]),
        f"## ranges\n\n```\n{range_body}\n```",
        f"## history\n\n```\n{history_body}\n```",
    ]
    if context.get("delta") is not None:
        sections.extend(render_delta(context["delta"]))
    if "snapshot" in context:
        sections.insert(0, snapshot_section(context["snapshot"])["markdown"])
    return "\n\n".join(sections) + "\n"


def fenced(name: str, lines: list[str]) -> str:
    return f"## {name}\n\n```\n" + "\n".join(lines) + "\n```"


def chunk_label(chunk: Chunk) -> str:
    return f"{chunk['path']}#{chunk['index']}/{chunk['count']}"


def render_chunk_line(chunk: Chunk) -> str:
    status = "consumed" if chunk["consumed"] else "missing"
    if chunk["oversized"]:
        status += " oversized"
    return (
        f"{chunk['section']} {chunk_label(chunk)} "
        f"lines={chunk['start_line']}-{chunk['end_line']} bytes={chunk['bytes']} {status}"
    )


def coverage_line(section: DiffSection, chunks: list[Chunk], list_missing: bool) -> str:
    """Sum a section's chunk states; name the missing ones only when they are not listed above."""
    total = len(chunks)
    consumed = sum(1 for chunk in chunks if chunk["consumed"])
    state = "complete" if consumed == total else "incomplete"
    line = f"{section} coverage: {state} ({consumed}/{total} chunks consumed)"
    if consumed != total and list_missing:
        missing = [chunk_label(chunk) for chunk in chunks if not chunk["consumed"]]
        shown = " ".join(missing[:20])
        more = f" and {len(missing) - 20} more" if len(missing) > 20 else ""
        line += f"; missing: {shown}{more}"
    return line


def chunks_section(
    chunks: list[Chunk], sections: tuple[DiffSection, ...], paths: Optional[list[str]], totals_only: bool = False
) -> ViewSection:
    """The `## chunks` inventory, restricted to `paths` when given, or its coverage lines alone."""
    lines: list[str] = []
    shown: list[Chunk] = []
    coverage: dict[str, str] = {}
    for section in sections:
        section_chunks = [chunk for chunk in chunks if chunk["section"] == section]
        for chunk in section_chunks:
            if not totals_only and (paths is None or chunk["path"] in paths):
                lines.append(render_chunk_line(chunk))
                shown.append(chunk)
        summary = coverage_line(section, section_chunks, list_missing=paths is not None)
        lines.append(summary)
        coverage[section] = summary
    return {
        "name": "chunks",
        "json": {"chunks": shown, "coverage": coverage},
        "markdown": fenced("chunks", lines),
    }


def selection_section(manifest: list[ManifestEntry], paths: list[str], total: int) -> ViewSection:
    entries = [entry for entry in manifest if entry["path"] in paths]
    lines = [render_manifest_line(entry) for entry in entries]
    listed = {entry["path"] for entry in entries}
    lines.extend(f"? {path} (no manifest entry)" for path in paths if path not in listed)
    lines.append(f"unselected: {total - len(entries)} of {total} manifest paths")
    return {"name": "selection", "json": entries, "markdown": fenced("selection", lines)}


def withheld_section(name: str, message: str) -> ViewSection:
    return {"name": name, "json": {"withheld": message}, "markdown": f"## {name}\n\n{message}"}


def diff_section(name: str, text: str, notes: list[str], numbered: Optional[str] = None) -> ViewSection:
    section: ViewSection = {
        "name": name,
        "json": {"text": text, "notes": notes},
        "markdown": render_verbatim_diff_section(name, text, notes),
    }
    if numbered:
        section["numbered"] = render_verbatim_diff_section(name, numbered, [NUMBERS_NOTE, *notes])
    return section


def render_view(sections: list[ViewSection], as_json: bool) -> str:
    if as_json:
        return json.dumps(
            {section["name"]: section["json"] for section in sections},
            ensure_ascii=False,
            indent=2,
        ) + "\n"
    return "\n\n".join(section["markdown"] for section in sections) + "\n"


def render_numbered(sections: list[ViewSection], as_json: bool, bound: int, tail: str = "") -> str:
    """The Markdown view with line numbers in its diffs, or without them when they would pass the bound."""
    plain = render_view(sections, as_json) + tail
    if as_json:
        return plain
    numbered = "\n\n".join(section.get("numbered", section["markdown"]) for section in sections) + "\n" + tail
    return numbered if len(numbered.encode("utf-8")) <= bound else plain


# --- Context and store -------------------------------------------------------


def snapshot_worktree() -> Snapshot:
    """Capture working files without changing the user's index or refs."""
    try:
        root = run_git(["rev-parse", "--show-toplevel"]).strip()
        source = run_git(["rev-parse", "--verify", "HEAD^{commit}"], root).strip()
        with tempfile.TemporaryDirectory(prefix="review-code-index-") as directory:
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(directory, "index"))
            run_git(["read-tree", source], root, env)
            run_git(["add", "-A", "--", "."], root, env)
            tree = run_git(["write-tree"], root, env).strip()
            dirty_submodules = []
            for entry in run_git(["ls-files", "--stage", "-z"], root, env).split("\0"):
                if not entry.startswith("160000 "):
                    continue
                path = entry.split("\t", 1)[1]
                checkout = os.path.join(root, path)
                if os.path.exists(os.path.join(checkout, ".git")) and run_git(
                    ["status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none"], checkout,
                    dict(os.environ, GIT_OPTIONAL_LOCKS="0")
                ).strip():
                    dirty_submodules.append(path)
            if run_git(["rev-parse", "HEAD"], root).strip() != source:
                raise InputError("HEAD moved while snapshotting; retry against the new branch head")
            head = run_git([
                "commit-tree", tree, "-p", source,
                "-m", f"review-code snapshot source={source}",
            ], root, env).strip()
        return {"head": head, "tree": tree, "source_head": source,
                "parent": source, "chain": "first",
                "dirty_submodules": dirty_submodules}
    except (GitError, InputError, OSError) as error:
        raise InputError(f"snapshot-failed: {error}") from error


def snapshot_section(snapshot: Snapshot) -> ViewSection:
    return {"name": "snapshot", "json": snapshot,
            "markdown": fenced("snapshot", [f"{key}: {value}" for key, value in snapshot.items()])}


def resolve_commit(ref: str, cwd: Optional[str] = None) -> str:
    """Resolve a ref or SHA to its full 40-hex commit SHA."""
    return run_git(["rev-parse", "--verify", f"{ref}^{{commit}}"], cwd).strip()


def repository_name(address: str) -> Optional[str]:
    """Return the last two path parts of a remote address, or None for any other form.

    Git's own split decides what is path, so no login, host or port can reach the
    name. A path holding URL punctuation, even percent-encoded, may carry a
    misplaced login, a token or another address, so it gives no name.
    """
    if not re.fullmatch(r"[!-~]+", address):
        return None
    remote = REMOTE_ADDRESS.fullmatch(address)
    if remote is None:
        return None
    parts = remote["path"].rstrip("/").removesuffix("/.git").removesuffix(".git").split("/")
    decoded = [unquote(part) for part in parts]
    if any(URL_PUNCTUATION.search(part) for part in decoded):
        return None
    if len(parts) < 2 or any(part in ("", ".", "..") for part in decoded[-2:]):
        return None
    return "/".join(parts[-2:])


def infer_repository(cwd: Optional[str] = None) -> Optional[str]:
    """Return `owner/name` from the `origin` address when it has one, else None."""
    # Bytes, because text mode would fold a trailing carriage return into Git's newline.
    completed = subprocess.run(["git", "remote", "get-url", "origin"], cwd=cwd, capture_output=True)
    if completed.returncode != 0:
        return None
    return repository_name(completed.stdout.removesuffix(b"\n").decode("utf-8", errors="replace"))


def build_commit_messages(merge_base: str, real_head: str, cwd: Optional[str] = None) -> str:
    """Real commit messages between merge-base and real_head, chronological."""
    if merge_base == real_head:
        return ""
    return run_git(["log", "--reverse", "--format=%H%n%B", f"{merge_base}..{real_head}"], cwd)


def build_context(
    merge_base: str,
    head: str,
    cwd: Optional[str] = None,
    prior_head: Optional[str] = None,
    base_ref: Optional[str] = None,
    base_sha: Optional[str] = None,
    target: Optional[str] = None,
    source_head: Optional[str] = None,
    bound: Optional[int] = None,
) -> ReviewContext:
    merge_base = resolve_commit(merge_base, cwd)
    head = resolve_commit(head, cwd)
    if prior_head is not None:
        try:
            prior_head = resolve_commit(prior_head, cwd)
        except GitError:
            pass
    manifest = build_manifest(merge_base, head, cwd)
    diff_text, notes, files = read_diff(f"{merge_base}...{head}", bound, cwd)
    count_shown_text(manifest, diff_text)
    ranges = build_ranges(files)
    context: ReviewContext = {
        "merge_base": merge_base,
        "head": head,
        "manifest": manifest,
        "diff": diff_text,
        "notes": notes,
        "ranges": ranges,
        "history": build_history(merge_base, manifest, cwd),
        "commit_messages": build_commit_messages(merge_base, source_head or head, cwd),
    }
    repo = infer_repository(cwd)
    if repo is not None:
        context["repository"] = repo
    if base_sha is not None:
        context["base_sha"] = base_sha
    if base_ref is not None and base_sha is not None:
        context["base_ref"] = base_ref
    if target is not None:
        context["target"] = target
    if prior_head is not None:
        context["delta"] = build_delta(head, prior_head, base_ref, ranges, cwd, bound)
    return context


def context_sections(context: Mapping[str, object]) -> tuple[DiffSection, ...]:
    return SECTIONS if context.get("delta") is not None else SECTIONS[:1]


def make_store(context: ReviewContext, chunk_bytes: int) -> Store:
    chunks: list[Chunk] = []
    for section in context_sections(context):
        chunks.extend(build_chunks(section, section_text(context, section), chunk_bytes))
    return {
        "format": STORE_FORMAT,
        "chunk_bytes": chunk_bytes,
        "context": context,
        "chunks": chunks,
    }


def write_store(path: str, store: Store) -> None:
    """Write the store privately: created 0600, and vetted before any byte lands.

    The store holds the target's complete diff, so a path another local
    user can pre-create must never receive it. The open refuses a symlink
    (`O_NOFOLLOW`), and the descriptor is checked to be an unshared regular file
    this user owns and chmodded 0600 before the file is truncated and written.
    """
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    descriptor = -1
    try:
        descriptor = os.open(path, flags, 0o600)
        info = os.fstat(descriptor)
        owner = getattr(os, "geteuid", None)
        if not stat.S_ISREG(info.st_mode):
            raise InputError(f"cannot write store {path}: not a regular file")
        if owner is not None and info.st_uid != owner():
            raise InputError(
                f"cannot write store {path}: owned by uid {info.st_uid}, not this user"
            )
        if info.st_nlink > 1:
            raise InputError(f"cannot write store {path}: {info.st_nlink} hard links to it")
        os.fchmod(descriptor, stat.S_IRUSR | stat.S_IWUSR)
        os.ftruncate(descriptor, 0)
        handle = os.fdopen(descriptor, "w", encoding="utf-8")
        descriptor = -1
        with handle:
            json.dump(store, handle, ensure_ascii=False)
            handle.write("\n")
    except OSError as error:
        raise InputError(f"cannot write store {path}: {error}") from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def lock_store(path: str) -> TextIO:
    """Hold the store until the process exits, so concurrent reads cannot deliver one chunk twice."""
    try:
        handle = open(path, encoding="utf-8")
        fcntl.flock(handle, fcntl.LOCK_EX)
    except OSError as error:
        raise InputError(f"cannot read store {path}: {error}") from error
    return handle


def load_store(path: str) -> Store:
    try:
        with open(path, encoding="utf-8") as handle:
            store = json.load(handle)
    except (OSError, ValueError) as error:
        raise InputError(f"cannot read store {path}: {error}") from error
    if not isinstance(store, dict) or store.get("format") != STORE_FORMAT:
        raise InputError(f"store {path} is not a {STORE_FORMAT} file")
    context, bound = store.get("context"), store.get("chunk_bytes")
    if not isinstance(context, dict) or type(bound) is not int or bound < 1:
        raise InputError(f"store {path}: expected a context object and a positive chunk_bytes integer")
    validate_chunks(store.get("chunks"), context)
    validate_context(context)
    return cast(Store, store)


def string_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def valid_span(value: object) -> bool:
    return (isinstance(value, dict) and isinstance(value.get("path"), str)
            and type(value.get("start")) is int and type(value.get("end")) is int)


def validate_context(context: Mapping[str, object]) -> None:
    """Check persisted context before passing it to the same renderers as a fresh build."""
    for section in context_sections(context):
        source = context if section == "diff" else context.get("delta")
        if not isinstance(source, dict) or not string_list(source.get("notes")):
            raise InputError(f"expected a list of notes for {section}")
        validate_manifest(source.get("manifest"), section)
    if (not all(isinstance(context.get(k), str) for k in ("merge_base", "head"))
            or not all(isinstance(context[k], str) for k in ("repository", "target", "base_ref", "base_sha", "commit_messages")
                       if k in context)):
        raise InputError("invalid stored revision or target metadata")
    if context.get("execution", "auto") not in EXECUTION:
        raise InputError("invalid stored execution setting")
    history, ranges = context.get("history"), context.get("ranges")
    if not isinstance(history, list) or not all(isinstance(h, dict) and isinstance(h.get("path"), str)
                                                and string_list(h.get("commits")) for h in history):
        raise InputError("invalid stored history")
    if not isinstance(ranges, list) or not all(valid_span(r) and r.get("side") in ("head", "merge-base") for r in ranges):
        raise InputError("invalid stored ranges")
    if "snapshot" in context:
        snap = context["snapshot"]
        if (not isinstance(snap, dict) or not string_list(snap.get("dirty_submodules"))
                or not all(isinstance(snap.get(k), str) for k in ("head", "tree", "source_head", "parent", "chain"))):
            raise InputError("invalid stored snapshot")
    if "delta" in context:
        delta = context["delta"]
        if (not isinstance(delta, dict) or not isinstance(delta.get("prior_head"), str)
                or not isinstance(delta.get("base_ref"), (str, type(None)))
                or not isinstance(delta.get("conditions"), dict)
                or not all(isinstance(v, str) for v in delta["conditions"].values())
                or not isinstance(delta.get("overlap"), list)
                or not all(valid_span(o) and isinstance(o.get("overlaps"), list)
                           and all(valid_span(match) for match in o["overlaps"]) for o in delta["overlap"])):
            raise InputError("invalid stored delta metadata")


def validate_chunks(chunks: object, context: Mapping[str, object]) -> list[Chunk]:
    """Validate stored delivery state before trusting a consumed flag or a byte offset."""
    if not isinstance(chunks, list):
        raise InputError("expected a chunks array")
    lengths = {name: len(section_text(context, name).encode("utf-8")) for name in context_sections(context)}
    offsets = dict.fromkeys(lengths, 0)
    for i, row in enumerate(chunks):
        if (not isinstance(row, dict) or row.get("section") not in SECTIONS
                or row["section"] not in lengths or not isinstance(row.get("path"), str)
                or "old_path" not in row or not isinstance(row["old_path"], (str, type(None)))
                or not all(type(row.get(k)) is int and row[k] > 0 for k in ("index", "count", "start_line", "end_line", "bytes"))
                or type(row.get("offset")) is not int or row["offset"] != offsets[row["section"]]
                or row["index"] > row["count"] or row["start_line"] > row["end_line"]
                or not isinstance(row.get("consumed"), bool) or not isinstance(row.get("oversized"), bool)):
            raise InputError(f"invalid chunk metadata at chunks[{i}]")
        offsets[row["section"]] += row["bytes"]
    if offsets != lengths:
        raise InputError("stored chunks do not cover the complete diff text")
    return cast(list[Chunk], chunks)


def revisions_of(context: ReviewContext, section: DiffSection) -> str:
    """Name the revision range a section's manifest and diff describe."""
    if section == "diff":
        return f"{context['merge_base']}...{context['head']}"
    return f"{context['delta']['prior_head']}...{context['head']}"


def emit_bounded(
    store: Store,
    section: DiffSection,
    chunks: list[Chunk],
    budget: int,
    store_path: str,
    hint: str,
    greedy: bool = False,
    selected: bool = False,
) -> tuple[ViewSection, int]:
    """Print `chunks` of `section` if they fit `budget`, marking them consumed.

    When `greedy` is False (legacy mode), either all chunks fit or the section is
    withheld. When `greedy` is True (--base bootstrap), files whose chunks fit
    are printed and marked consumed while remaining files stay missing in chunks.
    """
    context = store["context"]
    size = sum(chunk["bytes"] for chunk in chunks)
    if size > budget:
        script = shlex.quote(os.path.abspath(__file__))
        read = f"python3 {script} --from {shlex.quote(os.path.abspath(store_path))}{hint}"
        resume = f"{read} --next"
        if greedy:
            section_bytes = section_text(context, section).encode("utf-8")
            by_path: list[tuple[str, list[Chunk]]] = []
            for chunk in chunks:
                if not by_path or by_path[-1][0] != chunk["path"]:
                    by_path.append((chunk["path"], [chunk]))
                else:
                    by_path[-1][1].append(chunk)
            fitted: list[Chunk] = []
            skipped = 0
            remaining = budget
            for _path, pchunks in by_path:
                psize = sum(c["bytes"] for c in pchunks)
                if psize <= remaining:
                    fitted.extend(pchunks)
                    remaining -= psize
                else:
                    skipped += len(pchunks)
            if fitted:
                text = "".join(chunk_text(section_bytes, chunk) for chunk in fitted)
                for chunk in fitted:
                    chunk["consumed"] = True
                paths = {chunk["path"] for chunk in fitted}
                notes_src = context["notes"] if section == "diff" else context["delta"]["notes"]
                notes = list(notes_for(notes_src, paths))
                notes.append(f"note: {skipped} chunk(s) of the diff are not printed yet. Run{times(store, section)}: {resume}")
                return diff_section(section, text, notes, number_lines(section_text(context, section), fitted)), remaining
        message = (
            f"withheld: {size} bytes of {section} across {len(chunks)} chunks exceed the "
            f"{budget}-byte bound left in this call (--chunk-bytes {store['chunk_bytes']}); "
            f"nothing was marked consumed. "
            + (f"Read the selected paths' chunks one at a time: {read} --path=PATH --chunk K. " if selected
               else f"Run{times(store, section)}: {resume}. ") +
            f"`## chunks` lists every chunk"
        )
        source = context["notes"] if section == "diff" else context["delta"]["notes"]
        if PLAIN_CONTEXT_NOTE in source:
            message += f"\n{PLAIN_CONTEXT_NOTE}"
        return withheld_section(section, message), budget
    section_bytes = section_text(context, section).encode("utf-8")
    text = "".join(chunk_text(section_bytes, chunk) for chunk in chunks)
    for chunk in chunks:
        chunk["consumed"] = True
    paths = {chunk["path"] for chunk in chunks}
    if section == "diff":
        notes = notes_for(context["notes"], paths)
    else:
        notes = notes_for(context["delta"]["notes"], paths)
    if chunks and not text.endswith("\n") and chunks[-1]["index"] < chunks[-1]["count"]:
        notes = [*notes, CONTINUES_NOTE]
    return diff_section(section, text, notes, number_lines(section_text(context, section), chunks)), budget - size


def small_sections(context: ReviewContext) -> list[ViewSection]:
    """Every section except the diffs, as view sections."""
    sections: list[ViewSection] = [
        {
            "name": "manifest",
            "json": context["manifest"],
            "markdown": fenced("manifest", [render_manifest_line(e) for e in context["manifest"]]),
        },
        {
            "name": "ranges",
            "json": context["ranges"],
            "markdown": fenced(
                "ranges",
                [f"{i['path']}:{i['start']}-{i['end']} @{i['side']}" for i in context["ranges"]],
            ),
        },
        {
            "name": "history",
            "json": context["history"],
            "markdown": fenced(
                "history",
                [f"{e['path']}: {c}" for e in context["history"] for c in e["commits"]],
            ),
        },
    ]
    if "snapshot" in context:
        sections.insert(0, snapshot_section(context["snapshot"]))
    if "base_sha" in context:
        id_fields: dict[str, str] = {}
        for key in ("target", "base_ref", "base_sha", "merge_base", "head", "repository"):
            if key in context:
                id_fields[key] = context[key]
        commits_text = context.get("commit_messages", "").rstrip("\n")
        sections.insert(0, {
            "name": "commits",
            "json": context.get("commit_messages", ""),
            "markdown": fenced("commits", commits_text.splitlines() if commits_text else ["(none)"]),
        })
        sections.insert(0, {
            "name": "identity",
            "json": id_fields,
            "markdown": fenced("identity", [f"{k}: {v}" for k, v in id_fields.items()]),
        })
    delta = context.get("delta")
    if delta is not None:
        sections.extend(
            [
                {
                    "name": "delta-conditions",
                    "json": delta["conditions"],
                    "markdown": fenced(
                        "delta-conditions", [f"{n}: {v}" for n, v in delta["conditions"].items()]
                    ),
                },
                {
                    "name": "delta-manifest",
                    "json": delta["manifest"],
                    "markdown": fenced(
                        "delta-manifest", [render_manifest_line(e) for e in delta["manifest"]]
                    ),
                },
                {
                    "name": "delta-overlap",
                    "json": delta["overlap"],
                    "markdown": fenced("delta-overlap", render_overlap_lines(delta["overlap"])),
                },
            ]
        )
    return sections


def other_output_bytes(
    sections: list[ViewSection], as_json: bool, chunk_count: int
) -> int:
    """Bytes a bounded build call prints besides its diffs, charged against the bound.

    The inventory is rendered here before the call consumes anything, so allow a
    byte per chunk: `consumed` is one character longer than `missing`, while the
    coverage lines only ever shrink as a section completes.
    """
    return len(render_view(sections, as_json).encode("utf-8")) + chunk_count


def live_view(
    context: ReviewContext,
    selections: list[str],
    store: Optional[Store],
    store_path: Optional[str],
    as_json: bool = False,
    reserve: int = 0,
) -> list[ViewSection]:
    """Render a fresh build with selection and, when stored, the output bound."""
    small = {section["name"]: section for section in small_sections(context)}
    chunks = store["chunks"] if store is not None else []
    sections: list[ViewSection] = [small["manifest"]]
    if "snapshot" in small:
        sections.insert(0, small["snapshot"])
    if "commits" in small:
        sections.insert(0, small["commits"])
    if "identity" in small:
        sections.insert(0, small["identity"])
    diffs: dict[DiffSection, ViewSection] = {}
    chosen_blocks: dict[DiffSection, list[DiffBlock]] = {}
    selected_paths: Optional[list[str]] = None
    for section in context_sections(context):
        text = section_text(context, section)
        blocks = split_blocks(text)
        block_paths = [block["path"] for block in blocks]
        manifest = section_manifest(context, section)
        if selections:
            paths = resolve_selection(
                selections, manifest, block_paths, section, revisions_of(context, section)
            )
            if section == "diff":
                selected_paths = paths
                sections.append(selection_section(manifest, paths, len(manifest)))
            chosen_blocks[section] = [block for block in blocks if block["path"] in paths]
        else:
            chosen_blocks[section] = blocks
    bootstrap = "base_sha" in context and not as_json
    if store is None:
        for section, chosen in chosen_blocks.items():
            notes_source = context["notes"] if section == "diff" else context["delta"]["notes"]
            joined = "".join(block["text"] for block in chosen)
            notes = notes_for(notes_source, {block["path"] for block in chosen})
            diffs[section] = diff_section(section, joined, notes)
    else:
        assert store_path is not None
        # Charge the unbounded sections first: a diff printed under a bound the
        # whole output then blows past would be marked consumed after the
        # harness truncated it, which is the state the inventory exists to rule
        # out. What the rest of the call costs is what the diff cannot have.
        rest = [*sections]
        if not bootstrap:
            rest += [small["ranges"], small["history"]]
        if context.get("delta") is not None:
            rest += [small["delta-conditions"], small["delta-manifest"], small["delta-overlap"]]
        rest.append(chunks_section(chunks, context_sections(context), selected_paths, bootstrap))
        budget = max(0, store["chunk_bytes"] - other_output_bytes(rest, as_json, len(chunks)) - reserve)
        for section, chosen in chosen_blocks.items():
            wanted = {block["path"] for block in chosen}
            section_chunks = [c for c in chunks if c["section"] == section and c["path"] in wanted]
            hint = "" if section == "diff" else f" --section {section}"
            diffs[section], budget = emit_bounded(
                store, section, section_chunks, budget, store_path, hint, greedy=bootstrap and not selections,
                selected=bool(selections),
            )
    sections.append(diffs["diff"])
    if not bootstrap:
        sections.append(small["ranges"])
        sections.append(small["history"])
    if context.get("delta") is not None:
        sections.append(small["delta-conditions"])
        sections.append(small["delta-manifest"])
        sections.append(diffs["delta-diff"])
        sections.append(small["delta-overlap"])
    if store is not None:
        sections.append(chunks_section(chunks, context_sections(context), selected_paths, bootstrap))
    return sections


def next_batch(store: Store, section: DiffSection, as_json: bool) -> tuple[str, list[Chunk]]:
    """Return a bounded prefix of the missing chunks. The caller commits delivery after stdout flushes."""
    if section not in context_sections(store["context"]):
        raise InputError(f"store has no {section} section (built without --prior-head)")
    missing = [c for c in store["chunks"] if c["section"] == section and not c["consumed"]]
    data = section_text(store["context"], section).encode("utf-8")
    output, delivered = pack_batch(store, section, missing, data, as_json)
    if delivered and not as_json:  # the numbers never change which chunks a call delivers
        try:
            numbered, same = pack_batch(store, section, missing, data, False, numbered=True)
        except InputError:
            return output, delivered
        if len(same) == len(delivered):
            return numbered, delivered
    return output, delivered


def pack_batch(
    store: Store, section: DiffSection, missing: list[Chunk], data: bytes, as_json: bool, numbered: bool = False,
    budget: Optional[int] = None,
) -> tuple[str, list[Chunk]]:
    context, budget = store["context"], store["chunk_bytes"] if budget is None else budget
    notes = context["notes"] if section == "diff" else context["delta"]["notes"]
    by_path = {note_path(note): note for note in notes}
    pieces: list[str] = []

    def header(count: int) -> str:
        left = len(missing) - count
        if as_json:
            return f'{{"section":"{section}","remaining":{left},"chunks":['
        return f"## {section} ({left} remaining)\n" + (f"\n{NUMBERS_NOTE}\n\n" if numbered else "")

    separator, trailer = (",", "]}\n") if as_json else ("\n", "")
    used = len(trailer)
    for chunk in missing:
        if used + chunk["bytes"] > budget:
            break
        path = chunk["path"]
        note = by_path.get(path) if chunk["index"] == 1 else None
        text = chunk_text(data, chunk)
        if as_json:
            item = {"path": path, "index": chunk["index"], "count": chunk["count"], "text": text}
            if note:
                item["note"] = note
            piece = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        else:
            shown = [note] if note else []
            if not text.endswith("\n") and chunk["index"] < chunk["count"]:
                shown.append(CONTINUES_NOTE)
            if numbered:
                text = number_lines(section_text(context, section), [chunk])
            piece = render_verbatim_diff_section(chunk_label(chunk), text, shown) + "\n"
        used += len(piece.encode("utf-8")) + (len(separator) if pieces else 0)
        if len(header(len(pieces) + 1)) + used > budget:
            break
        pieces.append(piece)
    if missing and not pieces:
        first = missing[0]
        raise InputError(f"{chunk_label(first)} cannot fit a {budget}-byte batch; read it with "
                         f"--section {section} --path={shlex.quote(first['path'])} --chunk {first['index']}")
    output = header(len(pieces)) + separator.join(pieces) + trailer
    if len(output.encode("utf-8")) > budget:
        raise InputError(f"{budget}-byte bound cannot fit the completion notice for {section}")
    return output, missing[:len(pieces)]


def batches_left(store: Store, section: DiffSection) -> int:
    """Count the Markdown --next calls that would deliver the rest of `section`."""
    missing = [c for c in store["chunks"] if c["section"] == section and not c["consumed"]]
    data = section_text(store["context"], section).encode("utf-8")
    calls = 0
    while missing:
        calls += 1
        try:
            _, delivered = pack_batch(store, section, missing, data, False)
        except InputError:  # an older store's oversized chunk needs its own --chunk read
            delivered = missing[:1]
        missing = missing[len(delivered):]
    return calls


def times(store: Store, section: DiffSection) -> str:
    """Say how often to run --next when one call cannot deliver the rest."""
    calls = batches_left(store, section)
    return f" {calls} times in one message" if calls > 1 else ""


def bounded_output(store: Store, as_json: bool, render: Callable[[int], list[ViewSection]], tail: str = "") -> str:
    """Render a call whose output, labels and escaping included, stays inside the bound.

    `render` prints diff text into the bound less the bytes it is given and marks
    it consumed. Output past the bound may reach the reviewer as a preview, so each
    try starts from the saved delivery state and the last one withholds every diff.
    `tail` follows the view and counts against the bound. Line numbers are added last, if
    they still fit.
    """
    before = [chunk["consumed"] for chunk in store["chunks"]]
    reserve, output = len(tail.encode("utf-8")), ""
    for attempt in range(6):
        for chunk, consumed in zip(store["chunks"], before):
            chunk["consumed"] = consumed
        sections = render(reserve if attempt < 5 else store["chunk_bytes"])
        output = render_view(sections, as_json) + tail
        over = len(output.encode("utf-8")) - store["chunk_bytes"]
        if over <= 0 or before == [chunk["consumed"] for chunk in store["chunks"]]:
            break
        reserve += over
    return render_numbered(sections, as_json, store["chunk_bytes"], tail)


def store_view(
    store: Store,
    store_path: str,
    section: DiffSection,
    selections: list[str],
    chunk_index: Optional[int],
    reserve: int = 0,
) -> list[ViewSection]:
    """Render a bounded read from the store; marks what it prints consumed."""
    context = store["context"]
    if section not in context_sections(context):
        raise InputError(f"store {store_path} has no {section} section (built without --prior-head)")
    chunks = store["chunks"]
    if not selections:
        sections = small_sections(context)
        sections.append(chunks_section(chunks, context_sections(context), None))
        return sections
    text = section_text(context, section)
    block_paths = [block["path"] for block in split_blocks(text)]
    manifest = section_manifest(context, section)
    paths = resolve_selection(selections, manifest, block_paths, section, revisions_of(context, section))
    section_chunks = [c for c in chunks if c["section"] == section and c["path"] in paths]
    if chunk_index is not None:
        available = [c for c in section_chunks if c["index"] == chunk_index]
        if not available:
            count = section_chunks[0]["count"] if section_chunks else 0
            raise InputError(
                f"chunk {chunk_index} is out of range for {paths[0]} in {section}: "
                f"it has {count} chunk(s)"
            )
        section_chunks = available
    hint = "" if section == "diff" else f" --section {section}"
    budget = store["chunk_bytes"] - reserve
    if chunk_index is not None and section_chunks and section_chunks[0]["oversized"]:
        budget = section_chunks[0]["bytes"]  # an older store holds this line whole
    rendered, _ = emit_bounded(store, section, section_chunks, budget, store_path, hint, selected=True)
    sections = [selection_section(manifest, paths, len(manifest)), rendered]
    # The inventory of a very long file would outgrow the one chunk it accompanies.
    long_file = chunk_index is not None and section_chunks[0]["count"] > 60
    sections.append(chunks_section(chunks, (section,), paths, long_file))
    return sections


# --- Search steps ------------------------------------------------------------


def inspection_only(context: Mapping[str, object]) -> str:
    """The inspection rules for `execution=none`, or an empty string for `auto`."""
    return "\n" + candidates.section("Inspection only") if context.get("execution") == "none" else ""


def step_command(path: str, section: DiffSection, letter: str, reader: bool) -> str:
    """The command that records list `letter`, ready to paste."""
    return " ".join(["python3", shlex.quote(os.path.abspath(__file__)), "--from", shlex.quote(os.path.abspath(path)),
                     *(["--section", section] if section != "diff" else []), "--record", letter, *(["--reader"] if reader else [])])


def reader_brief(store: Store, path: str, section: DiffSection, letter: str, part: int) -> str:
    """What a reader needs, with the diff numbered: in one call, or in parts when `git diff` would take as many calls."""
    context, bound = store["context"], store["chunk_bytes"]
    revisions, command = revisions_of(context, section), step_command(path, section, letter, True)
    notes = context["notes"] if section == "diff" else context["delta"]["notes"]
    text = section_text(context, section)
    chunks = [chunk for chunk in store["chunks"] if chunk["section"] == section]

    def whole(diff: str) -> str:
        return candidates.reader_brief(letter, command, diff)

    for shown in (render_verbatim_diff_section(section, number_lines(text, chunks), [NUMBERS_NOTE, *notes]),
                  render_verbatim_diff_section(section, text, notes)):
        if part == 1 and len(whole(shown).encode("utf-8")) <= bound:
            return whole(shown)
    again = command.replace(f"--record {letter}", f"--brief {letter}")

    def first(output: str, count: int) -> str:
        which = "--part 2`" if count == 2 else f"--part K`, for K from 2 to {count}"
        after = [f"note: part 1 of {count}. Print the rest in one message with `{again} {which}"]
        after += [PLAIN_CONTEXT_NOTE] if PLAIN_CONTEXT_NOTE in notes else []
        return whole("\n".join([output, *after]))

    parts: list[str] = []
    left, data = chunks, text.encode("utf-8")
    reserve = len(first("", 999).encode("utf-8"))
    try:
        while left:
            output, delivered = pack_batch(store, section, left, data, False, numbered=True, budget=bound if parts else bound - reserve)
            parts.append(output)
            left = left[len(delivered):]
    except InputError:
        parts = []
    # `git diff` takes one call for the file list and at least one per full output.
    if not parts or len(parts) - 1 > 1 + -(-len(data) // OUTPUT_LIMIT):
        if part > 1:
            raise InputError("this diff has no parts; print it with git diff as the brief says")
        return candidates.large_change_brief(letter, command, shlex.join(["git", *RAW_DIFF, revisions]))
    if part > len(parts):
        raise InputError(f"--part {part} is out of range; the diff has {len(parts)} parts")
    if part > 1:
        return parts[part - 1]
    return first(parts[0], len(parts))


def search_step(store: Store, path: str, section: DiffSection, reader: bool, brief: Optional[str], record: Optional[str],
                part: int = 1) -> tuple[str, int]:
    """Print a brief, append to a list or print both lists; return the reply and the exit code."""
    context = store["context"]
    if section not in context_sections(context):
        raise InputError(f"store {path} has no {section} section (built without --prior-head)")
    if (record or brief) == "B" and not reader and "A" in candidates.missing_lists(store):
        raise OutOfOrder("record list A first; its reply prints brief B")
    if brief:
        if reader:
            return reader_brief(store, path, section, brief, part), 0
        command = step_command(path, section, brief, False)
        other = "B" if brief == "A" else "A"
        entry = candidates.lists_of(store).get(other)
        if entry:
            return candidates.second_search(entry["items"], split_blocks(section_text(context, section)), command, after=other, takeover=True), 0
        return candidates.brief(brief, command), 0
    again, hint = step_command(path, section, "B", False), candidates.section_flag(section)
    if record:
        unread = sum(chunk["section"] == section and not chunk["consumed"] for chunk in store["chunks"])
        if unread and not reader:
            raise OutOfOrder(f"{unread} chunk(s) of {section} are not printed yet; read them with --next{hint} and finish the search before you record")
        before = candidates.missing_lists(store)
        added, problems = candidates.add(store, record, sys.stdin.read(), split_blocks(context["diff"]), section)
        note = f"Recorded {candidates.span(added)}."
        if problems:
            return "\n".join([note, "Not recorded:", *(f"- {problem}" for problem in problems),
                              "Send only the corrected lines with the same command."]) + "\n", 1
        if reader:
            count = len(candidates.lists_of(store)[record]["items"])
            return f"{note} The reviewer reads the list from the store. Reply with `{record}: {count} recorded` and nothing else.\n", 0
        if not before:
            return f"{note} Answer every candidate when you finalize.\n", 0
        if "B" in candidates.missing_lists(store):
            items = candidates.lists_of(store)["A"]["items"]
            return candidates.second_search(items, split_blocks(section_text(context, section)), again, after="A", takeover=False), 0
    missing = candidates.missing_lists(store)
    if missing:
        raise OutOfOrder("\n".join(f"list {name} is not recorded; follow that brief yourself: run this script with "
                                   f"--from {shlex.quote(os.path.abspath(path))}{hint} --brief {name}" for name in missing[:1]))
    return candidates.tighten(store, again) + inspection_only(context), 0


# --- Command line ------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Print the manifest, function-context diff, hunk ranges, and "
        "pre-merge-base history for one target's changes. With --store, "
        "persist the complete context privately and bound each call's diff output; "
        "with --from, read bounded chunks back from that store without touching git.",
    )
    parser.add_argument("--base", help="base ref or SHA; resolves base_sha and merge-base with --head in one call")
    parser.add_argument("--merge-base", help="the pinned merge-base SHA or ref")
    parser.add_argument("--head", help="the pinned head SHA or ref")
    parser.add_argument("--worktree", action="store_true", help="snapshot working files before building context")
    parser.add_argument(
        "--prior-head",
        help="the head the earlier review pinned; adds the delta sections",
    )
    parser.add_argument(
        "--base-ref",
        help="the base branch (e.g. origin/main) that decides merge-base-unchanged",
    )
    parser.add_argument(
        "--path",
        action="append",
        default=[],
        metavar="PATH",
        help="repo-relative path to select, literally; repeatable; --path=PATH for a leading dash",
    )
    parser.add_argument(
        "--store",
        metavar="FILE",
        help="persist the complete context to this private file and bound the output",
    )
    parser.add_argument(
        "--execution",
        choices=EXECUTION,
        help="with --store: `none` runs no project code (default auto)",
    )
    parser.add_argument(
        "--chunk-bytes",
        type=int,
        default=None,
        metavar="N",
        help="the byte bound a stored call's diff text must fit; the build call charges "
        f"its other sections against it first (default {DEFAULT_CHUNK_BYTES}). "
        "Only used with --store: the bound is fixed when the store is written",
    )
    parser.add_argument(
        "--from",
        dest="store_from",
        metavar="FILE",
        help="read from a store written by --store instead of git; never rebuilds the diff",
    )
    parser.add_argument(
        "--section",
        choices=SECTIONS,
        default="diff",
        help="which diff a --from read comes from (default diff)",
    )
    parser.add_argument(
        "--next", action="store_true", help="with --from: batch missing chunks in order within the byte limit"
    )
    parser.add_argument(
        "--chunk",
        type=int,
        metavar="K",
        help="with --from and one --path: print chunk K of that path (1-based)",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit one JSON object instead of Markdown"
    )
    parser.add_argument("--brief", choices=candidates.LETTERS, help="print a search brief; a --store build can add A")
    parser.add_argument("--record", choices=candidates.LETTERS, help="with --from: append the candidate lines on stdin to a list")
    parser.add_argument("--candidates", action="store_true", help="with --from: print both lists and what to check in them")
    parser.add_argument("--reader", action="store_true", help="with --brief or --record: the caller is one of two parallel readers")
    parser.add_argument("--part", type=int, default=1, help=argparse.SUPPRESS)  # a reader's brief names the calls to make
    arguments = parser.parse_args()

    if arguments.next and (not arguments.store_from or arguments.path or arguments.chunk is not None):
        parser.error("--next requires --from and cannot select --path or --chunk")
    steps = [bool(arguments.brief), bool(arguments.record), arguments.candidates]
    if any(steps) and (sum(steps) > 1 or arguments.next or arguments.path or arguments.json):
        parser.error("--brief, --record and --candidates each stand alone")
    if any(steps) and not arguments.store_from and not (arguments.brief == "A" and arguments.store):
        parser.error("--brief, --record and --candidates require --from; only --brief A also joins a --store build")
    if arguments.part < 1 or (arguments.part > 1 and not (arguments.brief and arguments.reader)):
        parser.error("--part requires --brief with --reader")
    if arguments.brief and arguments.prior_head:
        parser.error("with --prior-head, choose the scope first, then run --from with --brief A, adding --section delta-diff for a delta")
    if arguments.reader and not (arguments.store_from and (arguments.brief or arguments.record)):
        parser.error("--reader requires --from with --brief or --record")
    if arguments.chunk_bytes is not None and arguments.chunk_bytes < 1:
        parser.error("--chunk-bytes must be at least 1")
    if arguments.execution and not arguments.store:
        parser.error("Use --execution only with --store. --from reads the saved setting")
    if arguments.worktree and (arguments.head or arguments.store_from):
        parser.error("--worktree cannot be combined with --head or --from")
    if arguments.base and arguments.merge_base:
        parser.error("--base cannot be combined with --merge-base")
    if arguments.chunk is not None and (len(arguments.path) != 1 or not arguments.store_from):
        parser.error("--chunk requires exactly one --path and --from")
    if arguments.store_from:
        if (
            arguments.base or arguments.merge_base or arguments.head or arguments.prior_head or arguments.base_ref
            or arguments.store
        ):
            parser.error("--from cannot be combined with --base, --merge-base, --head, --prior-head, --base-ref, or --store")
        if arguments.chunk_bytes is not None:
            parser.error(
                "--chunk-bytes cannot be combined with --from: the bound and the chunk "
                "offsets were fixed when the store was written, so a smaller bound needs "
                "a rebuild with --store --chunk-bytes N"
            )
    else:
        if not arguments.worktree and (not (arguments.merge_base or arguments.base) or not arguments.head):
            parser.error("--merge-base (or --base) and --head are both required")
        if arguments.base_ref and not arguments.prior_head:
            parser.error("--base-ref is only used with --prior-head")
        if arguments.section != "diff":
            parser.error("--section is only used with --from")
        if arguments.chunk_bytes is not None and not arguments.store:
            parser.error(
                "--chunk-bytes is only used with --store: the bound applies to the diff "
                "text a store build prints, so a build without --store prints its whole "
                "output unbounded"
            )

    try:
        if arguments.store_from:
            lock = lock_store(arguments.store_from)
            saved = load_store(arguments.store_from)
            if any(steps):
                reply, status = search_step(saved, arguments.store_from, arguments.section, arguments.reader, arguments.brief, arguments.record,
                                            arguments.part)
                if arguments.record:
                    write_store(arguments.store_from, saved)
                sys.stdout.write(reply)
                return status
            if arguments.next:
                output, delivered = next_batch(saved, arguments.section, arguments.json)
                sys.stdout.write(output)
                sys.stdout.flush()
                if delivered:
                    for chunk in delivered:
                        chunk["consumed"] = True
                    write_store(arguments.store_from, saved)
                return 0
            def read(reserve: int) -> list[ViewSection]:
                return store_view(saved, arguments.store_from, arguments.section, arguments.path, arguments.chunk, reserve)

            # One chunk is a quarter of the bound, so naming it always delivers it.
            sys.stdout.write(render_numbered(read(0), arguments.json, saved["chunk_bytes"]) if arguments.chunk is not None
                             else bounded_output(saved, arguments.json, read))
            sys.stdout.flush()
            if arguments.path:
                write_store(arguments.store_from, saved)
            return 0
        snapshot = snapshot_worktree() if arguments.worktree else None
        raw_base, raw_head = arguments.base, arguments.head
        base_sha: Optional[str] = None
        target: Optional[str] = None
        if snapshot is not None:
            arguments.head = snapshot["head"]
            if raw_base:
                base_sha = resolve_commit(raw_base)
                arguments.merge_base = run_git(["merge-base", base_sha, snapshot["source_head"]]).strip()
            else:
                arguments.merge_base = run_git([
                    "merge-base", arguments.merge_base or snapshot["source_head"], arguments.head
                ]).strip()
        elif raw_base:
            base_sha = resolve_commit(raw_base)
            head_sha = resolve_commit(raw_head)
            arguments.merge_base = run_git(["merge-base", base_sha, head_sha]).strip()
            arguments.head = head_sha
            target = f"{raw_base}...{raw_head}"
        bound = DEFAULT_CHUNK_BYTES if arguments.chunk_bytes is None else arguments.chunk_bytes
        context = build_context(
            arguments.merge_base,
            arguments.head,
            prior_head=arguments.prior_head,
            base_ref=arguments.base_ref or raw_base,
            base_sha=base_sha,
            target=target,
            source_head=snapshot["source_head"] if snapshot is not None else None,
            bound=bound if arguments.store else None,
        )
        if snapshot is not None:
            context["snapshot"] = snapshot
        if arguments.store:
            context["execution"] = arguments.execution or "auto"
        if not arguments.path and not arguments.store:
            if arguments.json:
                print(json.dumps(context, ensure_ascii=False, indent=2))
            else:
                sys.stdout.write(render_markdown(context))
            return 0
        store: Optional[Store] = None
        if arguments.store:
            store = make_store(context, bound)
            write_store(arguments.store, store)
        if store is None:
            sys.stdout.write(render_view(live_view(context, arguments.path, None, None, arguments.json), arguments.json))
            return 0
        tail = "" if "repository" in context or arguments.json else NO_REPOSITORY_NOTE
        if not arguments.json:
            tail += inspection_only(context)
        if arguments.brief:
            tail += "\n" + search_step(store, arguments.store, "diff", False, "A", None)[0]
        sys.stdout.write(bounded_output(store, arguments.json, lambda reserve: live_view(
            context, arguments.path, store, arguments.store, arguments.json, reserve), tail))
        sys.stdout.flush()
        write_store(arguments.store, store)
    except GitError as error:
        print(f"review_context: {error.command} failed: {error.detail}", file=sys.stderr)
        return 2
    except InputError as error:
        print(f"review_context: {error}", file=sys.stderr)
        return 2
    except OutOfOrder as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
