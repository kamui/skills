#!/usr/bin/env python3
"""Compose, validate and write review-code's record, payload, batch and report in one call.

Usage:
    python3 scripts/render_review.py --store STORE [--packet PACKET] [--prior-record RECORD] [--export-dir DIR] [--stdin] PRIVATE_DIR
    python3 scripts/render_review.py --check [--head SHA] [--lineage RECORD ...] PRIVATE_DIR
    python3 scripts/render_review.py --emit-batch [--event COMMENT|REQUEST_CHANGES|APPROVE] [PAYLOAD] < payload.json
    python3 scripts/render_review.py --example [pull-request|range|worktree]

The reviewer pipes its answers through --stdin, which saves them as
PRIVATE_DIR/decisions.json (`--example` prints one, with each vocabulary). Its
`decisions` answer every candidate in the store's two lists, as candidates.py
describes. The finalizer builds `findings` and `questions` from the recorded text,
writes the result as PRIVATE_DIR/composition.json and reports the problems of every
stage at once, each under the candidate it concerns. A repair edits decisions.json
and reruns without --stdin. A directory without decisions.json finalizes the
composition it holds, unless the store holds candidates that nobody answered.

A composition is the judgments and prose the reviewer authored with the private
`record` accounting: `requirements`, `files`, `check_evidence`
and `verification` (`tasks`, `outstanding`, and optionally
`carried_premises`), each written, empty lists included. Nothing judged is
defaulted. Mechanical fields an input owns may be omitted and are filled first;
an explicit copy that disagrees is refused, and an omitted field no input
establishes is named:

    STORE              run.head, run.merge_base; with a working-tree snapshot,
                       run.target_kind (worktree) and run.tree
    PACKET             run.target_kind (pull-request), run.base_ref,
                       run.base_sha, run.merged, run.repository_url,
                       run.issues, and run.packet_context, the digest
                       forge_packet.py computes from the packet's intent; its
                       pinned head must be the store's
    run.issues         each as `owner/repo#number`. A GitHub issue or pull
                       request URL is accepted, and so is `#number` when the
                       packet or the record names the repository
    run.specs          run.supplied_inputs: `yes` when the caller supplied
                       issues or specs, else `no`
    record.files and   run.files, run.verification, run.coverage and the
    outstanding        unreviewed paths in summary.coverage_gaps. The summary
                       shows each unreviewed file's optional one-line reason.
    a local target     run.merged (false); it has no packet_context
    this run           record.paths private_dir, store, composition, skill_root
    STORE              run.execution: `none` when the store was built with
                       `--execution none`, else `auto`. For `none`, the
                       finalizer rejects reviewer-executed checks and states in
                       the summary that the review ran no project code
    RECORD             record.lineage: the prior's lineage plus the prior

When the reviewer omits `record.repository`, the finalizer first uses the
context store's inferred `origin` name. If the store has no repository name and
a pull request packet supplies a usable base repository URL, the finalizer
derives `owner/name` with the same safe parser. Otherwise the reviewer must
supply `record.repository`.

Every finding in composition.json declares a private `likelihood` of
`normal`, `rare` or `contrived`. `normal` and `rare` admit any priority.
`contrived` requires `P0` or `P1` with either `kind` set to `security`
or private `harm` set to `data-loss` or `corruption`.
`P3` findings must use `consider`. Findings with `kind` set to
`requirement` also require a nonempty `source` citation and private
`requirement_source` set to `issue`, `spec`, `user` or `base`. The
private `likelihood`, `harm` and `requirement_source` fields stay in
composition.json and are never published.

A local target writes `run.target_kind` (`range` or `worktree`), `target`
for a range, `base_ref`, `base_sha`, `issues`, `specs` and
`change_description` (its commit messages, possibly empty).

`--prior-record` makes the run a re-review of a finalized local
`review-code-record/1` after fixes. It is refused unless that record carries
this finalization protocol with its report present, reviewed a local target,
identifies its repository by an absolute path, a file URI without a login or
port, or a name without characters that may be part of an address, and
shares this run's repository, base ref and base SHA. Then the composition
must classify every finding and question the prior renders, exactly once and
with its action, in `prior_items`; render an open one (`still-open`,
`not-verifiable`, `disputed`) again under its id, a must-fix staying must-fix,
and a settled one (`fixed`, `accepted`, `obsolete`) never; keep every prior
`outstanding` entry unless a task this run ruled on, or a check it records at
its head with a result, settled it. An open must-fix, security or compatibility
finding needs its own `demonstrated` task here, whatever ruling the prior
record held. A record finalized before workflow v5b-39 may also carry verifier
batches, their allowance and a `routed` section; of these only each
`routed.unrecoverable_inputs` entry carries forward, as outstanding work.
`run.prior_head`, when a delta review sets it, is the prior's head, and the
prior must leave no changed file `unreviewed`; its unfinished verification
carries forward under the outstanding rule above, and each
`carried_premises` entry must be a premise the prior settled, with the same
id, area, text and head. Without a prior record a local target has no prior
items.

`run.files` is `incomplete` exactly when a changed file is `unreviewed`, and
`run.verification` exactly when `outstanding` lists an item (`id`, `claim`,
`settled_by`); `run.coverage` is incomplete exactly when one of them is, so a
gap tied to no file, such as a check that never ran, is an `outstanding`
item. The summary publishes each outstanding item under `Unfinished
verification`.

A check with only `ran_at_head` and `result` records the reviewer's command
and observation as `reviewer-executed` at the pinned head. Other checks
use `check`, `head`, `outcome` and `reason`. A `skipped` check adds `command`,
`unverified` and `rerun`. Only `unverified` and `reason` go in the summary.

A settled premise is a `holds` safety-premise task, settled at this head, or
a `carried_premises` entry (`id`, `area`, `premise`, and the `head` that
settled it), which only a delta review records and no task here may share.
That `head` is an earlier one unless `run.prior_head` is this head too. The
summary lists both under `Settled premises` for the next round.

Each prior item may add `reply` (drafted reply prose, or null), `thread_id`
and `comment_id`: both null for an item without a forge thread, otherwise the
thread's node id and its first comment's numeric id in the read-only
`--packet`. A reply needs a thread, a `disputed` item has none, and the
finalizer appends the prior-item trailer to `fixed`, `accepted`, `obsolete`
and `still-open` replies. These fields never reach the payload.

The composer renders the finding, question and observation syntax, trailers,
the summary's status line, counts, indexes, sections, Mode line and run
trailer (`workflow`, `packet_context`, `supplied_inputs`, `execution`, `files`,
`verification`, `coverage`) from the authored
fields, checks every contradiction it can decide (run identity, anchors
against the pinned manifest, priority and action, stable ids, status against
blockers and coverage, requirement, file, check-evidence and verification
accounting) and validates the payload it composed. A `must-fix`, security or
compatibility finding needs a candidate task ruled `demonstrated`, with the
reviewer's proof as its `evidence`. It decides no judgment.

Stages, in order: `prior-record`, `derive`, `accounting`, `compose` (reported
together as `decisions` for that input), then
`record.json`, `payload.json`, `batch.json` and `report.md`, each staged as
`<artifact>.part` and promoted only after every stage passed, the report last:
it is the success marker. The record carries the run, status, summary and
items, prior items, the accounting, `lineage`, `prior_record` and
`finalization` (this protocol, the report path, the inputs and each prior
item's rendered reply). Earlier output in PRIVATE_DIR is removed first, the
report first, and a failed write removes what this run staged. A prior record
inside PRIVATE_DIR is refused. A private directory has one writer at a time.
Success prints `status`, `coverage`, then one `<name> <absolute path>` line
per output, the report last. A failing stage prints `<stage> failed with exit
<status>; later stages did not run:` and its violations, one
`<location>: <rule>: <detail>` line each.

`--check` modifies nothing: it prints the same lines for a record this
protocol finalized in PRIVATE_DIR, with its report, payload and batch present,
and otherwise one `unconsumable:` line per reason. `--head` requires the
record's head; each `--lineage RECORD` requires the record to be RECORD or to
descend from it, which rejects a sibling that forked from an earlier record.

`--emit-batch` validates a payload and prints the forge-native one-call review
body: `commit_id`, `event`, `body` and one `comments` entry per line-anchored
question or finding above `P3`. A gating `--event` checks the advisory status line and
removes its suffix, then re-validates. It never posts.

Exit codes:
    0  finalized, a consumable record or an emitted batch
    1  a content violation or refusal, or an unconsumable record under --check
    2  an input, store or packet cannot be read, or an output
       cannot be removed, written or promoted
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Literal, Optional, TypedDict

sys.dont_write_bytecode = True  # the skill may be inside the checkout under review
import candidates as cd
import forge_packet as fp
import review_context as rc

# --- payload validation ----------------------------------------------------

WORKFLOW = "v5b-64"
PRIORITIES = ("P0", "P1", "P2", "P3")
ACTIONS = ("must-fix", "consider")
KINDS = (
    "bug",
    "compatibility",
    "concurrency",
    "invariant",
    "security",
    "performance",
    "maintainability",
    "requirement",
)
COVERAGE = ("complete", "incomplete")
# `files`: every changed file is reviewed or ignored. `verification`: no required verification is outstanding.
# `coverage` also needs every required input and check, so either fact incomplete makes it incomplete.
COVERAGE_FACTS = ("files", "verification", "coverage")
SIDES = ("LEFT", "RIGHT")
MAX_OBSERVATIONS = 3
MINOR = "P3"  # published once, in the summary's minor section, and never as a comment
PERMISSION_SENTENCE = "Closing this without action is a correct response."
QUESTION_FRAMING = "Change no code for this"

COMMIT_SHA_KEYS = ("head", "base-sha", "merge-base")
RUN_REQUIRED = (
    "head",
    "base-ref",
    "base-sha",
    "merge-base",
    "workflow",
    "packet_context",
    "supplied_inputs",
    "execution",
    "issues",
    "files",
    "verification",
    "coverage",
)
FINDING_REQUIRED = ("id", "head", "priority", "action", "blocking", "kind")
FINDING_OPTIONAL = ("fix",)
QUESTION_REQUIRED = ("id", "head", "action")
QUESTION_OPTIONAL = ()

COMMIT_SHA_RE = re.compile(r"\A[0-9a-f]{40}\Z")
DIGEST_RE = re.compile(r"\A[0-9a-f]{64}\Z")
SUPPLIED_INPUTS = ("yes", "no")
TOKEN_RE = re.compile(r"\A[!-~]+\Z")
BAD_PERCENT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
ISSUE_RE = re.compile(r"\A[^/\s#]+/[^/\s#]+#[0-9]+\Z")
LINE_COORD_RE = re.compile(r"\A(?P<path>[^\s:]+):(?P<start>[0-9]+)(?:-(?P<end>[0-9]+))?\Z")
FILE_COORD_RE = re.compile(r"\A(?P<path>\S+) \(file\)\Z")
TRAILER_RE = re.compile(r"\A<!--\s+(?P<kind>\S+)(?P<fields>(?:\s+\S+)*)\s+-->\Z")
RUN_TRAILER_RE = re.compile(r"<!--\s+review-run\b[^>]*-->")
FINDING_TITLE_RE = re.compile(r"\A\*\*\[(?P<priority>[^\]]+)\]\s+\[(?P<action>[^\]]+)\]")
QUESTION_TITLE_RE = re.compile(r"\A\*\*\[(?P<tag>[^\]]+)\]")
# An entry is the word followed by a coordinate — a code span or a link — so
# prose may say "the file anchor is lost" without counting as one.
SUMMARY_ANCHOR_ENTRY_RE = re.compile(r"(?<![\w-])anchor (?=\[?`)")
SUMMARY_FIX_ENTRY_RE = re.compile(r"; fix (?=\[?`)")
BLOB_LINK_RE = re.compile(r"https?://[^\s()<>]+?/blob/(?P<revision>[^/\s()]+)/")
REPOSITORY_URL_RE = re.compile(r"\Ahttps?://[^\s/]+(?:/[^\s]*)?\Z")
SUMMARY_REFERENCE = "summary-reference"
WORD_SHOULD_MUST_RE = re.compile(r"\b(should|must)\b", re.IGNORECASE)
# A code span opens with a backtick run and closes with a run of the same length;
# it never crosses a blank line.
INLINE_CODE_RE = re.compile(r"(?<!`)(`+)(?!`)(?:(?!\n\n)[\s\S])+?(?<!`)\1(?!`)")
ABBREVIATION_RE = re.compile(r"\b(?:e\.g|i\.e|etc|vs|cf|et al)\.(?=\s)", re.IGNORECASE)


class Report:
    """Collects violations as ``<location>: <rule>: <detail>`` lines."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, location: str, rule: str, detail: str) -> None:
        self.lines.append(f"{location}: {rule}: {detail}")

    def rules(self) -> set[str]:
        return {line.split(": ", 2)[1] for line in self.lines}


def parse_trailer(raw: str) -> tuple[str, list[tuple[str, str]]] | None:
    match = TRAILER_RE.match(raw.strip())
    if match is None:
        return None
    pairs: list[tuple[str, str]] = []
    for token in match.group("fields").split():
        key, separator, value = token.partition("=")
        if not separator or not key:
            return None
        pairs.append((key, value))
    return match.group("kind"), pairs


def check_trailer(
    report: Report,
    location: str,
    raw: Any,
    expected_kind: str,
    required: tuple[str, ...],
    optional: tuple[str, ...],
) -> dict[str, str]:
    if not isinstance(raw, str):
        report.add(location, "schema", "trailer must be a string")
        return {}
    parsed = parse_trailer(raw)
    if parsed is None:
        report.add(
            location,
            "trailer-grammar",
            "trailer must be `<!-- <type> key=value ... -->` with space-separated key=value tokens",
        )
        return {}
    kind, pairs = parsed
    if kind != expected_kind:
        report.add(location, "trailer-grammar", f"trailer type is `{kind}`, expected `{expected_kind}`")
    fields: dict[str, str] = {}
    for key, value in pairs:
        if key in fields:
            report.add(location, "trailer-grammar", f"duplicate trailer key `{key}`")
        fields[key] = value
    for key in required:
        if key not in fields:
            report.add(location, "trailer-grammar", f"missing required trailer key `{key}`")
    allowed = set(required) | set(optional)
    for key in fields:
        if key not in allowed:
            report.add(location, "trailer-grammar", f"unknown trailer key `{key}`")
    for key, value in fields.items():
        if not value:
            report.add(location, "trailer-grammar", f"trailer key `{key}` has an empty value")
            continue
        if not TOKEN_RE.match(value):
            report.add(
                location,
                "trailer-grammar",
                f"trailer value for `{key}` must be a single printable ASCII token",
            )
        if BAD_PERCENT_RE.search(value):
            report.add(
                location,
                "trailer-grammar",
                f"trailer value for `{key}` has a `%` that is not percent-encoded",
            )
    for key in COMMIT_SHA_KEYS:
        sha = fields.get(key)
        if sha is not None and not COMMIT_SHA_RE.match(sha):
            report.add(
                location,
                "trailer-sha",
                f"`{key}={sha}` must be exactly 40 lowercase hexadecimal characters",
            )
    return fields


def check_coordinate(report: Report, location: str, rule: str, coordinate: Any, allow_file: bool) -> None:
    if not isinstance(coordinate, str) or not coordinate:
        report.add(location, "schema", "coordinate must be a non-empty string")
        return
    if FILE_COORD_RE.match(coordinate):
        if not allow_file:
            report.add(location, rule, f"`{coordinate}` must be `path:line` or `path:start-end`")
        return
    match = LINE_COORD_RE.match(coordinate)
    if match is None:
        forms = "`path:line`, `path:start-end`, or `path (file)`" if allow_file else "`path:line` or `path:start-end`"
        report.add(location, rule, f"`{coordinate}` is not one of {forms}")
        return
    end = match.group("end")
    if end is not None and int(end) <= int(match.group("start")):
        report.add(
            location,
            rule,
            f"`{coordinate}` is a range, so start must be less than end; a single line uses `path:line`",
        )


def check_run_trailer(report: Report, location: str, raw: Any) -> dict[str, str]:
    fields = check_trailer(report, location, raw, "review-run", RUN_REQUIRED, ())
    workflow = fields.get("workflow")
    if workflow is not None and workflow != WORKFLOW:
        report.add(location, "trailer-grammar", f"`workflow={workflow}` must be `{WORKFLOW}`")
    packet_context = fields.get("packet_context")
    if packet_context is not None and packet_context != "none" and not DIGEST_RE.match(packet_context):
        report.add(location, "trailer-grammar", "`packet_context` must be a 64-character lowercase SHA-256 digest, or `none` on a local target")
    supplied = fields.get("supplied_inputs")
    if supplied is not None and supplied not in SUPPLIED_INPUTS:
        report.add(location, "trailer-grammar", f"`supplied_inputs={supplied}` must be one of {list(SUPPLIED_INPUTS)}")
    execution = fields.get("execution")
    if execution is not None and execution not in rc.EXECUTION:
        report.add(location, "trailer-grammar", f"`execution={execution}` must be one of {list(rc.EXECUTION)}")
    for key in COVERAGE_FACTS:
        value = fields.get(key)
        if value is not None and value not in COVERAGE:
            report.add(location, "trailer-grammar", f"`{key}={value}` must be one of {list(COVERAGE)}")
    issues = fields.get("issues")
    if issues is not None and issues != "none":
        coordinates = issues.split(",")
        for coordinate in coordinates:
            if not ISSUE_RE.match(coordinate):
                report.add(
                    location,
                    "trailer-grammar",
                    f"issue coordinate `{coordinate}` must be `owner/repo#number` or the whole value `none`",
                )
        if coordinates != sorted(coordinates):
            report.add(location, "trailer-grammar", "issue coordinates must be sorted")
    return fields


class LinkTarget(TypedDict):
    head: Optional[str]
    merge_base: Optional[str]
    repository_url: Optional[str]


def blob_url(repository_url: str, head: str, path: str, start: int | None = None, end: int | None = None) -> str:
    """Build the commit-pinned blob URL for one coordinate.

    The path is percent-decoded once and then encoded once with
    ``urllib.parse.quote(path, safe="/")``, which neutralises spaces,
    parentheses, brackets, ``#``, ``?``, ``%``, and backticks inside the link
    target. Every line or range link carries ``?plain=1`` before its fragment
    so a rendered file (Markdown and the like) opens as source; a file link
    carries neither.
    """
    quoted = urllib.parse.quote(urllib.parse.unquote(path), safe="/")
    url = f"{repository_url.rstrip('/')}/blob/{head}/{quoted}"
    if start is None:
        return url
    if end is None or end == start:
        return f"{url}?plain=1#L{start}"
    return f"{url}?plain=1#L{start}-L{end}"


def _render_coordinate(
    run: LinkTarget,
    coordinate: str,
    path: str,
    start: int | None,
    end: int | None,
    linked: bool,
    revision: Literal["head", "merge_base"] = "head",
) -> str:
    repository_url = run.get("repository_url")
    commit = run.get(revision)
    if not linked or not isinstance(repository_url, str) or commit is None:
        return f"`{coordinate}`"
    return f"[`{coordinate}`]({blob_url(repository_url, commit, path, start, end)})"


def render_reference(item: dict[str, Any], run: LinkTarget) -> str | None:
    """Return the exact summary fragment for a finding or question item.

    ``run`` carries ``head`` (the run trailer's full head SHA), ``merge_base``
    (the trailer's full merge-base SHA, or ``None``), and an optional
    ``repository_url``. The fragment is ``anchor <coordinate>`` followed by
    ``; fix <coordinate>`` when ``item.fix`` is set. ``RIGHT`` line anchors,
    ``RIGHT`` file anchors, and fix sites link at ``head`` when
    ``repository_url`` is present; a ``LEFT`` file anchor — a file the change
    deletes — links at ``merge_base``, the revision the file exists at;
    an ``UNKNOWN`` file side retains an unlinked coordinate; a
    ``LEFT`` line anchor renders as a code span with its fix still linked,
    because its comment sits on that line. A minor finding has no comment, so
    its ``LEFT`` line links at ``merge_base``, under the anchor's ``base_path``
    when the change renamed the file;
    without ``repository_url`` everything is a code span. Returns ``None`` when
    the anchor or fix is malformed, which the anchor-shape and fix-coordinate
    rules report separately, or when a ``LEFT`` link needs a merge-base the run trailer does not supply, which the trailer rules report.
    """
    anchor = item.get("anchor")
    if not isinstance(anchor, dict) or not isinstance(anchor.get("path"), str) or not anchor["path"]:
        return None
    path = anchor["path"]
    if anchor.get("type") == "file":
        shape = Report()
        check_anchor(shape, "anchor", anchor)
        if shape.lines:
            return None
        side = anchor.get("side", "RIGHT")
        if side == "UNKNOWN":
            fragment = f"anchor `{path}` (file)"
        elif isinstance(run.get("repository_url"), str):
            revision: Literal["head", "merge_base"] = "merge_base" if side == "LEFT" else "head"
            if run.get(revision) is None:
                return None
            fragment = f"anchor {_render_coordinate(run, path, path, None, None, linked=True, revision=revision)} (file)"
        else:
            fragment = f"anchor `{path} (file)`"
    elif anchor.get("type") == "line":
        start, end, side = anchor.get("start_line"), anchor.get("end_line"), anchor.get("side")
        if type(start) is not int or type(end) is not int or start < 1 or end < start or side not in SIDES:
            return None
        coordinate = f"{path}:{start}" if start == end else f"{path}:{start}-{end}"
        base_link = side == "LEFT" and is_minor(item)
        if base_link and isinstance(run.get("repository_url"), str) and run.get("merge_base") is None:
            return None
        fragment = "anchor " + _render_coordinate(
            run, coordinate, anchor.get("base_path", path) if base_link else path, start, None if start == end else end,
            linked=side == "RIGHT" or base_link, revision="merge_base" if base_link else "head"
        )
    else:
        return None
    fix = item.get("fix")
    if fix is not None:
        if not isinstance(fix, str):
            return None
        match = LINE_COORD_RE.match(fix)
        if match is None:
            return None
        fix_start = int(match.group("start"))
        fix_end = int(match.group("end")) if match.group("end") is not None else None
        if fix_end is not None and fix_end <= fix_start:
            return None
        fragment += "; fix " + _render_coordinate(run, fix, match.group("path"), fix_start, fix_end, linked=True)
    return fragment


def is_minor(item: dict[str, Any]) -> bool:
    return item.get("type") == "finding" and item.get("priority") == MINOR


def minor_prose(item: dict[str, Any]) -> str:
    """The title and prose of a minor finding as its summary entry shows them, after the entry's number."""
    return str(item.get("markdown")).removeprefix(f"**[{MINOR}] [consider] ")


def referenced_items(items: Any) -> list[tuple[int, dict[str, Any]]]:
    if not isinstance(items, list):
        return []
    return [
        (index, item)
        for index, item in enumerate(items)
        if isinstance(item, dict) and item.get("type") in ("finding", "question")
    ]


def run_identity(summary: dict[str, Any], run_fields: dict[str, str]) -> LinkTarget | None:
    """The head, merge-base, and repository URL fragments render against, or None when links cannot be built.

    ``merge_base`` is ``None`` when the trailer lacks a full 40-hex merge-base;
    only a ``LEFT`` file anchor or a minor finding's ``LEFT`` line needs it, and
    the trailer rules report the gap.
    """
    repository_url = summary.get("repository_url")
    head = run_fields.get("head")
    merge_base = run_fields.get("merge-base")
    if not isinstance(merge_base, str) or not COMMIT_SHA_RE.match(merge_base):
        merge_base = None
    if repository_url is None:
        return {"head": head, "merge_base": merge_base, "repository_url": None}
    if not isinstance(head, str) or not COMMIT_SHA_RE.match(head):
        return None
    return {"head": head, "merge_base": merge_base, "repository_url": repository_url.rstrip("/")}


def check_summary_references(report: Report, body: str, summary: dict[str, Any], run_fields: dict[str, str], items: Any) -> None:
    """The one rule that ties the rendered summary to the structured items.

    Every finding and question item's rendered fragment appears once per item
    that renders it, so distinct defects may share a coordinate;
    the body renders exactly one ``anchor `` entry per such item and one
    ``; fix `` per item with a fix, where an entry is the word followed by a
    coordinate in backticks or a link (prose may use the word freely); and
    when ``repository_url`` is present, every blob link in the body outside
    those generated fragments points at the run head — the fragments are the
    only place a merge-base link (a ``LEFT`` file anchor, or a minor finding's
    ``LEFT`` line) may appear. A minor finding's own prose is free text, as it
    would be in a comment, so none of these rules read it.
    """
    for index, item in referenced_items(items):
        if is_minor(item):
            if mask_code(body).count(str(item.get("trailer"))) != 1:
                report.add(f"summary.body[items[{index}]]", SUMMARY_REFERENCE,
                           f"a `{MINOR}` finding has no comment, so the summary carries its trailer once, outside code")
            body = body.replace(minor_prose(item), "", 1)
    run = run_identity(summary, run_fields)
    if run is None:
        return  # the trailer rules already reported the unusable head
    referenced = referenced_items(items)
    expected_fixes = 0
    fragments = {index: render_reference(item, run) for index, item in referenced}
    rendered = [fragment for fragment in fragments.values() if fragment is not None]
    for index, item in referenced:
        location = f"summary.body[items[{index}]]"
        fragment = fragments[index]
        if fragment is None:
            continue  # anchor-shape, fix-coordinate, or the trailer rules report the malformed input
        count = body.count(fragment)
        expected = sum(other.count(fragment) for other in rendered)
        with_fix = f"{fragment}; fix "
        if count == 0:
            detail = f"expected the rendered fragment `{fragment}`; not found"
            if run["repository_url"] is not None:
                plain = render_reference(item, {"head": run["head"], "merge_base": run["merge_base"], "repository_url": None})
                if plain is not None and plain in body:
                    detail += "; the body carries its bare code-span form, so let the composer render the fragment"
            report.add(location, SUMMARY_REFERENCE, detail)
        elif count != expected:
            report.add(location, SUMMARY_REFERENCE, f"the rendered fragment `{fragment}` appears {count} times; expected {expected}")
        elif item.get("fix") is None and body.count(with_fix) > sum(other.startswith(with_fix) for other in rendered):
            report.add(location, SUMMARY_REFERENCE, "the summary renders a fix but the item has none")
        if item.get("fix") is not None:
            expected_fixes += 1
    anchors = len(SUMMARY_ANCHOR_ENTRY_RE.findall(body))
    if anchors != len(referenced):
        report.add(
            "summary.body",
            SUMMARY_REFERENCE,
            f"the body renders {anchors} `anchor ` entries for {len(referenced)} finding and question items",
        )
    fixes = len(SUMMARY_FIX_ENTRY_RE.findall(body))
    if fixes != expected_fixes:
        report.add(
            "summary.body",
            SUMMARY_REFERENCE,
            f"the body renders {fixes} `; fix ` entries for {expected_fixes} items with a fix",
        )
    if run["repository_url"] is not None:
        remainder = body
        for fragment in sorted(rendered, key=len, reverse=True):
            remainder = remainder.replace(fragment, "", 1)
        for match in BLOB_LINK_RE.finditer(remainder):
            revision = match.group("revision")
            if revision != run["head"]:
                report.add(
                    "summary.body",
                    SUMMARY_REFERENCE,
                    f"blob link revision `{revision}` is not the run head `{run['head']}`; "
                    "outside a rendered fragment, never link a branch or another commit",
                )


def check_summary(report: Report, summary: Any, items: Any = None) -> None:
    if not isinstance(summary, dict):
        report.add("summary", "schema", "summary must be an object")
        return
    body = summary.get("body")
    if not isinstance(body, str) or not body.strip():
        report.add("summary", "schema", "summary.body must be a non-empty string")
        body = ""
    raw_trailer = summary.get("trailer")
    run_fields: dict[str, str] = {}
    if raw_trailer is None:
        match = RUN_TRAILER_RE.search(body)
        if match is None:
            report.add("summary", "trailer-grammar", "summary carries no `review-run` trailer")
        else:
            run_fields = check_run_trailer(report, "summary.trailer", match.group(0))
    else:
        run_fields = check_run_trailer(report, "summary.trailer", raw_trailer)
        if isinstance(raw_trailer, str) and raw_trailer.strip() and raw_trailer.strip() not in body:
            report.add("summary", "trailer-grammar", "summary.trailer does not appear in summary.body")

    if "anchors" in summary:
        report.add(
            "summary.anchors",
            "schema",
            "`summary.anchors` is no longer part of the payload; the body is checked against the fragments the composer renders",
        )
    repository_url = summary.get("repository_url")
    if repository_url is not None and (not isinstance(repository_url, str) or not REPOSITORY_URL_RE.match(repository_url)):
        report.add(
            "summary.repository_url",
            "schema",
            "summary.repository_url must be the base repository's canonical http(s) web URL",
        )
        summary = {key: value for key, value in summary.items() if key != "repository_url"}
    check_summary_references(report, body, summary, run_fields, items)


def check_anchor(report: Report, location: str, anchor: Any) -> None:
    if not isinstance(anchor, dict):
        report.add(location, "schema", "anchor must be an object")
        return
    anchor_type = anchor.get("type")
    path = anchor.get("path")
    if not isinstance(path, str) or not path:
        report.add(location, "anchor-shape", "anchor needs a non-empty `path`")
    if anchor_type == "file":
        extra = sorted(set(anchor) - {"type", "path", "side"})
        if extra:
            report.add(location, "anchor-shape", f"a file anchor carries only `type`, `path`, and an optional `side`; found {extra}")
        side = anchor.get("side", "RIGHT")
        if side not in (*SIDES, "UNKNOWN"):
            report.add(
                location,
                "anchor-shape",
                f"a file anchor's optional `side` is `LEFT` for a file the change deletes or `RIGHT` (the default), or `UNKNOWN` for an unestablished pre-image, not `{side!r}`",
            )
        return
    if anchor_type != "line":
        report.add(location, "anchor-shape", f"anchor `type` must be `line` or `file`, not `{anchor_type!r}`")
        return
    start = anchor.get("start_line")
    end = anchor.get("end_line")
    side = anchor.get("side")
    if not isinstance(start, int) or isinstance(start, bool) or start < 1:
        report.add(location, "anchor-shape", "a line anchor needs an integer `start_line` of at least 1")
    if not isinstance(end, int) or isinstance(end, bool) or end < 1:
        report.add(location, "anchor-shape", "a line anchor needs an integer `end_line` of at least 1")
    if isinstance(start, int) and isinstance(end, int) and not isinstance(start, bool) and not isinstance(end, bool):
        if end < start:
            report.add(location, "anchor-shape", "a line anchor range must have `end_line` at or after `start_line`")
    if side not in SIDES:
        report.add(location, "anchor-shape", f"a line anchor needs `side` in {list(SIDES)}, not `{side!r}`")


def mask_code(markdown: str) -> str:
    """Return ``markdown`` with fenced code blocks and inline code spans blanked to spaces.

    The result has the same length as the input, so an offset found in the
    masked text addresses the same character in the original. A fenced block
    opens on a line whose first non-space character (indented at most three
    spaces) starts a run of at least three backticks or tildes and closes on a
    line carrying only a run of that character at least as long; an unclosed
    block runs to the end. The fence lines are blanked with the block.
    """
    lines = markdown.split("\n")
    fence: tuple[str, int] | None = None
    for index, line in enumerate(lines):
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if fence is None:
            if indent <= 3 and (stripped.startswith("```") or stripped.startswith("~~~")):
                char = stripped[0]
                run = len(stripped) - len(stripped.lstrip(char))
                if char == "`" and "`" in stripped[run:]:
                    continue  # a backtick fence's info string may not contain a backtick
                fence = (char, run)
                lines[index] = " " * len(line)
        else:
            char, run = fence
            lines[index] = " " * len(line)
            if indent <= 3 and stripped.startswith(char * run) and not stripped.rstrip().strip(char):
                fence = None
    masked = "\n".join(lines)
    return INLINE_CODE_RE.sub(lambda match: " " * len(match.group(0)), masked)


def check_finding_prose(report: Report, location: str, markdown: str) -> None:
    body = markdown.partition("\n\n")[2].rstrip()
    if body.endswith(PERMISSION_SENTENCE):
        body = body[:-len(PERMISSION_SENTENCE)]
    if not mask_code(body).strip():
        report.add(location, "finding-prose", "a finding needs explanatory prose after its title, beyond code or permission text")


def check_priority_action(report: Report, location: str, priority: Any, action: Any) -> None:
    if priority == "P0" and action != "must-fix":
        report.add(location, "priority-action", "P0 is inherently `must-fix`")
    if priority == "P3" and action == "must-fix":
        report.add(location, "priority-action", "`P3` is always `consider` and cannot use `must-fix`")


def check_finding(report: Report, location: str, item: dict[str, Any]) -> None:
    markdown = item.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        report.add(location, "schema", "finding needs non-empty `markdown`")
        markdown = ""
    priority = item.get("priority")
    action = item.get("action")
    blocking = item.get("blocking")
    kind = item.get("kind")

    if priority not in PRIORITIES:
        report.add(location, "priority-action", f"priority `{priority!r}` must be one of {list(PRIORITIES)}")
    if action not in ACTIONS:
        report.add(location, "priority-action", f"action `{action!r}` must be one of {list(ACTIONS)}")
    if not isinstance(blocking, bool):
        report.add(location, "priority-action", "blocking must be a boolean")
    if kind not in KINDS:
        report.add(location, "trailer-agreement", f"kind `{kind!r}` must be one of {list(KINDS)}")

    check_priority_action(report, location, priority, action)
    if action == "must-fix" and blocking is not True:
        report.add(location, "priority-action", "`must-fix` requires `blocking=true`")
    if action == "consider" and blocking is not False:
        report.add(location, "priority-action", "`consider` requires `blocking=false`")

    check_finding_prose(report, location, markdown)
    trailing = markdown.rstrip()
    if action == "consider" and priority != MINOR:
        if not trailing.endswith(PERMISSION_SENTENCE):
            report.add(
                location,
                "field-order",
                f"a `consider` finding ends with `{PERMISSION_SENTENCE}` as the last text before the trailer",
            )
    elif PERMISSION_SENTENCE in markdown:
        report.add(location, "field-order", f"the close-without-action sentence belongs to `consider` findings above `{MINOR}` only")

    title = FINDING_TITLE_RE.match(markdown.lstrip())
    if title is None:
        report.add(location, "trailer-agreement", "a finding title opens with `**[<priority>] [<action>] ...**`")
    else:
        if priority in PRIORITIES and title.group("priority") != priority:
            report.add(
                location,
                "trailer-agreement",
                f"visible priority `{title.group('priority')}` disagrees with `{priority}`",
            )
        if action in ACTIONS and title.group("action") != action:
            report.add(
                location,
                "trailer-agreement",
                f"visible action `{title.group('action')}` disagrees with `{action}`",
            )

    check_anchor(report, f"{location}.anchor", item.get("anchor"))
    fix = item.get("fix")
    if fix is not None:
        check_coordinate(report, f"{location}.fix", "fix-coordinate", fix, allow_file=False)

    fields = check_trailer(report, f"{location}.trailer", item.get("trailer"), "finding", FINDING_REQUIRED, FINDING_OPTIONAL)
    for key, value in (("priority", priority), ("action", action), ("kind", kind)):
        rendered = fields.get(key)
        if rendered is not None and value is not None and rendered != value:
            report.add(f"{location}.trailer", "trailer-agreement", f"`{key}={rendered}` disagrees with `{value}`")
    rendered_blocking = fields.get("blocking")
    if rendered_blocking is not None and isinstance(blocking, bool):
        if rendered_blocking != ("true" if blocking else "false"):
            report.add(
                f"{location}.trailer",
                "trailer-agreement",
                f"`blocking={rendered_blocking}` disagrees with `{blocking}`",
            )
    rendered_fix = fields.get("fix")
    if rendered_fix is not None:
        check_coordinate(report, f"{location}.trailer", "fix-coordinate", rendered_fix, allow_file=False)
    if rendered_fix is not None and isinstance(fix, str) and rendered_fix != fix:
        report.add(f"{location}.trailer", "trailer-agreement", f"`fix={rendered_fix}` disagrees with `{fix}`")
    if rendered_fix is None and isinstance(fix, str):
        report.add(f"{location}.trailer", "trailer-agreement", f"`fix` is set to `{fix}` but missing from the trailer")


def check_question(report: Report, location: str, item: dict[str, Any]) -> None:
    markdown = item.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        report.add(location, "schema", "question needs non-empty `markdown`")
        markdown = ""
    if item.get("priority") is not None:
        report.add(location, "question-form", "a question has no priority")
    if item.get("blocking") is not None:
        report.add(location, "question-form", "a question has no blocking flag")
    action = item.get("action")
    if action is not None and action != "question":
        report.add(location, "question-form", f"a question's action is `question`, not `{action}`")
    if "**Change:**" in mask_code(markdown):
        report.add(location, "question-form", "a question requests no code change, so it states no `Change` field")
    if QUESTION_FRAMING not in markdown:
        report.add(location, "question-form", f"a question carries the `{QUESTION_FRAMING}` framing")
    title = QUESTION_TITLE_RE.match(markdown.lstrip())
    if title is None or title.group("tag") != "Question":
        report.add(location, "question-form", "a question title opens with `**[Question] ...**`")

    check_anchor(report, f"{location}.anchor", item.get("anchor"))
    fields = check_trailer(
        report, f"{location}.trailer", item.get("trailer"), "question", QUESTION_REQUIRED, QUESTION_OPTIONAL
    )
    rendered_action = fields.get("action")
    if rendered_action is not None and rendered_action != "question":
        report.add(f"{location}.trailer", "question-form", f"`action={rendered_action}` must be `question`")


def check_observation(report: Report, location: str, item: dict[str, Any]) -> None:
    markdown = item.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        report.add(location, "schema", "observation needs non-empty `markdown`")
        return
    for key in ("priority", "action", "blocking", "kind", "anchor", "trailer", "id", "fix"):
        if item.get(key) is not None:
            report.add(location, "observation-form", f"an observation carries no `{key}`")
    text = markdown.strip().lstrip("-").strip()
    if WORD_SHOULD_MUST_RE.search(text):
        report.add(location, "observation-form", "an observation uses descriptive language without `should` or `must`")
    labels = list(re.finditer(r"Evidence:", mask_code(text)))
    claim = text[:labels[0].start()] if labels else text
    evidence = text[labels[0].end():] if labels else ""
    if len(labels) != 1 or not evidence.strip():
        report.add(location, "observation-form", "an observation ends with one `Evidence:` pointer")
        claim = text
    masked = ABBREVIATION_RE.sub(lambda m: m.group(0).replace(".", "\x00"), claim.strip())
    sentences = [part for part in masked.split(". ") if part.strip()]
    if len(sentences) != 1 or not claim.strip().endswith("."):
        report.add(location, "observation-form", "an observation is exactly one sentence before its evidence pointer")


def check_items(report: Report, items: Any) -> None:
    if not isinstance(items, list):
        report.add("items", "schema", "items must be an array")
        return
    observations = 0
    seen_ids: dict[str, int] = {}
    for index, item in enumerate(items):
        location = f"items[{index}]"
        if not isinstance(item, dict):
            report.add(location, "schema", "item must be an object")
            continue
        item_type = item.get("type")
        identity = item.get("id")
        if isinstance(identity, str) and item_type in ("finding", "question"):
            if identity in seen_ids:
                report.add(location, "trailer-agreement", f"stable id `{identity}` is already used by items[{seen_ids[identity]}]")
            seen_ids[identity] = index
            trailer = item.get("trailer")
            if isinstance(trailer, str):
                parsed = parse_trailer(trailer)
                if parsed is not None:
                    fields = dict(parsed[1])
                    if fields.get("id") not in (None, identity):
                        report.add(f"{location}.trailer", "trailer-agreement", f"`id={fields.get('id')}` disagrees with `{identity}`")
        if item_type == "finding":
            check_finding(report, location, item)
        elif item_type == "question":
            check_question(report, location, item)
        elif item_type == "observation":
            observations += 1
            check_observation(report, location, item)
        else:
            report.add(location, "schema", f"item `type` must be finding, question, or observation, not `{item_type!r}`")
    if observations > MAX_OBSERVATIONS:
        report.add("items", "observation-cap", f"at most {MAX_OBSERVATIONS} observations may publish; found {observations}")


def validate(payload: Any) -> list[str]:
    report = Report()
    if not isinstance(payload, dict):
        report.add("input", "schema", "payload must be a JSON object")
        return report.lines
    check_summary(report, payload.get("summary"), payload.get("items", []))
    check_items(report, payload.get("items", []))
    return report.lines


def run_trailer_fields(summary: dict[str, Any]) -> dict[str, str]:
    """The run trailer's fields, from ``summary.trailer`` or the trailer embedded in the body."""
    raw_trailer = summary.get("trailer")
    if raw_trailer is None:
        match = RUN_TRAILER_RE.search(summary.get("body") or "")
        raw_trailer = match.group(0) if match else None
    if raw_trailer is None:
        return {}
    return check_run_trailer(Report(), "summary.trailer", raw_trailer)



class ReviewPayload(TypedDict):
    summary: dict[str, str]
    items: list[dict[str, Any]]


class CommentLocation(TypedDict):
    path: str
    line: int
    side: Literal["LEFT", "RIGHT"]


class CommentRange(CommentLocation, total=False):
    start_line: int
    start_side: Literal["LEFT", "RIGHT"]


class BatchComment(CommentRange):
    body: str


ReviewEvent = Literal["COMMENT", "APPROVE", "REQUEST_CHANGES"]


class ReviewBatch(TypedDict):
    commit_id: str
    event: ReviewEvent
    body: str
    comments: list[BatchComment]


def emit_batch(payload: ReviewPayload, event: ReviewEvent = "COMMENT") -> ReviewBatch:
    """Project a zero-violation payload into GitHub's one-call review body.

    Minor findings get no comment: the body already carries them. Call
    ``validate`` first. COMMENT preserves the body. Gating events check
    the advisory status line, remove its suffix, and re-validate a copy before
    projection; ValueError carries content violations. Anchors and item prose
    never change, and the input record remains immutable.
    """
    if event != "COMMENT":
        if event not in ("APPROVE", "REQUEST_CHANGES"):
            raise ValueError("summary: event-status: unsupported review event")
        expected = "Approved" if event == "APPROVE" else "Changes Requested"
        body = payload["summary"]["body"]
        first_line = body.split("\n", 1)[0]
        match = re.fullmatch(
            r"\*\*(Changes Requested|Incomplete|Needs Information|Approved)( \(advisory\))?\*\* — \S.*",
            first_line,
        )
        if match is None or bool(match.group(2)) != (match.group(1) in {"Changes Requested", "Approved"}):
            raise ValueError("summary: status-line: expected an advisory COMMENT status line before gating emission")
        if match.group(1) != expected:
            raise ValueError(f"summary: event-status: {event} requires {expected}")
        payload = copy.deepcopy(payload)
        payload["summary"]["body"] = body.replace(f"**{expected} (advisory)**", f"**{expected}**", 1)
        violations = validate(payload)
        if violations:
            raise ValueError("\n".join(violations))
    summary = payload["summary"]
    comments: list[BatchComment] = []
    for _index, item in referenced_items(payload.get("items", [])):
        anchor = item.get("anchor") or {}
        if anchor.get("type") != "line" or is_minor(item):
            continue
        comment: CommentRange = {
            "path": anchor["path"],
            "line": anchor["end_line"],
            "side": anchor["side"],
        }
        if anchor["start_line"] != anchor["end_line"]:
            comment["start_line"] = anchor["start_line"]
            comment["start_side"] = anchor["side"]
        comments.append({**comment, "body": f"{item['markdown']}\n\n{item['trailer']}"})
    return {
        "commit_id": run_trailer_fields(summary)["head"],
        "event": event,
        "body": summary["body"],
        "comments": comments,
    }




# --- composition -----------------------------------------------------------

STATUSES = ("Changes Requested", "Incomplete", "Needs Information", "Approved")
ADVISORY_STATUSES = ("Changes Requested", "Approved")
LIKELIHOODS = ("normal", "rare", "contrived")
REQUIREMENT_SOURCES = ("issue", "spec", "user", "base")
DATA_HARMS = ("data-loss", "corruption")
CLASSIFICATIONS = ("fixed", "accepted", "obsolete", "still-open", "not-verifiable", "disputed")
OPEN_CLASSIFICATIONS = ("still-open", "not-verifiable", "disputed")
PRIOR_ACTIONS = ("must-fix", "consider", "question")
FILE_SIDES = ("LEFT", "RIGHT", "UNKNOWN")
MANIFEST_FILE_SIDES = {"D": "LEFT", "A": "RIGHT", "C": "RIGHT", "M": "RIGHT", "R": "RIGHT", "T": "RIGHT"}
MODE_LINE = "**Mode:** Retrospective review of merged pull request."
EXECUTION_LINE = "**Execution:** `none`. This review ran no project code."
MINOR_NOTE = "These findings are optional. No human response is required."
UNANCHORED_NOTE = (
    "The forge's review batch cannot carry a file subject, so each finding below carries its complete prose here."
)
ITEM_INDEX_RE = re.compile(r"items\[(?P<index>[0-9]+)\]")
LOCAL = ("range", "worktree")
RECORD_SCHEMA = "review-code-record/1"
# The record paths every record names. The skill root is provenance: a caller runs its own installed copy, never this path.
RECORD_PATHS = ("private_dir", "store", "composition", "skill_root")
# Finalization writes this discriminator into every record; a prior record must carry it with its report present.
FINALIZATION_PROTOCOL = "review-code-finalization/2"
REQUIREMENT_CLASSES = ("acceptance", "supporting", "artifact")
REQUIREMENT_DISPOSITIONS = ("met", "partial", "not-verifiable")
MANDATORY_KINDS = ("security", "compatibility")
TRIGGERS = ("must-fix", "security", "data-integrity", "destructive-migration", "compatibility", "optional")
PREMISE_AREAS = ("security", "data-integrity", "destructive-migration", "compatibility", "concurrency")
CANDIDATE_RULINGS = ("demonstrated", "refuted")
PREMISE_RULINGS = ("holds",)
FILE_STATES = ("reviewed", "ignored", "unreviewed")
OUTSTANDING_KEYS = ("id", "claim", "settled_by")
CARRIED_PREMISE_KEYS = ("id", "area", "premise", "head")
EVIDENCE_OUTCOMES = ("accepted", "historical", "reviewer-executed", "pending", "failed", "unavailable", "skipped")
SETTLING_OUTCOMES = ("accepted", "reviewer-executed", "pending", "failed")  # a check with a result at the reviewed head


def token(value: str) -> bool:
    return bool(TOKEN_RE.match(value)) and not BAD_PERCENT_RE.search(value)


def encode_path(path: str) -> str:
    """Percent-encode a coordinate path for a trailer value.

    Spaces, percent signs, and every character outside printable ASCII are
    encoded as the ``%XX`` bytes of their UTF-8 form; nothing else changes, so
    the value is one printable ASCII token and ``blob_url``
    recovers the raw path by decoding it once.
    """
    encoded: list[str] = []
    for char in path:
        if char in ("%", " ") or not ("!" <= char <= "~"):
            encoded.append("".join(f"%{byte:02X}" for byte in char.encode("utf-8")))
        else:
            encoded.append(char)
    return "".join(encoded)


def abbreviate(sha: str) -> str:
    return sha[:7]


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def read_text(report: Report, location: str, obj: dict[str, Any], key: str, required: bool = True) -> str | None:
    value = obj.get(key)
    if not required and isinstance(value, str) and not value.strip():
        return None
    if value is None:
        if required:
            report.add(location, "schema", f"`{key}` is required and must be a non-empty string")
        return None
    if not isinstance(value, str) or not value.strip():
        report.add(location, "schema", f"`{key}` must be a non-empty string")
        return None
    return value


def read_line(report: Report, location: str, obj: dict[str, Any], key: str, required: bool = True) -> str | None:
    value = read_text(report, location, obj, key, required)
    if value is not None and ("\n" in value or "\r" in value):
        report.add(location, "schema", f"`{key}` is a single line")
        return None
    return value


def read_id(report: Report, location: str, obj: dict[str, Any]) -> str | None:
    identity = read_line(report, location, obj, "id")
    if identity is not None and not token(identity):
        report.add(location, "stable-id", f"`id={identity}` must be a single printable ASCII token with `%` percent-encoded")
        return None
    return identity


def check_prose_labels(report: Report, location: str, key: str, prose: str, observation: bool = False) -> None:
    """A labelled field's prose may quote a label only inside code."""
    masked = mask_code(prose)
    labels = re.compile(r"\*\*(?P<label>Triggers when|Impact|Change|Source|Evidence|Why it matters):\*\*")
    for match in labels.finditer(masked):
        report.add(
            location,
            "field-label",
            f"`{key}` contains the label `**{match.group('label')}:**` outside a code block or code span; "
            "the composer renders each label once, so a literal label belongs in a code span",
        )
    if observation and "Evidence:" in masked:
        report.add(location, "field-label", f"`{key}` contains `Evidence:` outside code; the composer appends the evidence pointer")
    if PERMISSION_SENTENCE in masked:
        report.add(location, "field-label", f"`{key}` contains the permission sentence; the composer adds it to a `consider` finding")


def check_anchor_input(report: Report, location: str, anchor: Any) -> None:
    if not isinstance(anchor, dict):
        report.add(location, "schema", "`anchor` must be an object")
        return
    if anchor.get("type") == "file" and "side" in anchor and anchor["side"] not in FILE_SIDES:
        report.add(location, "anchor-provenance", f"a file anchor's `side` is one of {list(FILE_SIDES)}, not `{anchor.get('side')!r}`")
    check_anchor(report, location, anchor)


def compose_fix(report: Report, location: str, fix: Any) -> str | None:
    if not isinstance(fix, dict):
        report.add(location, "schema", "`fix` needs a path and optionally start_line and end_line")
        return None
    path = read_line(report, location, fix, "path")
    if set(fix) == {"path"}:
        return None  # A file hint belongs in the visible change, never in a line-coordinate trailer.
    start = fix.get("start_line")
    end = fix.get("end_line", start)
    if type(start) is not int or start < 1:
        report.add(location, "fix-coordinate", "`start_line` must be an integer of at least 1")
        return None
    if type(end) is not int or end < 1:
        report.add(location, "fix-coordinate", "`end_line` must be an integer of at least 1")
        return None
    if end < start:
        report.add(location, "fix-coordinate", "`end_line` must be at or after `start_line`")
        return None
    if path is None:
        return None
    coordinate = f"{encode_path(path)}:{start}" if end == start else f"{encode_path(path)}:{start}-{end}"
    return coordinate


def render_finding_prose(prose: dict[str, str | None]) -> str:
    """Keep the explanation together and preserve suggested code verbatim after it."""
    words: list[str] = []
    blocks: list[str] = []
    for value in prose.values():
        if value is None:
            continue
        block: list[str] = []
        fence: tuple[str, int] | None = None
        for line in value.splitlines():
            if fence is not None:
                block.append(line)
                char, length = fence
                if re.fullmatch(r" {0,3}" + re.escape(char) + "{" + str(length) + r",}\s*", line):
                    blocks.append("\n".join(block))
                    block, fence = [], None
            else:
                opening = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
                if opening and not (opening[1][0] == "`" and "`" in opening[2]):
                    fence = (opening[1][0], len(opening[1]))
                    block.append(line)
                elif line.strip():
                    words.append(line.strip())
        if block:
            blocks.append("\n".join(block))
    return "\n\n".join([" ".join(words), *blocks])


def after_label(label: str, text: str) -> str:
    """The text after its label, on the next line when it opens with a fence, which is no fence in mid-line."""
    return label + ("\n" if re.match(r" {0,3}(?:`{3}|~{3})", text) else " ") + text


def after_title(change: str, title: str) -> str | None:
    """The change without a first sentence that the title already states, or None when nothing else is left."""
    rest = change[len(title):]
    if not change.startswith(title) or not re.match(r"[.!?](?!\S)|\Z", rest):
        return change
    return rest[1:].strip() or None


def check_admission(report: Report, location: str, finding: dict[str, Any]) -> None:
    likelihood, harm = finding.get("likelihood"), finding.get("harm")
    kind, priority = finding.get("kind"), finding.get("priority")
    if kind == "requirement" and finding.get("requirement_source") not in REQUIREMENT_SOURCES:
        report.add(location, "admission", "a `requirement` finding must set `requirement_source` to `issue`, `spec`, `user` or `base`")
    if harm is not None and harm not in DATA_HARMS:
        report.add(location, "admission", f"`harm` must be one of {list(DATA_HARMS)} when present, not `{harm!r}`")
    if likelihood not in LIKELIHOODS:
        report.add(location, "admission", f"`likelihood` must be one of {list(LIKELIHOODS)}, not `{likelihood!r}`")
    elif likelihood == "contrived":
        if priority not in ("P0", "P1"):
            report.add(location, "admission", f"a `contrived` finding must have priority `P0` or `P1`, not `{priority}`")
        if kind != "security" and harm not in DATA_HARMS:
            report.add(location, "admission", "a `contrived` finding requires `kind` set to `security` or `harm` set to `data-loss` or `corruption`")


def compose_finding(report: Report, location: str, finding: Any, head: str) -> dict[str, Any] | None:
    if not isinstance(finding, dict):
        report.add(location, "schema", "a finding must be an object")
        return None
    identity = read_id(report, location, finding)
    title = read_line(report, location, finding, "title")
    priority, action, kind = finding.get("priority"), finding.get("action"), finding.get("kind")
    if priority not in PRIORITIES:
        report.add(location, "priority-action", f"`priority` must be one of {list(PRIORITIES)}, not `{priority!r}`")
    if action not in ACTIONS:
        report.add(location, "priority-action", f"`action` must be one of {list(ACTIONS)}, not `{action!r}`")
    if kind not in KINDS:
        report.add(location, "priority-action", f"`kind` must be one of {list(KINDS)}, not `{kind!r}`")
    check_priority_action(report, location, priority, action)
    check_admission(report, location, finding)
    blocking = finding.get("blocking")
    derived = action == "must-fix"
    if blocking is None:
        blocking = derived
    elif not isinstance(blocking, bool):
        report.add(location, "priority-action", "`blocking` must be a boolean when present")
    elif action in ACTIONS and blocking != derived:
        report.add(
            location,
            "priority-action",
            f"`blocking={str(blocking).lower()}` contradicts `action={action}`; `must-fix` is blocking and `consider` is not",
        )
    prose: dict[str, str | None] = {}
    for key in ("trigger", "impact", "change"):
        prose[key] = read_text(report, location, finding, key)
    prose["source"] = read_text(report, location, finding, "source", required=kind == "requirement")
    for key, text in prose.items():
        if text is not None:
            check_prose_labels(report, location, key, text)
    anchor = finding.get("anchor")
    check_anchor_input(report, f"{location}.anchor", anchor)
    fix = site = None
    if finding.get("fix") is not None:
        fix = compose_fix(report, f"{location}.fix", finding["fix"])
        fix_path = finding["fix"].get("path") if isinstance(finding["fix"], dict) else None
        anchor_path = anchor.get("path") if isinstance(anchor, dict) else None
        if isinstance(fix_path, str) and fix_path != anchor_path and prose["change"] is not None and fix_path not in prose["change"]:
            site = fix_path
    if identity is None or title is None or any(prose[key] is None for key in ("trigger", "impact", "change")):
        return None
    if priority not in PRIORITIES or action not in ACTIONS or kind not in KINDS or not isinstance(blocking, bool):
        return None
    shown = after_title(prose["change"], title)
    if site is not None:
        shown = shown or prose["change"]
        shown = f"In `{site}`:" + ("\n" if cd.FENCED.match(shown) else " ") + shown
    prose["change"] = shown
    paragraphs = [f"**[{priority}] [{action}] {title}**", render_finding_prose(prose)]
    if action == "consider" and priority != MINOR:
        paragraphs.append(PERMISSION_SENTENCE)
    trailer = (
        f"<!-- finding id={identity} head={head} priority={priority} action={action} "
        f"blocking={'true' if blocking else 'false'} kind={kind}"
    )
    if fix is not None:
        trailer += f" fix={fix}"
    trailer += " -->"
    item: dict[str, Any] = {
        "type": "finding",
        "id": identity,
        "markdown": "\n\n".join(paragraphs),
        "trailer": trailer,
        "priority": priority,
        "action": action,
        "blocking": blocking,
        "kind": kind,
        "anchor": anchor,
    }
    if fix is not None:
        item["fix"] = fix
    return item


def compose_question(report: Report, location: str, question: Any, head: str) -> dict[str, Any] | None:
    if not isinstance(question, dict):
        report.add(location, "schema", "a question must be an object")
        return None
    identity = read_id(report, location, question)
    title = read_line(report, location, question, "title")
    for key in ("priority", "blocking", "kind", "fix"):
        if question.get(key) is not None:
            report.add(location, "question-form", f"a question carries no `{key}`")
    prose = {key: read_text(report, location, question, key) for key in ("evidence", "why_it_matters", "answer")}
    for key, text in prose.items():
        if text is None:
            continue
        check_prose_labels(report, location, key, text)
        masked = mask_code(text)
        if "**Change:**" in masked:
            report.add(location, "question-form", f"`{key}` states a `**Change:**` field; a question requests no code change")
        if QUESTION_FRAMING in masked:
            report.add(location, "question-form", f"`{key}` contains the `{QUESTION_FRAMING}` framing; the composer adds it before `answer`")
    anchor = question.get("anchor")
    check_anchor_input(report, f"{location}.anchor", anchor)
    if identity is None or title is None or any(text is None for text in prose.values()):
        return None
    markdown = "\n\n".join(
        [
            f"**[Question] {title}**",
            after_label("**Evidence:**", prose["evidence"]),
            after_label("**Why it matters:**", prose["why_it_matters"]),
            after_label(f"**{QUESTION_FRAMING}.**", prose["answer"]),
        ]
    )
    return {
        "type": "question",
        "id": identity,
        "markdown": markdown,
        "trailer": f"<!-- question id={identity} head={head} action=question -->",
        "anchor": anchor,
    }


def compose_observation(report: Report, location: str, observation: Any) -> dict[str, Any] | None:
    if not isinstance(observation, dict):
        report.add(location, "schema", "an observation must be an object")
        return None
    fact = read_text(report, location, observation, "fact")
    evidence = read_text(report, location, observation, "evidence")
    if fact is None or evidence is None:
        return None
    for key, text in (("fact", fact), ("evidence", evidence)):
        check_prose_labels(report, location, key, text, observation=True)
    return {"type": "observation", "markdown": f"{fact} Evidence: {evidence}"}


def read_prior_item(report: Report, location: str, prior: Any) -> dict[str, Any] | None:
    if not isinstance(prior, dict):
        report.add(location, "schema", "a prior item must be an object")
        return None
    identity = read_id(report, location, prior)
    classification = prior.get("classification")
    if classification not in CLASSIFICATIONS:
        report.add(location, "prior-item", f"`classification` must be one of {list(CLASSIFICATIONS)}, not `{classification!r}`")
    action = prior.get("action")
    if action not in PRIOR_ACTIONS:
        report.add(location, "prior-item", f"`action` must be one of {list(PRIOR_ACTIONS)}, not `{action!r}`")
    note = read_line(report, location, prior, "note")
    if identity is None or classification not in CLASSIFICATIONS or action not in PRIOR_ACTIONS or note is None:
        return None
    return {"id": identity, "classification": classification, "action": action, "note": note}


def read_run(report: Report, run: Any) -> dict[str, Any] | None:
    if not isinstance(run, dict):
        report.add("run", "schema", "`run` must be an object")
        return None
    fields: dict[str, Any] = {}
    kind = run.get("target_kind", "pull-request")
    if kind not in ("pull-request", "range", "worktree"):
        report.add("run.target_kind", "schema", "expected pull-request, range, or worktree")
    fields["target_kind"] = kind
    fields["target"] = read_line(report, "run", run, "target") if kind == "range" else None
    tree = run.get("tree")
    if kind == "worktree" and (not isinstance(tree, str) or not COMMIT_SHA_RE.fullmatch(tree)):
        report.add("run.tree", "schema", "worktree requires a full 40-hex tree SHA")
    fields["tree"] = tree
    if kind in LOCAL:
        description = run.get("change_description")
        if not isinstance(description, str):
            report.add("run.change_description", "schema", "local targets require commit messages (empty string when none)")
        fields["change_description"] = description
        if run.get("merged") is not False or run.get("repository_url") is not None:
            report.add("run", "schema", "local targets require merged=false and omit repository_url")
    specs = run.get("specs", [])
    if not isinstance(specs, list) or not all(isinstance(s, str) and s.strip() and "\n" not in s for s in specs):
        report.add("run.specs", "schema", "`specs` must list the identities of caller-supplied issues or specs, one line each (empty for none)")
        specs = []
    fields["specs"] = specs
    supplied = run.get("supplied_inputs")
    if supplied not in SUPPLIED_INPUTS:
        report.add("run.supplied_inputs", "trailer-grammar", f"`supplied_inputs` must be one of {list(SUPPLIED_INPUTS)}, not `{supplied!r}`")
    elif (supplied == "yes") != bool(specs):
        report.add("run.supplied_inputs", "trailer-grammar",
                   f"`supplied_inputs={supplied}` contradicts {len(specs)} caller-supplied issue or spec identities in `specs`")
    fields["supplied_inputs"] = supplied
    execution = run.get("execution", "auto")
    if execution not in rc.EXECUTION:
        report.add("run.execution", "trailer-grammar", f"`execution` must be one of {list(rc.EXECUTION)}, not `{execution!r}`")
    fields["execution"] = execution
    for key in ("head", "base_sha", "merge_base"):
        value = run.get(key)
        if not isinstance(value, str) or not COMMIT_SHA_RE.match(value):
            report.add(f"run.{key}", "trailer-sha", f"`{key}` must be exactly 40 lowercase hexadecimal characters")
        fields[key] = value
    base_ref = run.get("base_ref")
    if not isinstance(base_ref, str) or not token(base_ref):
        report.add("run.base_ref", "trailer-grammar", "`base_ref` must be a single printable ASCII token")
    fields["base_ref"] = base_ref
    for retired, why in (("context", "the model-authored context digest is retired; the pull request's `packet_context` comes from the packet"),
                         ("publication_authorized", "review-code-publish alone decides whether a merged target publishes")):
        if retired in run:
            report.add(f"run.{retired}", "schema", f"omit `{retired}`: {why}")
    packet_context = run.get("packet_context")
    if kind in LOCAL:
        if packet_context is not None:
            report.add("run.packet_context", "trailer-grammar", "a local target has no packet, so it carries no `packet_context`")
        packet_context = "none"
    elif not isinstance(packet_context, str) or not DIGEST_RE.match(packet_context):
        report.add("run.packet_context", "trailer-grammar",
                   "`packet_context` must be the 64-character lowercase SHA-256 digest forge_packet.py computes from the packet")
    fields["packet_context"] = packet_context
    issues = run.get("issues")
    if not isinstance(issues, list) or not all(isinstance(issue, str) and ISSUE_RE.match(issue) for issue in issues):
        report.add("run.issues", "trailer-grammar", "`issues` must be a list of `owner/repo#number` coordinates (empty for none)")
        fields["issues"] = None
    else:
        fields["issues"] = ",".join(sorted(issues)) if issues else "none"
    for key in COVERAGE_FACTS:
        value = run.get(key)
        if value not in COVERAGE:
            report.add(f"run.{key}", "trailer-grammar", f"`{key}` must be one of {list(COVERAGE)}, not `{value!r}`")
        fields[key] = value
    for key in ("files", "verification"):
        if fields[key] == "incomplete" and fields["coverage"] == "complete":
            report.add("run.coverage", "coverage-gaps", f"`run.{key}=incomplete` contradicts `run.coverage=complete`")
    if fields["coverage"] == "incomplete" and fields["files"] == fields["verification"] == "complete":
        report.add("run.coverage", "coverage-gaps", "`run.coverage=incomplete` with every file reviewed and nothing outstanding; "
                   "a gap tied to no file, such as a check that never ran, goes in `outstanding` so the next round settles "
                   "or reports it")
    merged = run.get("merged")
    if not isinstance(merged, bool):
        report.add(
            "run.merged",
            "schema",
            "`merged` must be a boolean recorded from the pinned packet; a missing `merged` is a gap to report to the caller, not something to infer",
        )
    fields["merged"] = merged
    prior_head = run.get("prior_head")
    if prior_head is not None and (not isinstance(prior_head, str) or not COMMIT_SHA_RE.match(prior_head)):
        report.add("run.prior_head", "trailer-sha", "`prior_head` must be exactly 40 lowercase hexadecimal characters when present")
    fields["prior_head"] = prior_head
    repository_url = run.get("repository_url")
    if repository_url is not None and (not isinstance(repository_url, str) or not REPOSITORY_URL_RE.match(repository_url)):
        report.add("run.repository_url", "schema", "`repository_url` must be the base repository's canonical http(s) web URL when present")
        repository_url = None
    fields["repository_url"] = repository_url
    return fields


class Ambiguity(TypedDict):
    term: str
    readings: list[str]
    applied: str


class Outstanding(TypedDict):
    id: str
    claim: str
    settled_by: str


def read_summary(report: Report, summary: Any, run: dict[str, Any] | None,
                 files: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not isinstance(summary, dict):
        report.add("summary", "schema", "`summary` must be an object")
        return None
    fields: dict[str, Any] = {}
    status = summary.get("status")
    if status not in STATUSES:
        report.add("summary.status", "status-consistency", f"`status` must be one of {list(STATUSES)}, not `{status!r}`; the reviewer selects it")
    fields["status"] = status
    if "gating" in summary:
        report.add("summary.gating", "publication-boundary", "inspect composition is advisory; omit `gating` and let the publisher select --emit-batch --event")
    for key in ("intent", "issue_fit", "coverage"):
        fields[key] = read_text(report, "summary", summary, key)
        if fields[key] is not None:
            for match in re.finditer(r"\*\*(Intent|Issue fit|Coverage|Reviewed|Mode):\*\*", mask_code(fields[key])):
                report.add(f"summary.{key}", "field-label", f"`{key}` contains the composer-owned label `{match.group(0)}` outside code")
    ambiguities = summary.get("ambiguities", [])
    if not isinstance(ambiguities, list):
        report.add("summary.ambiguities", "schema", "`ambiguities` must be a list")
        ambiguities = []
    entries: list[Ambiguity] = []
    for index, ambiguity in enumerate(ambiguities):
        location = f"summary.ambiguities[{index}]"
        if not isinstance(ambiguity, dict):
            report.add(location, "schema", "an ambiguity must be an object")
            continue
        term = read_line(report, location, ambiguity, "term")
        applied = read_line(report, location, ambiguity, "applied")
        readings = ambiguity.get("readings")
        if not isinstance(readings, list) or len(readings) < 2 or not all(isinstance(r, str) and r.strip() and "\n" not in r for r in readings):
            report.add(location, "schema", "`readings` must list at least two supportable readings, each one line")
            continue
        if term is not None and applied is not None:
            entries.append({"term": term, "readings": readings, "applied": applied})
    fields["ambiguities"] = entries
    unread = [row for row in files if row["state"] == "unreviewed"]
    if run is not None and run["files"] == "incomplete" and not unread:
        report.add("record.files", "coverage-gaps", "name each unreviewed file in `record.files`")
    if run is not None and run["files"] == "complete" and unread:
        report.add("record.files", "coverage-gaps", "`run.files=complete` conflicts with unreviewed files in `record.files`")
    if "coverage_gaps" in summary and not same_set(summary["coverage_gaps"], [row["path"] for row in unread]):
        report.add("summary.coverage_gaps", "coverage-gaps", "omit `coverage_gaps`. The finalizer lists the unreviewed paths "
                   "from `record.files` with each optional `reason`. Work unrelated to a file goes in `outstanding`")
    fields["coverage_gaps"] = [code(row["path"]) + (f" — {row['reason']}" if row.get("reason") else "") for row in unread]
    fields["check_details"] = read_lines(report, "summary.check_details", summary.get("check_details", []))
    return fields


def check_status(
    report: Report,
    status: Any,
    coverage: Any,
    findings: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    priors: list[dict[str, Any]],
) -> None:
    """The mechanical implications of the output contract's status precedence.

    A must-fix finding, or a prior must-fix item that is still open, not
    verifiable, or disputed, is an unsettled blocker and forces ``Changes
    Requested``; with no blocker, incomplete coverage forces ``Incomplete``;
    ``Needs Information`` needs an open question. Whether an open question could
    change the verdict stays the reviewer's choice between ``Needs Information``
    and ``Approved``.
    """
    if status not in STATUSES:
        return
    blockers = [f["id"] for f in findings if f["action"] == "must-fix"]
    blockers += [p["id"] for p in priors if p["action"] == "must-fix" and p["classification"] in OPEN_CLASSIFICATIONS]
    open_questions = len(questions) + sum(1 for p in priors if p["action"] == "question" and p["classification"] in OPEN_CLASSIFICATIONS)
    if blockers and status != "Changes Requested":
        report.add(
            "summary.status",
            "status-consistency",
            f"`{status}` contradicts the unsettled must-fix item(s) {', '.join(f'`{b}`' for b in blockers)}; "
            "an unsettled blocker is `Changes Requested`",
        )
    elif not blockers and status == "Changes Requested":
        report.add("summary.status", "status-consistency", "`Changes Requested` needs an unsettled must-fix finding or prior item; none is supplied")
    if not blockers and coverage == "incomplete" and status != "Incomplete":
        report.add("summary.status", "status-consistency", f"`{status}` contradicts `run.coverage=incomplete` with no known blocker; that is `Incomplete`")
    if coverage == "complete" and status == "Incomplete":
        report.add("summary.status", "status-consistency", "`Incomplete` contradicts `run.coverage=complete`; name the gap or select another status")
    if status == "Needs Information" and open_questions == 0:
        report.add("summary.status", "status-consistency", "`Needs Information` needs at least one open question; none is supplied")


def check_identities(
    report: Report,
    findings: list[tuple[str, dict[str, Any]]],
    questions: list[tuple[str, dict[str, Any]]],
    priors: list[tuple[str, dict[str, Any]]],
    carried: bool = False,
    minor_priors: set[str] = frozenset(),
) -> None:
    """Stable ids name one item; a pull-request prior item is answered on its thread, never posted again. On a local
    ``prior_record`` run (``carried``) an open prior item is instead carried as a rendered item under its own id. So is
    a pull request's prior minor finding (``minor_priors``), which has no thread to answer on."""
    seen: dict[str, str] = {}
    for location, item in findings + questions:
        if item["id"] in seen:
            report.add(location, "stable-id", f"`id={item['id']}` is already used by {seen[item['id']]}; a stable id names one defect concept")
        seen[item["id"]] = location
    prior_seen: dict[str, str] = {}
    new_types = {item["id"]: ("finding" if item["type"] == "finding" else "question") for _l, item in findings + questions}
    for location, prior in priors:
        if prior["id"] in prior_seen:
            report.add(location, "stable-id", f"prior item `{prior['id']}` is already listed by {prior_seen[prior['id']]}")
        prior_seen[prior["id"]] = location
        prior_type = "question" if prior["action"] == "question" else "finding"
        if not carried and prior["id"] in minor_priors:
            if prior["action"] != "consider":
                report.add(location, "prior-item", f"prior minor finding `{prior['id']}` was `consider`; put any new rating in its `keep` answer")
            if prior["classification"] in OPEN_CLASSIFICATIONS and new_types.get(prior["id"]) != "finding":
                report.add(location, "stable-id", f"prior minor finding `{prior['id']}` is {prior['classification']} and has no "
                           "thread, so this review shows it again; keep a candidate under its `id`")
        if carried or prior["id"] in minor_priors:
            if new_types.get(prior["id"]) is not None and prior["classification"] not in OPEN_CLASSIFICATIONS:
                report.add(location, "stable-id", f"prior {prior_type} `{prior['id']}` is {prior['classification']}, so it is "
                           "settled and not rendered again; a new defect takes a new id")
        elif new_types.get(prior["id"]) == prior_type:
            report.add(
                location,
                "stable-id",
                f"prior {prior_type} `{prior['id']}` is replied to on its existing thread under references/prior-state.md; "
                f"a new {prior_type} with the same id would post a duplicate comment",
            )


def require_file_sides(report: Report, items: list[tuple[str, dict[str, Any]]]) -> None:
    """Without a store there is no pinned manifest to derive a file anchor's side from."""
    for location, item in items:
        anchor = item.get("anchor")
        if isinstance(anchor, dict) and anchor.get("type") == "file" and "side" not in anchor:
            report.add(
                f"{location}.anchor",
                "anchor-provenance",
                "without `--store` a file anchor names its `side`: `LEFT` for a file the change deletes, `RIGHT` for a file at the head, "
                "or `UNKNOWN` when the path or revision is unestablished; with `--store` the pinned manifest supplies it",
            )


def check_store(report: Report, store: dict[str, Any], run: dict[str, Any], items: list[tuple[str, dict[str, Any]]]) -> None:
    """Check anchors against the persisted review context's pinned manifest and run identity, and derive an
    omitted file-anchor side the manifest establishes."""
    if store.get("format") != rc.STORE_FORMAT or not isinstance(store.get("context"), dict):
        report.add("store", "schema", f"expected a `{rc.STORE_FORMAT}` envelope with a `context` object from review_context.py --store")
        return
    context = store["context"]
    if run.get("target_kind") == "worktree":
        snapshot = context.get("snapshot", {})
        if not isinstance(snapshot, dict) or snapshot.get("tree") != run.get("tree") or snapshot.get("head") != run.get("head"):
            report.add("run.tree", "run-identity", "worktree identity disagrees with the store's snapshot")
    for key, run_key in (("head", "head"), ("merge_base", "merge_base")):
        if context.get(key) != run.get(run_key):
            report.add(f"run.{run_key}", "run-identity", f"the store was built for {key} `{context.get(key)}`, not `{run.get(run_key)}`")
    delta = context.get("delta")
    if isinstance(delta, dict) and run.get("prior_head") not in (None, delta.get("prior_head")):
        report.add("run.prior_head", "run-identity", f"the store was built for prior head `{delta.get('prior_head')}`, not "
                   f"`{run.get('prior_head')}`")
    manifest = context.get("manifest")
    if not isinstance(manifest, list):
        report.add("store", "schema", "the store carries no `manifest` list")
        return
    known: set[str] = set()
    deleted: set[str] = set()
    added: set[str] = set()
    file_sides: dict[str, set[str | None]] = {}
    old_paths: dict[str, str] = {}
    for entry in manifest:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            continue
        known.add(entry["path"])
        file_sides.setdefault(entry["path"], set()).add(MANIFEST_FILE_SIDES.get(str(entry.get("status", ""))[:1]))
        if isinstance(entry.get("old_path"), str) and entry["old_path"]:
            old_paths[entry["path"]] = entry["old_path"]
        if str(entry.get("status", "")).startswith("D"):
            deleted.add(entry["path"])
        if str(entry.get("status", "")).startswith("A"):
            added.add(entry["path"])
    for location, item in items:
        anchor = item.get("anchor")
        if not isinstance(anchor, dict) or not isinstance(anchor.get("path"), str):
            continue
        path = anchor["path"]
        if path not in known:
            report.add(f"{location}.anchor", "anchor-provenance", f"`{path}` is not in the pinned merge-base manifest; an anchor names a changed file")
            continue
        if anchor.get("type") == "file" and "side" not in anchor:
            derived = file_sides[path]
            if len(derived) == 1 and None not in derived:
                item["anchor"] = {**anchor, "side": next(iter(derived))}
            else:
                report.add(
                    f"{location}.anchor",
                    "anchor-provenance",
                    f"the pinned manifest does not establish one revision for `{path}`, so the file anchor names its `side`: "
                    "`UNKNOWN` with the missing evidence explained in the item, unless other evidence establishes `LEFT` or `RIGHT`",
                )
            continue
        side = anchor.get("side")
        if path in deleted and side == "RIGHT":
            report.add(f"{location}.anchor", "anchor-provenance", f"`{path}` is a `D` entry of the pinned manifest, so its side is `LEFT`, not `RIGHT`")
        elif anchor.get("type") == "line" and path in added and side == "LEFT":
            report.add(f"{location}.anchor", "anchor-provenance", f"`{path}` is an `A` entry of the pinned manifest, so its side is `RIGHT`, not `LEFT`")
        elif anchor.get("type") == "file" and path not in deleted and side == "LEFT":
            report.add(f"{location}.anchor", "anchor-provenance", f"`{path}` is not a `D` entry of the pinned manifest, so `LEFT` does not apply")
        elif is_minor(item) and anchor.get("type") == "line" and side == "LEFT" and path in old_paths:
            item["anchor"] = {**anchor, "base_path": old_paths[path]}


def index_entry(item: dict[str, Any], title: str, fragment: str) -> str:
    if item["type"] == "finding":
        return f"- [{item['priority']}] [{item['action']}] {title} — {fragment}"
    return f"- [Question] {title} — {fragment}"


def body_carried(item: dict[str, Any], fragment: str) -> str:
    return f"{item['markdown']}\n\n{fragment}\n\n{item['trailer']}"


def minor_entry(number: int, item: dict[str, Any], fragment: str) -> str:
    """One numbered entry; the hidden trailer keeps the priority, action and stable id."""
    return f"**{number}. {minor_prose(item)}\n\n{fragment}\n\n{item['trailer']}"


def compose_body(
    report: Report,
    run: dict[str, Any],
    summary: dict[str, Any],
    findings: list[tuple[str, dict[str, Any], str]],
    questions: list[tuple[str, dict[str, Any], str]],
    observations: list[dict[str, Any]],
    priors: list[dict[str, Any]],
    outstanding: list[Outstanding],
    premises: list[dict[str, str]],
    trailer: str,
    minor_priors: set[str],
) -> str:
    identity: LinkTarget = {"head": run["head"], "merge_base": run["merge_base"], "repository_url": run["repository_url"]}
    fragments: dict[str, str] = {}
    for location, item, _title in findings + questions:
        fragment = render_reference(item, identity)
        if fragment is None:
            report.add(f"{location}.anchor", "anchor-shape", "cannot render a coordinate fragment from this anchor or fix")
            fragment = ""
        fragments[location] = fragment

    minor = [(l, f) for l, f, _t in findings if is_minor(f)]
    must_fix = sum(1 for _l, f, _t in findings if f["action"] == "must-fix")
    consider = len(findings) - must_fix - len(minor)
    shown = {f["id"] for _l, f, _t in findings}
    # An open minor item is shown again as this run's finding, so it is not listed a second time as a prior one.
    again = [p for p in priors if p["id"] in shown and p["id"] in minor_priors]
    listed = [p for p in priors if p not in again]
    open_priors = [p for p in listed if p["classification"] in ("still-open", "not-verifiable")]
    disputed = [p for p in listed if p["classification"] == "disputed"]
    counts: list[str] = []
    if must_fix:
        counts.append(plural(must_fix, "must-fix finding"))
    if consider:
        counts.append(plural(consider, "optional improvement"))
    if minor:
        counts.append(plural(len(minor), "minor finding"))
    if questions:
        counts.append(plural(len(questions), "open question"))
    if open_priors:
        counts.append(f"{plural(len(open_priors), 'prior item')} still open")
    if disputed:
        counts.append(plural(len(disputed), "disputed prior finding"))
    status = summary["status"]
    if status in ADVISORY_STATUSES:
        status += " (advisory)"
    count_text = ", ".join(counts) if counts else "no findings"
    if summary["status"] == "Approved" and (consider or minor):
        count_text = "no must-fix findings; " + count_text
    first = f"**{status}** — {count_text}."
    if run["prior_head"] is not None:
        first += f" Delta review of `{abbreviate(run['prior_head'])}..{abbreviate(run['head'])}`."
    paragraphs = [first]
    if run["merged"]:
        paragraphs.append(MODE_LINE)
    if run["execution"] == "none":
        paragraphs.append(EXECUTION_LINE)
    reviewed = f"`{abbreviate(run['head'])}` against merge-base `{abbreviate(run['merge_base'])}`."
    issue_fit = summary["issue_fit"]
    if run["target_kind"] != "pull-request":
        if run["target_kind"] == "worktree":
            reviewed = f"Working tree snapshot `{run['head']}` (tree `{run['tree']}`) against merge-base `{abbreviate(run['merge_base'])}`."
        else:
            reviewed = f"Range `{run['target']}`: {reviewed}"
        sources = []
        if run["issues"] != "none":
            sources.append("originating issues")
        if run["specs"]:
            sources.append("user-supplied spec")
        if run["change_description"].strip():
            sources.append("commit messages in the range")
        source = "; ".join(sources) if sources else "no source (no issue, spec, or commit messages)"
        issue_fit += f" Source: {source}."
    details = [f"**Intent:** {summary['intent']}", f"**Issue fit:** {issue_fit}", f"**Reviewed:** {reviewed}"]
    if summary["check_details"]:
        details.append("**Checks:**\n\n" + "\n".join(f"- {check}" for check in summary["check_details"]))

    heading = len(paragraphs)
    inline = [(l, f, t) for l, f, t in findings if f["anchor"].get("type") == "line" and not is_minor(f)]
    unanchored = [(l, f, t) for l, f, t in findings if f["anchor"].get("type") != "line" and not is_minor(f)]
    if inline:
        paragraphs.append("## Findings\n\n" + "\n".join(index_entry(f, t, fragments[l]) for l, f, t in inline))
    if questions:
        entries = [
            index_entry(q, t, fragments[l]) if q["anchor"].get("type") == "line" else body_carried(q, fragments[l])
            for l, q, t in questions
        ]
        paragraphs.append("## Open questions\n\n" + "\n\n".join(entries))
    if observations:
        details.append("## Observations\n\n" + "\n".join(f"- {o['markdown']}" for o in observations))
    if summary["ambiguities"]:
        lines = []
        for entry in summary["ambiguities"]:
            readings = "; ".join(f"({chr(97 + i)}) {r}" for i, r in enumerate(entry["readings"]))
            lines.append(f"- **{entry['term']}** — {readings}. Applied: {entry['applied']}")
        paragraphs.append("## Ambiguities\n\n" + "\n".join(lines))
    if unanchored:
        paragraphs.append(f"## Unanchored findings\n\n{UNANCHORED_NOTE}\n\n" + "\n\n".join(body_carried(f, fragments[l]) for l, f, t in unanchored))
    if disputed:
        paragraphs.append("## Disputed\n\n" + "\n".join(f"- `{p['id']}` — disputed: {p['note']}" for p in disputed))
    if open_priors:
        paragraphs.append("## Prior findings\n\n" + "\n".join(f"- `{p['id']}` — {p['classification']}: {p['note']}" for p in open_priors))
    if again:
        details.append("## Prior minor findings shown again\n\n" + "\n".join(f"- `{p['id']}` — {p['classification']}: {p['note']}" for p in again))
    settled = [p for p in listed if p["classification"] in ("fixed", "accepted", "obsolete")]
    if settled:
        details.append("## Settled findings\n\n" + "\n".join(f"- `{p['id']}` — {p['classification']}: {p['note']}" for p in settled))
    if premises:
        details.append("## Settled premises\n\n" + "\n".join(
            f"- `{p['id']}` ({p['area']}) at `{p['head']}` — {p['premise']}" for p in premises))
    if outstanding:
        paragraphs.append("## Unfinished verification\n\n" + "\n".join(
            f"- `{item['id']}` — {item['claim']} Settled by: {item['settled_by']}" for item in outstanding))
    if summary["coverage_gaps"]:
        paragraphs.append("## Coverage gaps\n\n" + "\n".join(f"- {gap}" for gap in summary["coverage_gaps"]))
    if minor:
        opening = "<details open>" if len(paragraphs) == heading else "<details>"
        paragraphs.append(f"{opening}\n<summary><b>Minor findings ({len(minor)})</b></summary>\n\n{MINOR_NOTE}\n\n" + "\n\n".join(
            minor_entry(n, f, fragments[l]) for n, (l, f) in enumerate(minor, 1)) + "\n\n</details>")
    if run["target_kind"] == "worktree":
        target = f"working tree `{run['head']}`"
    else:
        target = f"`{abbreviate(run['head'])}`"
    paragraphs.append(f"Reviewed {target}. {summary['coverage']}")
    paragraphs.append("<details>\n<summary>Review details</summary>\n\n" + "\n\n".join(details) + "\n\n</details>")
    paragraphs.append(trailer)
    return "\n\n".join(paragraphs) + "\n"


def translate(line: str, locations: list[str]) -> str:
    """Rewrite a validator violation's ``items[<n>]`` to the composition input location it came from."""

    def replace(match: re.Match[str]) -> str:
        index = int(match.group("index"))
        return locations[index] if index < len(locations) else match.group(0)

    return ITEM_INDEX_RE.sub(replace, line)


def read_rows(report: Report, location: str, value: Any, keys: tuple[str, ...]) -> list[tuple[str, dict[str, Any]]]:
    """``(location, row)`` for each object whose named keys are non-empty single lines, at its input index; a row
    missing one is reported and skipped, and later violations still name the surviving rows' own indexes."""
    if not isinstance(value, list):
        report.add(location, "schema", f"`{location.rsplit('.', 1)[-1]}` must be a list of objects")
        return []
    rows: list[tuple[str, dict[str, Any]]] = []
    for index, raw in enumerate(value):
        where = f"{location}[{index}]"
        if not isinstance(raw, dict):
            report.add(where, "schema", f"expected an object with {', '.join(keys)}")
        elif None not in [read_line(report, where, raw, key) for key in keys]:
            rows.append((where, raw))
    return rows


def read_lines(report: Report, location: str, value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() and "\n" not in v for v in value):
        report.add(location, "schema", f"`{location.rsplit('.', 1)[-1]}` must be a list of one-line entries")
        return []
    return value


def task_id(entry: str) -> str:
    """The id an outstanding entry written as `<id>: <reason>` names."""
    return entry.split(":", 1)[0].strip()


def load_object(path: str) -> tuple[dict[str, Any] | None, str]:
    """A JSON object read from an absolute path, or ``None`` and why it cannot establish anything."""
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError) as error:
        return None, f"cannot be read ({error.__class__.__name__})"
    return (value, "") if isinstance(value, dict) else (None, "is not a JSON object")


def finalization_problem(doc: dict[str, Any]) -> str:
    """Why a record's finalization cannot be consumed, or ``""``.

    A record is consumable only when it names this protocol and the report it names exists: finalization promotes
    that report last, so an interrupted run never reads as success. A record without ``finalization``, or naming any
    other protocol, establishes nothing.
    """
    finalization = doc.get("finalization")
    if finalization is None:
        return "carries no finalization marker"
    protocol = finalization.get("protocol") if isinstance(finalization, dict) else None
    if protocol != FINALIZATION_PROTOCOL:
        return f"names finalization protocol {json.dumps(protocol)}, not `{FINALIZATION_PROTOCOL}`"
    report = finalization.get("report")
    if not isinstance(report, str) or not report.startswith("/"):
        return "names no absolute finalization report"
    if not os.path.isfile(report):
        return f"names finalization report `{report}`, which does not exist, so its finalization did not complete"
    return ""


# --- prior record ---------------------------------------------------------------------------------------------------


def same_path(explicit: Any, owned: str) -> bool:
    return isinstance(explicit, str) and (os.path.abspath(explicit) == os.path.abspath(owned)
                                          or os.path.realpath(explicit) == os.path.realpath(owned))


ADDRESS_PART = ("may hold part of an address, which can include a login: once percent-decoded, a part of the name or a file "
                "URI's host has a `:`, `?`, `#`, `%`, `[`, `]`, `/` or an `@` that does not start the name")


def holds_address_part(repository: str) -> bool:
    """Whether a repository value may carry a login, a port or a token from a remote address.

    Absolute paths may hold any character. In a file URI only the host can hold a login.
    """
    if repository.startswith("/"):
        return False
    file_uri = re.match(r"file:(?://([^/]*)|(?=/))", repository, re.IGNORECASE)
    if file_uri:
        host = file_uri[1] or ""
        ipv6 = re.fullmatch(r"\[[0-9a-f:.]+\]", host, re.IGNORECASE)
        return not ipv6 and rc.URL_PUNCTUATION.search(urllib.parse.unquote(host)) is not None
    first, *rest = (urllib.parse.unquote(part) for part in repository.split("/"))
    return any(rc.URL_PUNCTUATION.search(part) for part in (first.removeprefix("@"), *rest))


class PriorItem(TypedDict):
    type: Literal["finding", "question"]
    action: str


class PriorState(TypedDict):
    path: str
    doc: dict[str, Any]
    head: str
    base_ref: str
    base_sha: str
    files: Literal["complete", "incomplete"]
    repository: str
    lineage: list[str]
    items: dict[str, PriorItem]
    minor: set[str]
    outstanding: list[str]
    settled: dict[str, dict[str, Any]]


def load_prior(path: str) -> tuple[PriorState | None, list[str]]:
    """The state a ``prior_record`` run continues, or ``None`` and one refusal line per reason.

    A prior record is a finalized ``review-code-record/1`` of a local target. Its open items are the findings and
    questions it renders; a record written before this schema (an implementation-gate record or an addenda chain)
    is not a prior record.
    """
    report = Report()
    where = "prior_record"
    if not isinstance(path, str) or not path.startswith("/"):
        report.add(where, "prior-record", f"`{path}` is not an absolute path")
        return None, report.lines
    doc, why = load_object(path)
    if doc is None:
        report.add(where, "prior-record", f"`{path}` {why}")
        return None, report.lines
    if doc.get("schema") != RECORD_SCHEMA:
        report.add(where, "prior-record", f"`{path}` is a {json.dumps(doc.get('schema'))} record, not `{RECORD_SCHEMA}`; review "
                   "an earlier record's head in full from its base without a prior record, and say so in coverage")
        return None, report.lines
    why = finalization_problem(doc)
    if why:
        report.add(where, "prior-record", f"`{path}` {why}")
        return None, report.lines
    run, record = doc.get("run"), doc.get("record")
    verification = record.get("verification") if isinstance(record, dict) else None
    lineage = doc.get("lineage")
    if not (isinstance(run, dict) and isinstance(record, dict) and isinstance(verification, dict)
            and isinstance(verification.get("tasks"), list)
            and isinstance(verification.get("outstanding"), list)
            and isinstance(lineage, list) and all(isinstance(entry, str) and entry.startswith("/") for entry in lineage)
            and isinstance(doc.get("items"), list)):
        report.add(where, "prior-record", f"`{path}` lacks the record's run, verification, items or lineage")
        return None, report.lines
    if run.get("target_kind") not in LOCAL:
        report.add(where, "prior-record", f"`{path}` reviewed a {run.get('target_kind')}; a prior record continues a local target")
        return None, report.lines
    if not (all(isinstance(run.get(k), str) for k in ("head", "base_ref", "base_sha"))
            and isinstance(record.get("repository"), str) and isinstance(record.get("files"), list)):
        report.add(where, "prior-record", f"`{path}` lacks the prior run identity or file accounting")
        return None, report.lines
    if holds_address_part(record["repository"]):
        report.add(where, "prior-record", f"`{path}` has a repository name that {ADDRESS_PART}; "
                   "start a fresh review without a prior record, and say so in coverage")
        return None, report.lines
    items: dict[str, PriorItem] = {}
    for item in doc["items"]:
        if not isinstance(item, dict) or item.get("type") not in ("finding", "question", "observation"):
            report.add(where, "prior-record", f"`{path}` has an invalid prior item")
            return None, report.lines
        if item["type"] == "observation":
            continue
        action = item.get("action") if item["type"] == "finding" else "question"
        if (not isinstance(item.get("id"), str) or not item["id"] or item["id"] in items
                or not isinstance(action, str) or (item["type"] == "finding" and action not in ("must-fix", "consider"))):
            report.add(where, "prior-record", f"`{path}` has a missing or duplicate item id or invalid action")
            return None, report.lines
        items[item["id"]] = {"type": item["type"], "action": action}
    routed = record.get("routed")
    unrecoverable = routed.get("unrecoverable_inputs") if isinstance(routed, dict) else None
    unfinished = verification["outstanding"] + (unrecoverable if isinstance(unrecoverable, list) else [])
    return {
        "path": path, "doc": doc, "head": run["head"], "base_ref": run["base_ref"], "base_sha": run["base_sha"],
        "files": "incomplete" if any(isinstance(row, dict) and row.get("state") == "unreviewed" for row in record.get("files") or [])
                 else "complete",
        "repository": record["repository"], "lineage": list(lineage), "items": items,
        "minor": {item["id"] for item in doc["items"] if is_minor(item)},
        # A record finalized before workflow v5b-34 wrote each outstanding entry as `<id>: <reason>`, and one before
        # v5b-39 kept inputs it could not recover in `routed`.
        "outstanding": [task_id(e) if isinstance(e, str) else e["id"] for e in unfinished
                        if isinstance(e, str) or isinstance(e, dict) and isinstance(e.get("id"), str)],
        # A record finalized before workflow v5b-35 carries no premises.
        "settled": {p["id"]: p for p in settled_premises(run["head"], verification["tasks"],
                                                          verification.get("carried_premises") or [])},
    }, []


def settled_premises(head: Any, tasks: list[Any], carried: Any) -> list[dict[str, Any]]:
    """The premises a record settles: its `holds` premise tasks, at its head, then the ones it carried."""
    settled = [{"id": t["id"], "area": t.get("area"), "premise": t.get("premise"), "head": head} for t in tasks
               if isinstance(t, dict) and t.get("type") == "safety-premise" and t.get("ruling") == "holds"
               and isinstance(t.get("id"), str)]
    if isinstance(carried, list):
        settled += [p for p in carried if isinstance(p, dict) and isinstance(p.get("id"), str)]
    return settled


def check_prior(report: Report, prior: PriorState, run: dict[str, Any], record: Any, items: list[dict[str, Any]],
                priors: list[tuple[str, dict[str, Any]]], tasks: list[dict[str, Any]], outstanding: list[str],
                checks: set[str], carried_premises: list[dict[str, str]]) -> None:
    """What a ``prior_record`` run keeps from its prior: identity, classified open items and surviving state."""
    if run["target_kind"] not in LOCAL:
        report.add("prior_record", "prior-record", "a prior record continues a local target; a pull request carries prior state from its packet")
        return
    repository = record.get("repository") if isinstance(record, dict) else None
    if not (repository == prior["repository"] or (isinstance(repository, str) and isinstance(prior["repository"], str)
                                                   and repository.startswith("/") and same_path(repository, prior["repository"]))):
        report.add("record.repository", "prior-record", f"reviews {json.dumps(repository)}, but the prior record reviewed "
                   f"{json.dumps(prior['repository'])}. If both name this repository, set `record.repository` to the prior "
                   "value. If that value holds part of a login, host, port or token, start a fresh review instead")
    for key in ("base_ref", "base_sha"):
        if run.get(key) != prior[key]:
            report.add(f"run.{key}", "prior-record", f"`{run.get(key)}` differs from the prior record's `{prior[key]}`; a "
                       "re-review after fixes keeps its base")
    if run.get("prior_head") is not None and run["prior_head"] != prior["head"]:
        report.add("run.prior_head", "prior-record", f"a delta review from the prior record starts at its head `{prior['head']}`")
    elif run.get("prior_head") is not None and prior["files"] != "complete":
        report.add("run.prior_head", "prior-record", "the prior record left a changed file unreviewed, so this run reviews the "
                   "full diff, not the delta")
    check_execution(report, run, [fp.execution_of(prior["doc"]["run"])])

    rendered = {item["id"]: item for item in items if item["type"] in ("finding", "question")}
    classified: dict[str, dict[str, Any]] = {}
    for location, item in priors:
        classified[item["id"]] = item
        earlier = prior["items"].get(item["id"])
        if earlier is None:
            report.add(location, "prior-record", f"`{item['id']}` is not an open item of the prior record")
            continue
        if item["action"] != earlier["action"]:
            report.add(location, "prior-record", f"`{item['id']}` was `{earlier['action']}` in the prior record, not `{item['action']}`")
        if item["classification"] in OPEN_CLASSIFICATIONS:
            again = rendered.get(item["id"])
            if again is None or again["type"] != earlier["type"]:
                report.add(location, "prior-record", f"open prior {earlier['type']} `{item['id']}` is {item['classification']}, so this "
                           "record renders it again under its id; the record is complete without the prior")
            elif earlier["action"] == "must-fix" and again.get("action") != "must-fix":
                report.add(location, "prior-record", f"open prior must-fix `{item['id']}` stays `must-fix` until a classification "
                           "settles it")
    for identity in prior["items"]:
        if identity not in classified:
            report.add("prior_items", "prior-record", f"the prior record's open item `{identity}` is unclassified; classify "
                       "every open prior finding and question")

    for premise in carried_premises:
        if prior["settled"].get(premise["id"]) != premise:
            report.add("record.verification.carried_premises", "prior-record", f"the prior record settled no premise "
                       f"`{premise['id']}` with this area and text at `{premise['head']}`; a premise no earlier round settled "
                       "is challenged before the review approves")
    settled = {task["id"] for task in tasks}
    for entry in prior["outstanding"]:
        if entry not in outstanding and entry not in settled and entry not in checks:
            report.add("record.verification.outstanding", "prior-record", f"drops `{entry}`; outstanding work survives until a "
                       "task in this run, or a check it records at its head, settles it")


def check_execution(report: Report, run: dict[str, Any], earlier: list[str]) -> None:
    """A delta relies on the prior review for the rest of the change, so both must use one execution setting."""
    if earlier and run["prior_head"] is not None and run["execution"] not in earlier:
        report.add("run.prior_head", "run-identity", f"the prior review used `execution={earlier[0]}` and this run uses "
                   f"`{run['execution']}`, so review the full diff and omit `run.prior_head`")


def check_minor_priors(report: Report, packet: Any, store: Any, priors: list[tuple[str, dict[str, Any]]]) -> set[str]:
    """The ids of the minor findings that only earlier summaries in the packet carry, once this run classifies its own.

    They have no thread to answer on, so a re-review that skips one would lose it. The packet does not say which author
    is this reviewer. When several published a review at the prior head, classifying one author's findings is enough.
    """
    if not isinstance(packet, dict):
        return set()
    minor = fp.minor_ids(packet)
    prior_head = object_or_empty(object_or_empty(object_or_empty(store).get("context")).get("delta")).get("prior_head")
    classified = {item["id"] for _location, item in priors}
    missing = [[identity for identity in fp.minor_findings(review) if identity in minor - classified]
               for review in fp.latest_reviews(packet)
               if prior_head is not None and object_or_empty(fp.run_trailer(review["body"])).get("head") == prior_head]
    for identity in min(missing, key=len, default=[]):
        report.add("prior_items", "prior-item", f"the prior review's minor finding `{identity}` is unclassified; check it at head "
                   "and classify it")
    return minor


def read_outstanding(report: Report, where: str, value: Any) -> list[Outstanding]:
    """Each unfinished required verification item, with what it claims and what would settle it."""
    rows = read_rows(report, where, value, OUTSTANDING_KEYS)
    for location, row in rows:
        for key in row.keys() - set(OUTSTANDING_KEYS):
            report.add(location, "schema", f"unknown key `{key}`; an outstanding item has {list(OUTSTANDING_KEYS)}")
    return [{"id": row["id"], "claim": row["claim"], "settled_by": row["settled_by"]} for _location, row in rows]


def read_carried_premises(report: Report, where: str, value: Any, run: dict[str, Any],
                          prior: PriorState | None) -> list[dict[str, str]]:
    """Each premise an earlier round settled that this delta review carries without challenging it again."""
    rows = read_rows(report, where, value, CARRIED_PREMISE_KEYS)
    if rows and run.get("prior_head") is None:
        report.add(where, "verification", "only a delta review carries settled premises, and it sets `run.prior_head`; a "
                   "full review challenges each premise its conclusion needs")
    elif rows and run.get("target_kind") in LOCAL and prior is None:
        report.add(where, "prior-record", "a local target carries settled premises only from a prior record")
    for location, row in rows:
        for key in row.keys() - set(CARRIED_PREMISE_KEYS):
            report.add(location, "schema", f"unknown key `{key}`; a carried premise has {list(CARRIED_PREMISE_KEYS)}")
        if row["area"] not in PREMISE_AREAS:
            report.add(location, "verification", f"`area` must be one of {list(PREMISE_AREAS)}")
        if not COMMIT_SHA_RE.match(row["head"]):
            report.add(location, "trailer-sha", "`head` must be exactly 40 lowercase hexadecimal characters")
        elif row["head"] == run.get("head") and run.get("prior_head") not in (None, run.get("head")):
            report.add(location, "verification", "a carried premise keeps the earlier head that settled it; a premise "
                       "challenged at this head is a task")
    return [{key: row[key] for key in CARRIED_PREMISE_KEYS} for _location, row in rows]


def read_verification(
    report: Report, verification: Any, run: dict[str, Any], findings: list[dict[str, Any]],
    prior: PriorState | None = None,
) -> dict[str, Any]:
    """Check verification tasks and outstanding work for contradictions; see the docstring."""
    where = "record.verification"
    if not isinstance(verification, dict):
        report.add(where, "schema", "`verification` must be an object with `tasks` and `outstanding`")
        verification = {}
    state = run.get("verification")
    items = read_outstanding(report, f"{where}.outstanding", verification.get("outstanding", []))
    outstanding = [item["id"] for item in items]
    carried_premises = read_carried_premises(report, f"{where}.carried_premises", verification.get("carried_premises", []), run, prior)
    if outstanding and state != "incomplete":
        report.add(f"{where}.outstanding", "coverage-gaps", "outstanding verification contradicts `run.verification=complete`; required work that did not finish never establishes safety")
    elif not outstanding and state == "incomplete":
        report.add(f"{where}.outstanding", "coverage-gaps", "`run.verification=incomplete` needs the unfinished required work in `outstanding`")

    tasks = read_rows(report, f"{where}.tasks", verification.get("tasks", []), ("id", "type", "ruling"))
    by_id: dict[str, dict[str, Any]] = {}
    for location, task in tasks:
        identity = task["id"]
        if identity in by_id:
            report.add(location, "stable-id", f"task `{identity}` is listed twice; a task id names one task")
        by_id[identity] = task
        if identity in {premise["id"] for premise in carried_premises}:
            report.add(location, "verification", f"premise `{identity}` is both carried and challenged again; record it once")
        if task["type"] == "candidate":
            if task.get("trigger") not in TRIGGERS:
                report.add(location, "verification", f"a candidate task's `trigger` must be one of {list(TRIGGERS)}")
            if task["ruling"] not in CANDIDATE_RULINGS:
                report.add(location, "verification", f"a candidate task's `ruling` must be one of {list(CANDIDATE_RULINGS)}; "
                           "a claim left unsettled is a question or an `outstanding` entry, not a task")
            read_line(report, location, task, "evidence")
        elif task["type"] == "safety-premise":
            if task.get("area") not in PREMISE_AREAS:
                report.add(location, "verification", f"a safety-premise task's `area` must be one of {list(PREMISE_AREAS)}")
            for key in ("premise", "evidence"):
                read_line(report, location, task, key)
            if task["ruling"] == "fails":
                report.add(location, "verification", f"premise `{identity}` fails: a premise the reviewer broke is recorded as its "
                           "finding, with that finding's own proof, and not as a task")
            elif task["ruling"] not in PREMISE_RULINGS:
                report.add(location, "verification", f"a safety-premise task's `ruling` is `{PREMISE_RULINGS[0]}`; a premise the reviewer "
                           "could not settle is a question or stays in `outstanding`")
        else:
            report.add(location, "verification", "`type` must be `candidate` or `safety-premise`")

    for finding in findings:
        if by_id.get(finding["id"], {}).get("ruling") == "refuted":
            report.add(f"{where}.tasks", "verification", f"task `{finding['id']}` is refuted, but this record renders that finding")
            continue
        mandatory = "must-fix" if finding["action"] == "must-fix" else finding["kind"] if finding["kind"] in MANDATORY_KINDS else None
        task = by_id.get(finding["id"], {})
        if mandatory is not None and not (task.get("type") == "candidate" and task.get("trigger") not in (None, "optional")
                                          and task.get("ruling") == "demonstrated"):
            report.add(f"{where}.tasks", "verification", f"rendered finding `{finding['id']}` is {mandatory}, which requires a "
                       "candidate task with its id, a mandatory `trigger`, and `ruling: demonstrated` with its `evidence`; a claim "
                       "without that proof stays unpublished")

    fields = {"tasks": [t for _w, t in tasks], "outstanding": items}
    if "carried_premises" in verification:
        fields["carried_premises"] = carried_premises
    return fields


def read_record(
    report: Report,
    record: Any,
    run: dict[str, Any],
    findings: list[dict[str, Any]],
    store: dict[str, Any] | None,
    prior: PriorState | None = None,
) -> dict[str, Any]:
    """Check the private record's accounting for contradictions with the rendered items and run; see the docstring."""
    if not isinstance(record, dict):
        report.add("record", "schema", "`record` must be an object")
        return {}
    fields: dict[str, Any] = {"repository": read_line(report, "record", record, "repository")}

    paths = record.get("paths")
    if not isinstance(paths, dict):
        report.add("record.paths", "schema", "`paths` must be an object of absolute paths")
        paths = {}
    for key in RECORD_PATHS:
        if key not in paths:
            report.add("record.paths", "record-paths", f"`{key}` is required so a later reader can find the retained state")
    for key, value in paths.items():
        if not isinstance(value, str) or not value.startswith("/"):
            report.add(f"record.paths.{key}", "record-paths", "must be an absolute path")
    fields["paths"] = paths

    requirements = read_rows(report, "record.requirements", record.get("requirements"), ("source", "class", "disposition", "evidence"))
    for where, row in requirements:
        if row["class"] not in REQUIREMENT_CLASSES:
            report.add(where, "requirements", f"`class` must be one of {list(REQUIREMENT_CLASSES)}")
        if row["disposition"] not in REQUIREMENT_DISPOSITIONS:
            report.add(where, "requirements", f"`disposition` must be one of {list(REQUIREMENT_DISPOSITIONS)}")
    fields["requirements"] = [r for _w, r in requirements]

    files = read_rows(report, "record.files", record.get("files"), ("path", "state"))
    accounted: set[str] = set()
    for where, row in files:
        if row["state"] not in FILE_STATES:
            report.add(where, "file-accounting", f"`state` must be one of {list(FILE_STATES)}")
        if row["state"] == "ignored" or (row["state"] == "unreviewed" and row.get("reason") is not None):
            read_line(report, where, row, "reason")
        if row["path"] in accounted:
            report.add(where, "file-accounting", f"`{row['path']}` is accounted for twice")
        accounted.add(row["path"])
    if store is not None and isinstance(store.get("context"), dict) and isinstance(store["context"].get("manifest"), list):
        manifest = {e["path"] for e in store["context"]["manifest"] if isinstance(e, dict) and isinstance(e.get("path"), str)}
        for path in sorted(manifest - accounted):
            report.add("record.files", "file-accounting", f"`{path}` is in the pinned merge-base manifest and has no accounting row")
        for path in sorted(accounted - manifest):
            report.add("record.files", "file-accounting", f"`{path}` is not in the pinned merge-base manifest; accounting covers changed files")
    fields["files"] = [r for _w, r in files]

    evidence = read_rows(report, "record.check_evidence", record.get("check_evidence", []), ("check", "head", "outcome"))
    for where, row in evidence:
        if row["outcome"] not in EVIDENCE_OUTCOMES:
            report.add(where, "check-evidence", f"`outcome` must be one of {list(EVIDENCE_OUTCOMES)}")
        elif not COMMIT_SHA_RE.match(row["head"]):
            report.add(where, "trailer-sha", "`head` must be exactly 40 lowercase hexadecimal characters")
        elif row["outcome"] == "historical":
            if row["head"] == run.get("head"):
                report.add(where, "check-evidence", "historical evidence is attributed to its original head, not the reviewed head; evidence for the reviewed state is `accepted` or `reviewer-executed`")
            read_line(report, where, row, "reason")
        else:
            if row["head"] != run.get("head"):
                report.add(where, "check-evidence", f"`{row['outcome']}` evidence is attributed to the reviewed head; a result from another head is `historical` and is never relabelled")
            if row["outcome"] == "skipped":
                for key in ("command", "unverified", "reason", "rerun"):
                    read_line(report, where, row, key)
            elif row["outcome"] in ("reviewer-executed", "pending"):
                read_line(report, where, row, "reason")
    fields["check_evidence"] = [r for _w, r in evidence]

    fields["verification"] = read_verification(report, record.get("verification"), run, findings, prior)
    return fields


def add_skipped_checks(report: Report, composition: dict[str, Any], record: dict[str, Any],
                       summary: dict[str, Any], premises: list[dict[str, Any]]) -> None:
    skipped = [row for row in record["check_evidence"] if row["outcome"] == "skipped"]
    if not skipped:
        return
    executed = {" ".join(row["check"].split()) for row in record["check_evidence"] if row["outcome"] == "reviewer-executed"}

    def check(location: str, *prose: str) -> None:
        public = "\n".join(" ".join(text.split()) for text in prose)
        for row in skipped:
            for key in ("command", "rerun"):
                value = " ".join(row[key].split())
                if key == "rerun":
                    value = value.rstrip(".")
                    if not value or value == "Do not run":
                        continue
                text = public
                if location == "summary.check_details" and key == "command":
                    if re.fullmatch(r"[\w.-]+", value):
                        text = re.sub(rf"`{re.escape(value)} (?=[\w./-][^`\n]*`)", "` ", text)
                    elif re.fullmatch(r"[\w.-]+(?: [\w.-]+)+", value):
                        for command in executed:
                            if command.startswith(value + " "):
                                text = text.replace(f"`{command}`", f"`{command[len(value):]}`")
                if re.search(rf"(?<![\w-]){re.escape(value)}(?![\w-])", text):
                    report.add(location, "check-evidence", f"remove the skipped check's private `{key}` from public text")

    check("summary", summary["intent"], summary["issue_fit"], summary["coverage"])
    check("summary.check_details", *summary["check_details"])
    for row in skipped:
        check("record.check_evidence", row["unverified"], row["reason"])
    for entry in summary["ambiguities"]:
        check("summary.ambiguities", entry["term"], entry["applied"], *entry["readings"])
    for row in record["files"]:
        if row["state"] == "unreviewed" and row.get("reason"):
            check("record.files", row["reason"])
    for gap in record["verification"]["outstanding"]:
        check("record.verification.outstanding", gap["id"], gap["claim"], gap["settled_by"])
    for premise in premises:
        check("record.verification", premise["id"], premise["premise"])
    for index, row in enumerate(composition.get("prior_items", [])):
        check(f"prior_items[{index}]", row["id"], row["note"])
        if isinstance(row.get("reply"), str):
            check(f"prior_items[{index}].reply", row["reply"])
    for section, keys in (("findings", ("id", "title", "trigger", "impact", "change", "source")),
                          ("questions", ("id", "title", "evidence", "why_it_matters", "answer")),
                          ("observations", ("fact", "evidence"))):
        for index, row in enumerate(composition.get(section, [])):
            check(f"{section}[{index}]", *(row[key] for key in keys if row.get(key)))

    notices = dict.fromkeys(f"Skipped verification of {row['unverified'].rstrip('.')}. {row['reason']}" for row in skipped)
    summary["check_details"] = [line for line in summary["check_details"] if line.strip() not in notices] + list(notices)


def compose(composition: Any, store: dict[str, Any] | None = None,
            prior: PriorState | None = None) -> tuple[ReviewPayload | None, list[str]]:
    """Return ``(payload, violations)``: the validated payload, or ``None`` unless the composition validated with zero
    violations."""
    payload, _fields, violations = compose_record(composition, store, prior)
    return payload, violations


def compose_record(composition: Any, store: dict[str, Any] | None = None, prior: PriorState | None = None,
                   packet: Any = None) -> tuple[ReviewPayload | None, dict[str, Any], list[str]]:
    """Return ``(payload, fields, violations)``; ``fields`` holds the checked run, status and ``record`` accounting the
    finalizer writes into ``record.json``. ``prior`` is the state ``load_prior`` read for a ``prior_record`` run, and
    ``packet`` holds a pull request's earlier summaries."""
    report = Report()
    if not isinstance(composition, dict):
        report.add("input", "schema", "the composition input must be a JSON object")
        return None, {}, report.lines
    run = read_run(report, composition.get("run"))
    head = run["head"] if run and isinstance(run["head"], str) else "0" * 40

    def read_list(key: str) -> list[Any]:
        value = composition.get(key, [])
        if not isinstance(value, list):
            report.add(key, "schema", f"`{key}` must be a list")
            return []
        return value

    findings: list[tuple[str, dict[str, Any], str]] = []
    for index, raw in enumerate(read_list("findings")):
        item = compose_finding(report, f"findings[{index}]", raw, head)
        if item is not None:
            findings.append((f"findings[{index}]", item, raw["title"]))
    questions: list[tuple[str, dict[str, Any], str]] = []
    for index, raw in enumerate(read_list("questions")):
        item = compose_question(report, f"questions[{index}]", raw, head)
        if item is not None:
            questions.append((f"questions[{index}]", item, raw["title"]))
    observations: list[tuple[str, dict[str, Any]]] = []
    raw_observations = read_list("observations")
    if len(raw_observations) > MAX_OBSERVATIONS:
        report.add(
            "observations",
            "observation-cap",
            f"{len(raw_observations)} observations exceed the cap of {MAX_OBSERVATIONS}; a fact with a consequence is a finding, and "
            "the reviewer keeps the three a reader most needs — the composer never selects or drops one",
        )
    for index, raw in enumerate(raw_observations):
        item = compose_observation(report, f"observations[{index}]", raw)
        if item is not None:
            observations.append((f"observations[{index}]", item))
    priors: list[tuple[str, dict[str, Any]]] = []
    for index, raw in enumerate(read_list("prior_items")):
        prior_item = read_prior_item(report, f"prior_items[{index}]", raw)
        if prior_item is not None:
            priors.append((f"prior_items[{index}]", prior_item))
    if run is not None and run["target_kind"] in LOCAL and prior is None and priors:
        report.add("prior_items", "prior-record", "a local target carries prior state only from a prior record")

    minor_priors = prior["minor"] if prior is not None else check_minor_priors(report, packet, store, priors)
    if prior is None and run is not None and isinstance(packet, dict):
        trailers = [object_or_empty(fp.run_trailer(review["body"])) for review in fp.latest_reviews(packet)]
        check_execution(report, run, [fp.execution_of(fields) for fields in trailers if fields.get("head") == run["prior_head"]])
    check_identities(report, [(l, f) for l, f, _t in findings], [(l, q) for l, q, _t in questions], priors,
                     carried=prior is not None, minor_priors=minor_priors)
    if store is None:
        require_file_sides(report, [(l, i) for l, i, _t in findings + questions])
    elif run is not None:
        check_store(report, store, run, [(l, i) for l, i, _t in findings + questions])
    record = None
    if run is not None and "record" in composition:
        record = read_record(report, composition["record"], run, [f for _l, f, _t in findings], store, prior)
    summary = read_summary(report, composition.get("summary"), run, (record or {}).get("files", []))
    if run is not None and summary is not None:
        check_status(report, summary["status"], run["coverage"], [f for _l, f, _t in findings], [q for _l, q, _t in questions], [p for _l, p in priors])
    if prior is not None and run is not None:
        verification = (record or {}).get("verification") or {}
        checks = {row["check"] for row in (record or {}).get("check_evidence", [])
                  if row["head"] == run["head"] and row["outcome"] in SETTLING_OUTCOMES}
        check_prior(report, prior, run, composition.get("record"), [i for _l, i, _t in findings + questions], priors,
                    verification.get("tasks", []), [item["id"] for item in verification.get("outstanding", [])], checks,
                    verification.get("carried_premises", []))
    if report.lines or run is None or summary is None:
        return None, {}, report.lines

    verification = (record or {}).get("verification") or {}
    premises = settled_premises(run["head"], verification.get("tasks", []), verification.get("carried_premises", []))
    if record is not None:
        add_skipped_checks(report, composition, record, summary, premises)
    trailer = (
        f"<!-- review-run head={run['head']} base-ref={run['base_ref']} base-sha={run['base_sha']} "
        f"merge-base={run['merge_base']} workflow={WORKFLOW} packet_context={run['packet_context']} "
        f"supplied_inputs={run['supplied_inputs']} execution={run['execution']} issues={run['issues']} files={run['files']} "
        f"verification={run['verification']} coverage={run['coverage']} -->"
    )
    body = compose_body(report, run, summary, findings, questions, [o for _l, o in observations], [p for _l, p in priors],
                        verification.get("outstanding", []), premises, trailer, minor_priors)
    if report.lines:
        return None, {}, report.lines
    payload: ReviewPayload = {"summary": {"body": body, "trailer": trailer}, "items": []}
    if run["repository_url"] is not None:
        payload["summary"]["repository_url"] = run["repository_url"]
    locations: list[str] = []
    for location, item, _title in findings + questions:
        payload["items"].append(item)
        locations.append(location)
    for location, item in observations:
        payload["items"].append(item)
        locations.append(location)
    violations = [translate(line, locations) for line in validate(payload)]
    if violations:
        return None, {}, violations
    return payload, {"run": run, "status": summary["status"], "record": record,
                     "prior_items": [p for _l, p in priors]}, []


def allowed_values() -> str:
    """Each vocabulary a composition draws on, printed after ``--example`` so no reviewer reads it from this source."""
    rows = {"finding kind": KINDS, "likelihood": LIKELIHOODS, "harm": DATA_HARMS, "requirement_source": REQUIREMENT_SOURCES,
            "requirement class": REQUIREMENT_CLASSES, "requirement disposition": REQUIREMENT_DISPOSITIONS,
            "file state": FILE_STATES, "check outcome": EVIDENCE_OUTCOMES, "candidate trigger": TRIGGERS,
            "candidate ruling": CANDIDATE_RULINGS, "premise area": PREMISE_AREAS, "premise ruling": PREMISE_RULINGS}
    return "Allowed values:\n" + "\n".join(f"- {name}: {', '.join(values)}" for name, values in rows.items())


def example_decisions(target: str = "pull-request") -> dict[str, Any]:
    """What the reviewer writes for ``target``; the finalizer fills the rest, and ``--example`` prints it.

    The finalizer fills run identity from the store and packet, ``supplied_inputs`` from ``specs``, the record's own
    paths, the lineage, and each item's text and anchor from the recorded candidate, so the example omits them. Every
    judgment field is shown, with a pull request's prior item carrying its drafted thread reply.
    """
    answers: dict[str, Any] = {
        "run": {"specs": []},
        "summary": {"status": "Changes Requested",
                    "intent": "Add retries for charge submission without changing payment semantics.",
                    "issue_fit": "Partial — retry availability is implemented, but acceptance criterion 2's idempotency guarantee remains open.",
                    "coverage": "Full diff and payment callers reviewed; focused retry-policy test passed.",
                    "check_details": ["Reviewer ran the focused retry-policy test at the reviewed head: pass."]},
        "decisions": {
            "A1": {"keep": "P1 must-fix requirement normal", "seen": ["src/payments.ts:42", "src/retry-policy.ts:18"],
                   "trace": "`submitCharge()` creates a key inside the retry loop, so a timed-out charge is sent again under a new key.",
                   "source": "Issue #123, acceptance criterion 2.", "requirement_source": "issue", "fix_at": "src/retry-policy.ts:18"},
            "A2": {"question": "Must retries preserve request order?",
                   "evidence": "The new queue retries at the tail, while existing callers consume it as FIFO.",
                   "settled_by": "The maintainer confirms whether retry order is part of the contract."},
            "A3": {"keep": "P3 consider maintainability normal", "result": "Shorter text without the detail that nothing showed."},
            "B1": {"same_as": "A1"}, "B2": {"prior": "queue/drop-on-full"}, "B3": {"drop": "src/queue.ts:9 returns before this line"},
            "B4": {"left_out": "Contrived. Only a hand-edited queue file repeats an entry."}},
    }
    answers["prior_items"] = [{"id": "queue/drop-on-full", "classification": "fixed", "action": "must-fix",
                               "note": "The queue now blocks when full.", "reply": "Fixed: a full queue now blocks instead of dropping the charge.",
                               "thread_id": "PRRT_kwDOABCD12", "comment_id": 1001}]
    answers["record"] = {
        "repository": "acme/payments",
        "requirements": [{"source": "issue-123/acceptance-criterion-2", "class": "acceptance", "disposition": "partial",
                          "evidence": "src/payments.ts:42 creates a key per attempt"}],
        "files": [{"path": "src/payments.ts", "state": "reviewed"}, {"path": "src/retry-policy.ts", "state": "reviewed"},
                  {"path": "src/queue.ts", "state": "reviewed"}, {"path": "docs/notes.md", "state": "ignored", "reason": "generated changelog"}],
        "check_evidence": [{"ran_at_head": "pnpm test payments", "result": "exit 0, all retry-policy tests passed"}],
        "verification": {
            "tasks": [{"id": "premise-1", "type": "safety-premise", "area": "data-integrity",
                       "premise": "The charge lookup always succeeds before `submitCharge()` records the charge.",
                       "evidence": "src/charges.ts:31", "ruling": "holds"}],
            "outstanding": []},
    }
    if target in LOCAL:
        answers["run"].update(target_kind=target, **({"target": "main...HEAD"} if target == "range" else {}), base_ref="main",
                              base_sha="b2c3d4e5f60718293a4b5c6d7e8f90123456789a", issues=["acme/payments#123"],
                              change_description="Add charge retries\n")
        answers["prior_items"] = []
        answers["decisions"]["B2"] = {"same_as": "A1"}
    return answers


# --- finalize -------------------------------------------------------------------------------------------------------

# The path this script was invoked through, symlinks kept, so a record names the installation as its reviewer reached it.
# Provenance only: callers run their own installed copy.
SKILL_ROOT = Path(os.path.abspath(__file__)).parent.parent
REPORT = "report.md"
OUTPUTS = ("record.json", "payload.json", "batch.json")
DECISIONS = "decisions.json"  # what the reviewer pipes in; composition.json is built from it
# Leftovers of the retired profiles, removed with the other stale output so none reads as this run's.
RETIRED_OUTPUTS = ("fragments.md",)
RECORD_SECTIONS = ("repository", "paths", "requirements", "files", "check_evidence", "verification")
VERIFICATION_SECTIONS = ("tasks", "outstanding")
TRAILED = ("fixed", "accepted", "obsolete", "still-open")
# Where the finalizer fills a key, the keys take the order compositions have always written them in, so a derived
# record serializes as a transcribed one did; a fully written object keeps its own order.
PATH_ORDER = ("private_dir", "store", "composition", "skill_root")


class Stop(Exception):
    """A stage or write failed; its output is already printed."""

    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


def fail(stage: str, status: int, output: str) -> Stop:
    sys.stdout.write(f"{stage} failed with exit {status}; later stages did not run:\n{output}")
    sys.stdout.flush()
    return Stop(status)


def read_json(path: Path, what: str, stage: str = "derive") -> Any:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        raise fail(stage, 2, f"render_review: cannot read {what} {path}: {error}\n")


def same_set(explicit: Any, owned: list[str]) -> bool:
    return isinstance(explicit, list) and all(isinstance(v, str) for v in explicit) and sorted(explicit) == sorted(owned)


def same_lineage(explicit: Any, owned: list[str]) -> bool:
    return (isinstance(explicit, list) and len(explicit) == len(owned)
            and all(same_path(a, b) for a, b in zip(explicit, owned)))


def settle(report: Report, holder: dict[str, Any], key: str, owned: Any, where: str, source: str, same: Any = None) -> None:
    """Fill an omitted mechanical field from the input that owns it; refuse an explicit copy that disagrees."""
    if owned is None:
        if key not in holder:
            report.add(where, "derived-field", f"`{key}` is omitted and {source} does not establish it")
    elif key not in holder:
        holder[key] = owned
    elif not (same(holder[key], owned) if same else holder[key] == owned):
        report.add(where, "derived-field", f"`{key}={json.dumps(holder[key], ensure_ascii=False)}` conflicts with "
                   f"{json.dumps(owned, ensure_ascii=False)} from {source}; omit it and the finalizer supplies it")


def ordered(value: dict[str, Any], written: set[str], order: tuple[str, ...]) -> dict[str, Any]:
    if set(value) == written:
        return value
    return {**{key: value[key] for key in order if key in value}, **{k: v for k, v in value.items() if k not in order}}


def text_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def derive_packet(report: Report, run: dict[str, Any], packet: dict[str, Any], context: dict[str, Any]) -> None:
    pr = packet.get("pr")
    if not isinstance(pr, dict):
        report.add("packet", "schema", "the packet carries no `pr` section; normalize the saved pages with forge_packet.py")
        return
    settle(report, run, "target_kind", "pull-request", "run", "the packet")
    pinned = text_or_none(pr.get("head_sha"))
    if pinned is not None and isinstance(context.get("head"), str) and pinned != context["head"]:
        report.add("run.head", "derived-field", f"the packet pins head `{pinned}`, but the store was built for `{context['head']}`")
    settle(report, run, "base_ref", text_or_none(pr.get("base_ref")), "run", "the packet")
    settle(report, run, "base_sha", text_or_none(pr.get("base_sha")), "run", "the packet")
    settle(report, run, "merged", pr.get("merged") if isinstance(pr.get("merged"), bool) else None, "run", "the packet")
    settle(report, run, "repository_url", text_or_none(packet.get("repository_url")), "run", "the packet")
    fingerprint = packet.get("fingerprint")
    issues = fingerprint.get("issues") if isinstance(fingerprint, dict) else None
    coordinates = None
    if isinstance(issues, list) and all(isinstance(issue, dict) and isinstance(issue.get("coordinate"), str) for issue in issues):
        coordinates = [issue["coordinate"] for issue in issues]
    if isinstance(run.get("issues", []), list):  # read_run names any other value without repeating it
        settle(report, run, "issues", coordinates, "run", "the packet's linked issues", same_set)
    try:
        digest = fp.packet_context(packet)
    except fp.PageError as error:
        report.add("packet", "schema", str(error))
        return
    settle(report, run, "packet_context", digest, "run", "the packet's intent, as forge_packet.py hashes it")


def object_or_empty(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def web_host(url: str) -> str | None:
    """A web address's host, with the port unless it is the scheme's own, and never a login."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = "" if parts.port in (None, {"http": 80, "https": 443}.get(parts.scheme)) else f":{parts.port}"
        host = f"[{parts.hostname}]" if ":" in (parts.hostname or "") else parts.hostname  # IPv6
        return host + port if host else None
    except ValueError:
        return None


def shown_issue(text: str) -> str | None:
    """An unusable issue entry as a message may repeat it, or None when it may hold a login or token."""
    address = re.fullmatch(r"(https?://[^\s?#@%]+)(?:[?#]\S*)?", text, re.IGNORECASE)
    if address:
        return address[1][:120]
    return text[:120] if re.fullmatch(r"(?!.*//)[\w./-]+(?:#[0-9]+)?", text) else None


def known_repository(record: Any, packet: Any, store: Any) -> tuple[str | None, str | None]:
    """The reviewed repository as `owner/name`, and the packet's host with any port, when the inputs name them.

    The packet's address is split by the builder's rules, and a stored or supplied name passes the accounting
    check's rules, so a login, host or port never completes an issue number.
    """
    url = object_or_empty(packet).get("repository_url")
    named = rc.repository_name(url) if isinstance(url, str) else None
    host = web_host(url) if named else None
    stored = object_or_empty(object_or_empty(store).get("context")).get("repository")
    for name in (named, stored, object_or_empty(record).get("repository")):
        if isinstance(name, str) and re.fullmatch(r"[^/\s:]+/[^/\s:]+", name) and not holds_address_part(name):
            return name, host
    return None, host


def normalize_issues(report: Report, run: dict[str, Any], repository: str | None, host: str | None) -> None:
    """Write each issue as `owner/repo#number`, and name each entry that is no GitHub issue or pull request."""
    if not isinstance(run.get("issues"), list):
        return  # read_run names the malformed list
    hosts = {"github.com", "www.github.com", host} - {None}
    issues: list[str] = []
    for number, entry in enumerate(run["issues"], 1):
        if not isinstance(entry, str):
            report.add("run.issues", "trailer-grammar", f"entry {number} is not text; write `owner/repo#number`")
            continue
        text = entry.strip()
        url = re.fullmatch(r"https?://[^/\s@?#]+/([\w.-]+/[\w.-]+)/(?:issues|pull)/([0-9]+)(?:[/?#]\S*)?", text, re.IGNORECASE)
        if url and web_host(text) in hosts:
            text = f"{url[1]}#{url[2]}"
        elif re.fullmatch(r"#[0-9]+", text):
            if repository is None:
                report.add("run.issues", "trailer-grammar", f"`{text}` does not say which repository; write `owner/repo{text}`")
                continue
            text = repository + text
        if not ISSUE_RE.match(text) or "://" in text or holds_address_part(text.rpartition("#")[0]):
            shown = shown_issue(text)
            named = f"`{shown}`" if shown else f"entry {number}"
            report.add("run.issues", "trailer-grammar", f"{named} is not a GitHub issue or pull request; leave it out of "
                       "`issues` and mention it in `summary.issue_fit`")
        elif text not in issues:
            issues.append(text)
    run["issues"] = issues


def derive_run(report: Report, run: dict[str, Any], packet: Any, store: Any) -> None:
    """Run identity from the store and packet, and the supplied-inputs marker from the caller's specs."""
    context = object_or_empty(store.get("context")) if isinstance(store, dict) else {}
    settle(report, run, "head", text_or_none(context.get("head")), "run", "the store")
    settle(report, run, "merge_base", text_or_none(context.get("merge_base")), "run", "the store")
    snapshot = context.get("snapshot")
    if isinstance(snapshot, dict):
        settle(report, run, "target_kind", "worktree", "run", "the store's working-tree snapshot")
    elif packet is None and text_or_none(context.get("base_sha")) is not None:
        settle(report, run, "target_kind", "range", "run", "the store's pinned base")
    if run.get("target_kind") == "worktree":
        settle(report, run, "tree", text_or_none(object_or_empty(snapshot).get("tree")), "run", "the store's snapshot")
    if isinstance(packet, dict) and packet.get("schema") == fp.SCHEMA:
        derive_packet(report, run, packet, context)
    if run.get("target_kind") in LOCAL:
        settle(report, run, "merged", False, "run", "a local target")
        if text_or_none(context.get("base_ref")) is not None:
            settle(report, run, "base_ref", text_or_none(context.get("base_ref")), "run", "the store")
        if text_or_none(context.get("base_sha")) is not None:
            settle(report, run, "base_sha", text_or_none(context.get("base_sha")), "run", "the store")
        if run.get("target_kind") == "range" and text_or_none(context.get("target")) is not None:
            settle(report, run, "target", text_or_none(context.get("target")), "run", "the store")
        if "change_description" not in run and isinstance(context.get("commit_messages"), str):
            run["change_description"] = context["commit_messages"]
    specs = run.get("specs", [])
    if isinstance(specs, list):
        settle(report, run, "supplied_inputs", "yes" if specs else "no", "run", "`run.specs`")
    settle(report, run, "execution", fp.execution_of(context), "run", "the store")


def derive_coverage(run: dict[str, Any], record: dict[str, Any]) -> None:
    files = record.get("files")
    if isinstance(files, list) and all(isinstance(f, dict) and f.get("state") in FILE_STATES for f in files):
        missing = any(f["state"] == "unreviewed" for f in files)
        run.setdefault("files", "incomplete" if missing else "complete")
    verification = record.get("verification")
    if isinstance(verification, dict) and isinstance(verification.get("outstanding"), list):
        run.setdefault("verification", "incomplete" if verification["outstanding"] else "complete")
    if run.get("files") in COVERAGE and run.get("verification") in COVERAGE:
        run.setdefault("coverage", "complete" if run["files"] == run["verification"] == "complete" else "incomplete")


def expand_compact(report: Report, composition: dict[str, Any], store: Any, packet: Any, prior: PriorState | None) -> None:
    """Expand compact authoring shortcuts into canonical composition fields before accounting and compose."""
    context = object_or_empty(store.get("context")) if isinstance(store, dict) else {}
    run = object_or_empty(composition.get("run"))
    record = composition.get("record")
    if not isinstance(record, dict):
        return
    if "repository" not in record:
        repository = text_or_none(context.get("repository"))
        if repository is None and isinstance(packet, dict):
            repository = rc.repository_name(text_or_none(packet.get("repository_url")) or "")
        if repository is not None:
            record["repository"] = repository
    # Explicit `"files": "all-reviewed"` opt-in, gated to first full reviews with complete diff delivery.
    if record.get("files") == "all-reviewed":
        # A full follow-up omits run.prior_head even when the store was built with --prior-head.
        if (prior is not None or run.get("prior_head") is not None
                or composition.get("prior_items") or context.get("delta") is not None):
            report.add("record.files", "file-accounting", "`files: \"all-reviewed\"` applies only to first full reviews; list files explicitly on re-reviews")
            return
        try:
            chunks = rc.validate_chunks(object_or_empty(store).get("chunks"), context)
        except rc.InputError as error:
            report.add("record.files", "file-accounting", f"cannot establish complete diff delivery: {error}")
            return
        unconsumed = [c for c in chunks if c["section"] == "diff" and not c["consumed"]]
        dirty_sub = (context.get("snapshot") or {}).get("dirty_submodules") if isinstance(context.get("snapshot"), dict) else []
        manifest = context.get("manifest") if isinstance(context.get("manifest"), list) else None
        hidden = [match["path"] for note in context.get("notes") or [] if (match := rc.HIDDEN_NOTE.match(str(note)))]
        if dirty_sub:
            report.add("record.files", "file-accounting", "`files: \"all-reviewed\"` cannot be used with dirty submodules; list files explicitly")
        elif unconsumed:
            report.add("record.files", "file-accounting", f"`files: \"all-reviewed\"` requires complete diff delivery ({len(unconsumed)} diff chunk(s) unconsumed)")
        elif hidden:
            report.add("record.files", "file-accounting", f"`files: \"all-reviewed\"` is unavailable when the diff omits text ({', '.join(hidden)}). List files explicitly")
        elif manifest is None:
            report.add("record.files", "file-accounting", "`files: \"all-reviewed\"` requires a manifest in `--store`")
        else:
            record["files"] = [{"path": e["path"], "state": "reviewed"}
                               for e in manifest if isinstance(e, dict) and isinstance(e.get("path"), str)]
    # Revision aliases and merge-base comparison normalization in check_evidence.
    checks = record.get("check_evidence")
    if isinstance(checks, list):
        head_sha = text_or_none(run.get("head"))
        base_sha = text_or_none(run.get("merge_base"))
        for index, row in enumerate(checks):
            if not isinstance(row, dict):
                continue
            if run.get("execution") == "none" and ("ran_at_head" in row or row.get("outcome") == "reviewer-executed"):
                report.add(f"record.check_evidence[{index}]", "check-evidence", "with `execution=none`, record only supplied check "
                           "results. Put required checks without evidence in `verification.outstanding`")
                continue
            if "ran_at_head" in row:
                if set(row) != {"ran_at_head", "result"}:
                    report.add(f"record.check_evidence[{index}]", "check-evidence",
                               "use only ran_at_head and result for a reviewer run, or supply check, head, outcome and reason")
                    continue
                row = checks[index] = {"check": row["ran_at_head"], "head": "head",
                                       "outcome": "reviewer-executed", "reason": row["result"]}
            if row.get("head") == "head" and head_sha is not None:
                row["head"] = head_sha
            elif row.get("head") == "merge-base" and base_sha is not None:
                row["head"] = base_sha
            if (row.get("outcome") == "reviewer-executed" and base_sha is not None
                    and row.get("head") == base_sha and row.get("head") != head_sha):
                row["outcome"] = "historical"
                reason = row.get("reason")
                if isinstance(reason, str) and reason.strip() and "merge-base" not in reason.lower():
                    row["reason"] = f"reviewer-executed at merge-base: {reason.strip()}"
                elif not isinstance(reason, str) or not reason.strip():
                    row["reason"] = "reviewer-executed at merge-base"
    # Inline finding `proof` -> demonstrated candidate task.
    findings = composition.get("findings")
    if isinstance(findings, list):
        verification = record.get("verification")
        tasks = verification.get("tasks") if isinstance(verification, dict) and isinstance(verification.get("tasks"), list) else None
        existing_ids = {t.get("id") for t in (tasks or []) if isinstance(t, dict) and isinstance(t.get("id"), str)}
        for index, finding in enumerate(findings):
            if not isinstance(finding, dict) or "proof" not in finding:
                continue
            proof = finding.pop("proof")
            if not isinstance(proof, str) or not proof.strip():
                report.add(f"findings[{index}].proof", "verification", "`proof` must be a non-empty string")
                continue
            fid = finding.get("id")
            if not isinstance(fid, str) or not fid.strip():
                continue
            if tasks is None:
                if verification is None:
                    record["verification"] = {"tasks": [], "outstanding": []}
                    tasks = record["verification"]["tasks"]
                elif isinstance(verification, dict) and "tasks" not in verification:
                    verification["tasks"] = []
                    tasks = verification["tasks"]
                else:
                    continue
            if fid in existing_ids:
                report.add(f"findings[{index}].proof", "verification",
                           f"finding `{fid}` specifies both inline `proof` and an explicit `record.verification.tasks` entry; write proof once")
                continue
            action, kind = finding.get("action"), finding.get("kind")
            trigger = "must-fix" if action == "must-fix" else kind if kind in MANDATORY_KINDS else "optional"
            tasks.append({"id": fid, "type": "candidate", "trigger": trigger, "ruling": "demonstrated",
                          "evidence": " ".join(proof.split())})
            existing_ids.add(fid)


def derive(args: argparse.Namespace, private: Path, composition: Any, packet: Any, store: Any,
           prior: PriorState | None) -> tuple[Any, list[str]]:
    """The composition with omitted mechanical fields filled from the inputs that own them, and every conflict."""
    report = Report()
    if not isinstance(composition, dict):
        return composition, []  # the accounting check names the malformed input
    composition = copy.deepcopy(composition)
    if isinstance(composition.get("run"), dict):
        normalize_issues(report, composition["run"], *known_repository(composition.get("record"), packet, store))
        derive_run(report, composition["run"], packet, store)
    expand_compact(report, composition, store, packet, prior)
    record = composition.get("record")
    if not isinstance(record, dict):
        return composition, report.lines
    if isinstance(composition.get("run"), dict):
        derive_coverage(composition["run"], record)
    paths = record.setdefault("paths", {})
    if isinstance(paths, dict):
        written = set(paths)
        owned = {"private_dir": str(private), "store": os.path.abspath(args.store),
                 "composition": str(private / "composition.json"), "skill_root": str(SKILL_ROOT)}
        for key, value in owned.items():
            settle(report, paths, key, value, "record.paths", "this finalizer run", same_path)
        record["paths"] = ordered(paths, written, PATH_ORDER)
    lineage = [*prior["lineage"], prior["path"]] if prior is not None else []
    settle(report, record, "lineage", lineage, "record", "the prior record's lineage and the prior record itself", same_lineage)
    return composition, report.lines


# --- accounting ---------------------------------------------------------------


def packet_threads(packet: Any, report: Report) -> dict[str, int | None]:
    """Each packet thread's node id and its first comment's numeric id."""
    if not isinstance(packet, dict) or packet.get("schema") != fp.SCHEMA or not isinstance(packet.get("threads"), list):
        report.add("packet", "schema", f"expected a `{fp.SCHEMA}` packet from forge_packet.py normalize")
        return {}
    threads: dict[str, int | None] = {}
    for thread in packet["threads"]:
        if isinstance(thread, dict) and isinstance(thread.get("id"), str):
            comments = thread.get("comments")
            first = comments[0].get("id") if isinstance(comments, list) and comments and isinstance(comments[0], dict) else None
            threads[thread["id"]] = int(first) if isinstance(first, str) and first.isdigit() else None
    return threads


def check_replies(report: Report, priors: Any, packet: Any) -> None:
    if not isinstance(priors, list):
        return  # the composer names a malformed list
    threads = None if packet is None else packet_threads(packet, report)
    for index, prior in enumerate(priors):
        where = f"prior_items[{index}]"
        if not isinstance(prior, dict):
            continue
        reply, thread, comment = prior.get("reply"), prior.get("thread_id"), prior.get("comment_id")
        if reply is not None and not (isinstance(reply, str) and reply.strip()):
            report.add(where, "prior-reply", "`reply` is the drafted reply prose, or null for none")
            reply = None
        if isinstance(reply, str) and "<!-- prior-item" in reply:
            report.add(where, "prior-reply", "`reply` carries a prior-item trailer; the finalizer appends it where required")
        if prior.get("classification") == "disputed" and reply is not None:
            report.add(where, "prior-reply", "a disputed item is not reposted, so it drafts no `reply`")
        if thread is None and comment is None:
            if reply is not None:
                report.add(where, "prior-reply", "a drafted `reply` needs the packet's `thread_id` and `comment_id` for its existing thread")
            continue
        if not (isinstance(thread, str) and thread) or not (isinstance(comment, int) and not isinstance(comment, bool)):
            report.add(where, "prior-reply", "`thread_id` (node id) and `comment_id` (integer) are both set, or both null for an item without a forge thread")
        elif threads is None:
            report.add(where, "prior-reply", "thread ids are checked against the forge packet; pass `--packet`")
        elif thread not in threads:
            report.add(where, "prior-reply", f"`thread_id={thread}` names no thread in the packet")
        elif threads[thread] != comment:
            report.add(where, "prior-reply", f"`comment_id={comment}` is not the first comment of thread `{thread}` in the packet ({threads[thread]})")


def check_accounting(composition: Any, packet: Any) -> list[str]:
    """Presence of every accounting section, never defaulted, and packet-bound reply ids; the composer checks content."""
    report = Report()
    if not isinstance(composition, dict):
        report.add("input", "schema", "the composition input must be a JSON object")
        return report.lines
    record = composition.get("record")
    if not isinstance(record, dict):
        report.add("record", "accounting", "finalization requires the private `record` accounting; nothing is defaulted")
    else:
        if "routed" in record:
            report.add("record.routed", "schema", "`record.routed` is retired; record unfinished required work in `record.verification.outstanding`")
        for key in RECORD_SECTIONS:
            if key not in record:
                hint = {
                    "repository": ("on a follow-up, reuse the prior record's exact value. If that value holds part of a "
                                   "login, host, port or token, start a fresh review instead. Otherwise write the repository's "
                                   "`owner/name` or its absolute path. Use a percent-encoded file URI for paths with "
                                   "nonprintable characters or undecodable bytes"),
                    "verification": 'write `{"tasks": [], "outstanding": []}` when both lists are empty',
                }.get(key, "write an empty list when there is none")
                report.add("record", "accounting", f"`{key}` is required; {hint}")
        repository = record.get("repository")
        if isinstance(repository, str) and holds_address_part(repository):
            report.add("record.repository", "accounting", f"{ADDRESS_PART}; write the "
                       "repository's `owner/name` or its absolute path. If a prior record holds the same value, start a fresh review")
        if isinstance(record.get("verification"), dict):
            for inner in VERIFICATION_SECTIONS:
                if inner not in record["verification"]:
                    report.add("record.verification", "accounting", f"`{inner}` is required; nothing is defaulted")
    check_replies(report, composition.get("prior_items", []), packet)
    return report.lines


class PriorReply(TypedDict):
    id: str
    classification: str
    thread_id: Optional[str]
    comment_id: Optional[int]
    body: Optional[str]


def rendered_replies(composition: dict[str, Any]) -> list[PriorReply]:
    """Each prior item's thread ids and drafted reply, with the prior-item trailer appended where required."""
    head = composition["run"]["head"]
    replies: list[PriorReply] = []
    for prior in composition.get("prior_items", []):
        body = prior.get("reply")
        if body is not None and prior["classification"] in TRAILED:
            body = (f"{body.rstrip()}\n\n<!-- prior-item id={prior['id']} "
                    f"classification={prior['classification']} head={head} -->")
        replies.append({"id": prior["id"], "classification": prior["classification"],
                        "thread_id": prior.get("thread_id"), "comment_id": prior.get("comment_id"), "body": body})
    return replies


# --- report -------------------------------------------------------------------


def code(value: Any) -> str:
    text = str(value)
    ticks = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{ticks}{pad}{text}{pad}{ticks}"


def fenced(text: str) -> str:
    ticks = "`" * max(3, max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    return f"{ticks}markdown\n{text.rstrip(chr(10))}\n{ticks}"


def ids(values: list[str]) -> str:
    return ", ".join(code(value) for value in values) if values else "none"


def render_report(record_doc: dict[str, Any], composition: dict[str, Any], replies: list[PriorReply],
                  outputs: list[tuple[str, Path]]) -> str:
    record, run_fields = composition["record"], composition["run"]
    parts = [f"# Review report\n\nStatus **{record_doc['status']}**; coverage `{run_fields['coverage']}`. `render_review.py` "
             "generated this report from the validated composition. The summary body below is the one the payload carries.",
             record_doc["summary"]["body"].rstrip("\n")]

    target = run_fields.get("target_kind", "pull-request")
    lines = [f"- Repository: {code(record['repository'])}", f"- Target: {target}"
             + (f" {code(run_fields['target'])}" if run_fields.get("target") else "")
             + (f", tree `{run_fields['tree']}`" if run_fields.get("tree") else ""),
             f"- Merged: {'yes' if run_fields.get('merged') else 'no'}"]
    if run_fields.get("prior_head"):
        lines.append(f"- Prior head: `{run_fields['prior_head']}`")
    if run_fields.get("specs"):
        lines.append(f"- Supplied issues or specs: {ids(run_fields['specs'])}")
    if record_doc["prior_record"]:
        lines.append(f"- Prior record: {code(record_doc['prior_record'])}")
    if record_doc["lineage"]:
        lines.append(f"- Lineage: {ids(record_doc['lineage'])}")
    parts.append("## Run\n\nHead, base, merge-base, workflow, packet identity, issues and coverage are in the run trailer "
                 "above.\n\n" + "\n".join(lines))

    inline = [item for item in record_doc["items"] if item["type"] != "observation" and item["anchor"].get("type") == "line" and not is_minor(item)]
    if inline:
        parts.append("## Line comments\n\nThe full body of each line-anchored item the summary indexes.\n\n"
                     + "\n\n".join(f"### {code(item['id'])}\n\n{item['markdown']}\n\n{item['trailer']}" for item in inline))

    parts.extend(ledger_sections(record))

    if replies:
        entries = []
        for reply in replies:
            where = (f"Thread {code(reply['thread_id'])}, first comment `{reply['comment_id']}`." if reply["thread_id"]
                     else "No forge thread.")
            body = f"Drafted reply:\n\n{fenced(reply['body'])}" if reply["body"] is not None else "No drafted reply."
            entries.append(f"### {code(reply['id'])}: {reply['classification']}\n\n{where} {body}")
        parts.append("## Prior-item replies\n\n" + "\n\n".join(entries))

    paths = [f"- {name}: {code(path)}" for name, path in outputs]
    paths += [f"- {key}: {code(value)}" for key, value in record["paths"].items() if value not in {str(p) for _n, p in outputs}]
    parts.append("## Artifacts\n\n" + "\n".join(paths))
    return "\n\n".join(parts) + "\n"


def ledger_sections(record: dict[str, Any]) -> list[str]:
    """The requirement, file, check-evidence and verification ledgers."""
    parts = []
    rows = [f"- {code(r['source'])} ({r['class']}): {r['disposition']}. {r['evidence']}" for r in record["requirements"]]
    parts.append("## Requirements\n\n" + ("\n".join(rows) or "None recorded."))
    rows = [f"- {code(f['path'])}: {f['state']}" + (f", {f['reason']}" if f.get("reason") else "") for f in record["files"]]
    parts.append("## File coverage\n\n" + ("\n".join(rows) or "No changed file."))
    rows = [f"- {code(e['check'])} at `{e['head']}`: {e['outcome']}" + (f", {e['reason']}" if e.get("reason") else "")
            for e in record["check_evidence"] if e["outcome"] != "skipped"]
    parts.append("## Check evidence\n\n" + ("\n".join(rows) or "None used."))
    skipped = [f"- {code(e['command'])} at `{e['head']}`\n  - Unverified: {e['unverified']}\n"
               f"  - Reason: {e['reason']}\n  - Rerun: {e['rerun']}"
               for e in record["check_evidence"] if e["outcome"] == "skipped"]
    if skipped:
        parts.append("## ⚠️ Skipped verification\n\n" + "\n".join(skipped))

    verification = record["verification"]
    lines = []
    for task in verification["tasks"]:
        if task["type"] == "candidate":
            lines.append(f"- Candidate {code(task['id'])}, trigger `{task['trigger']}`: {task['ruling']}. Evidence: {task['evidence']}")
        else:
            lines.append(f"- Safety premise {code(task['id'])}, area `{task['area']}`: {task['ruling']}. {task['premise']} "
                         f"Evidence: {task['evidence']}")
    lines.extend(f"- Carried premise {code(p['id'])}, area `{p['area']}`, settled at `{p['head']}`: {p['premise']}"
                 for p in verification.get("carried_premises", []))
    lines.extend(f"- Outstanding {code(item['id'])}: {item['claim']} Settled by: {item['settled_by']}" for item in verification["outstanding"])
    parts.append("## Verification\n\n" + ("\n".join(lines) or "None recorded."))
    return parts


# --- outputs ------------------------------------------------------------------


def status_lines(status: Any, coverage: Any, outputs: list[tuple[str, Path]]) -> str:
    return "".join([f"status {status}\n", f"coverage {coverage}\n"] + [f"{name} {path}\n" for name, path in outputs])


def output_paths(private: Path) -> list[tuple[str, Path]]:
    return [(name.split(".")[0], private / name) for name in OUTPUTS] + [("report", private / REPORT)]


def remove(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def build_composition(answers: Any, store: dict[str, Any]) -> tuple[Any, cd.Built]:
    """The composition the reviewer's answers and the recorded candidates make, with every problem in the answers."""
    if not isinstance(answers, dict):
        built = cd.Built()
        built.problems.append("input: expected one JSON object with `decisions`")
        return answers, built
    delta = bool(object_or_empty(answers.get("run")).get("prior_head"))
    diff = object_or_empty(store.get("context")).get("diff")
    built = cd.build(answers.get("decisions"), store, answers.get("prior_items"), rc.split_blocks(diff if isinstance(diff, str) else ""), delta)
    flag = cd.section_flag(cd.section_in_use(store, delta))
    for key in ("findings", "questions"):
        if answers.get(key):
            built.problems.append(f"{key}: these come from the recorded candidates; record a new failure with "
                                  f"`review_context.py --from <store>{flag} --record B` and answer it in `decisions`")
    return {**{key: value for key, value in answers.items() if key != "decisions"}, **built.items}, built


def own_words(built: cd.Built, violations: list[str]) -> list[str]:
    """Name each violation by its candidate, without what only repeats a problem the answers already have."""
    lines = []
    for line in violations:
        contradiction = ": status-consistency: " in line and "`status` must be one of" not in line
        if built.problems and contradiction or any(f"`{identity}`" in line for identity in built.reported):
            continue
        for key, names in built.origin.items():
            line = re.sub(rf"^{key}\[(\d+)\]", lambda match: f"decisions.{names[int(match[1])]}", line)
        lines.append(line)
    return lines


def finalize(args: argparse.Namespace, private: Path) -> int:
    if args.prior_record is not None:
        prior_path = Path(os.path.abspath(args.prior_record))
        if prior_path.parent == private or os.path.realpath(prior_path.parent) == os.path.realpath(private):
            print(f"finalize refused: the prior record `{prior_path}` lives in `{private}`; a run from a prior record "
                  "writes its new record in a new private directory")
            return 1
    if args.stdin:
        try:
            private.mkdir(parents=True, exist_ok=True)
            (private / DECISIONS).write_text(sys.stdin.read(), encoding="utf-8")
        except OSError as error:
            print(f"render_review: cannot write {DECISIONS} from stdin: {error}", file=sys.stderr)
            return 2
    try:
        for name in (REPORT, *OUTPUTS, *RETIRED_OUTPUTS):  # the report first: it is the success marker
            remove(private / name)
            remove(private / f"{name}.part")
    except OSError as error:
        print(f"render_review: cannot remove stale output: {error}", file=sys.stderr)
        return 2

    answered = (private / DECISIONS).exists()
    composition = read_json(private / (DECISIONS if answered else "composition.json"), "decisions" if answered else "composition")
    packet = read_json(Path(args.packet), "packet") if args.packet else None
    store = read_json(Path(args.store), "store")
    if not isinstance(store, dict):
        raise fail("derive", 2, f"render_review: store {args.store} is not a JSON object\n")
    prior = None
    if args.prior_record is not None:
        prior, problems = load_prior(os.path.abspath(args.prior_record))
        if problems:
            raise fail("prior-record", 1, "".join(line + "\n" for line in problems))
    built = None
    if answered:
        composition, built = build_composition(composition, store)
        try:
            (private / "composition.json").write_text(json.dumps(composition, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError as error:
            print(f"render_review: cannot write composition.json: {error}", file=sys.stderr)
            return 2
    elif cd.lists_of(store):
        raise fail("decisions", 1, f"decisions: the store holds recorded candidates; answer them in {DECISIONS} through --stdin\n")
    problems: list[str] = list(built.problems) if built else []

    def settle_stage(stage: str, violations: list[str]) -> None:
        if built is None and violations:
            raise fail(stage, 1, "".join(line + "\n" for line in violations))
        problems.extend(own_words(built, violations) if built else [])

    composition, violations = derive(args, private, composition, packet, store, prior)
    settle_stage("derive", violations)
    settle_stage("accounting", check_accounting(composition, packet))
    payload, fields, violations = compose_record(composition, store, prior, packet)
    settle_stage("compose", violations)
    if problems:
        raise fail("decisions", 1, "".join(line + "\n" for line in dict.fromkeys(problems)) + f"Repair {private / DECISIONS} and rerun without --stdin.\n")
    if payload is None:
        raise fail("compose", 1, "render_review: missing validated payload\n")
    batch = emit_batch(payload)

    outputs = output_paths(private)
    replies = rendered_replies(composition)
    given = {"store": args.store, "packet": args.packet, "prior_record": args.prior_record}
    given = {name: os.path.abspath(path) if path else None for name, path in given.items()}
    run_fields = {key: value for key, value in fields["run"].items() if key != "change_description"}
    run_fields["issues"] = sorted(composition["run"]["issues"])
    record_doc = {"schema": RECORD_SCHEMA, "workflow": WORKFLOW, "run": run_fields, "status": fields["status"],
                  "summary": payload["summary"], "items": payload["items"], "prior_items": fields["prior_items"],
                  "record": {**fields["record"], "paths": composition["record"]["paths"]},
                  "lineage": composition["record"]["lineage"], "prior_record": given["prior_record"]}
    try:
        inputs = [(name, Path(path)) for name, path in given.items() if path and name != "store"]
        report = render_report(record_doc, composition, replies, outputs[:-1] + [("composition", private / "composition.json")] + inputs)
    except (KeyError, TypeError, AttributeError) as error:  # the composer validated these shapes
        raise fail("report", 1, f"render_review: cannot render the report from the validated input: {error!r}\n")
    record_doc["finalization"] = {"protocol": FINALIZATION_PROTOCOL, "report": str(private / REPORT), "inputs": given,
                                  "replies": replies}
    staged = {"payload.json": (json.dumps(payload, indent=2) + "\n").encode("utf-8"),
              "batch.json": (json.dumps(batch, indent=2) + "\n").encode("utf-8"),
              "record.json": (json.dumps(record_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
              REPORT: report.encode("utf-8")}

    parts: list[Path] = []
    promoted: list[Path] = []
    try:
        for name, data in staged.items():
            part = private / f"{name}.part"
            parts.append(part)
            part.write_bytes(data)
        for name in staged:  # insertion order ends with the report
            os.replace(private / f"{name}.part", private / name)
            promoted.append(private / name)
    except BaseException as error:
        for path in parts + promoted[::-1]:
            try:
                remove(path)
            except OSError:
                pass
        if not isinstance(error, OSError):
            raise
        print(f"render_review: cannot write output: {error}; nothing this run wrote is left consumable", file=sys.stderr)
        return 2
    if args.export_dir:
        export_dir = Path(os.path.abspath(args.export_dir))
        exported_parts: list[Path] = []
        exported_promoted: list[Path] = []
        export_files = {"composition.json": (private / "composition.json").read_bytes(), **staged}
        try:
            export_dir.mkdir(parents=True, exist_ok=True)
            for name, data in export_files.items():
                part = export_dir / f"{name}.part"
                exported_parts.append(part)
                part.write_bytes(data)
            for name in export_files:
                os.replace(export_dir / f"{name}.part", export_dir / name)
                exported_promoted.append(export_dir / name)
        except OSError as error:
            for path in exported_parts:
                try:
                    remove(path)
                except OSError:
                    pass
            print(f"render_review: export to {export_dir} failed (private record remains finalized): {error}", file=sys.stderr)
            return 2
        outputs = output_paths(export_dir)
    sys.stdout.write(status_lines(fields["status"], composition["run"]["coverage"], outputs))
    return 0


def check(args: argparse.Namespace, private: Path) -> int:
    """Read-only: whether PRIVATE_DIR holds a consumable record, at the expected head and lineage when named."""
    source = private / "record.json"
    doc, why = load_object(str(source))
    if doc is None:
        print(f"unconsumable: {source} {why}")
        return 1
    outputs = output_paths(private)
    problems = []
    if doc.get("schema") != RECORD_SCHEMA:
        problems.append(f"{source} is a {json.dumps(doc.get('schema'))} record, not `{RECORD_SCHEMA}`")
    why = finalization_problem(doc)
    if why:
        problems.append(f"{source} {why}")
    elif not same_path(doc["finalization"]["report"], str(private / REPORT)):
        problems.append(f"{source} names report `{doc['finalization']['report']}`, not this directory's")
    problems += [f"{path} is missing" for _name, path in outputs[:-1] if not path.exists()]
    run = object_or_empty(doc.get("run"))
    if args.head is not None and run.get("head") != args.head:
        problems.append(f"{source} reviews head `{run.get('head')}`, not `{args.head}`")
    lineage = doc.get("lineage")
    if not isinstance(lineage, list):
        lineage = []
    for entry in args.lineage or []:
        if not (same_path(entry, str(source)) or any(same_path(entry, earlier) for earlier in lineage)):
            problems.append(f"{source} does not descend from `{os.path.abspath(entry)}`; its lineage is "
                            f"{json.dumps(lineage)}, so it may have forked from an earlier record")
    if problems:
        for problem in problems:
            print(f"unconsumable: {problem}")
        return 1
    sys.stdout.write(status_lines(doc.get("status"), run.get("coverage"), outputs))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("private_dir", nargs="?", help="directory holding decisions.json or composition.json (finalize and --check)")
    parser.add_argument("--store", help="the run's review_context.py store; required to finalize")
    parser.add_argument("--packet", help="the run's forge packet, read-only: pull-request identity, packet_context and thread ids")
    parser.add_argument("--prior-record", help="a local record this run continues after fixes, read-only")
    parser.add_argument("--export-dir", help="after finalizing privately, atomically copy the five artifacts into DIR")
    parser.add_argument("--stdin", action="store_true", help="read the reviewer's JSON from stdin and write PRIVATE_DIR/decisions.json before finalizing")
    parser.add_argument("--check", action="store_true", help="read-only: whether PRIVATE_DIR holds a consumable record")
    parser.add_argument("--head", help="with --check: the head the record must review")
    parser.add_argument("--lineage", action="append", metavar="RECORD",
                        help="with --check: a record the checked record must be or descend from; repeatable")
    parser.add_argument("--emit-batch", nargs="?", const="-", metavar="PAYLOAD",
                        help="print the forge-native one-call review body for a valid payload (stdin by default)")
    parser.add_argument("--event", default="COMMENT", choices=("COMMENT", "REQUEST_CHANGES", "APPROVE"),
                        help="with --emit-batch: review event; gating checks status and removes the advisory suffix")
    parser.add_argument("--example", nargs="?", const="pull-request", choices=("pull-request", *LOCAL), metavar="TARGET",
                        help="print what the reviewer writes for a pull-request (default), range or worktree target, then exit")
    args = parser.parse_args()
    if args.example:
        print(json.dumps(example_decisions(args.example), indent=2) + "\n\n" + allowed_values())
        return 0
    if args.emit_batch is not None:
        try:
            if args.emit_batch == "-":
                payload = json.load(sys.stdin)
            else:
                with open(args.emit_batch, encoding="utf-8") as handle:
                    payload = json.load(handle)
        except (OSError, ValueError) as error:
            print(f"render_review: {error}", file=sys.stderr)
            return 2
        violations = validate(payload)
        if violations:
            for line in violations:
                print(line)
            return 1
        try:
            batch = emit_batch(payload, args.event)
        except ValueError as error:
            print(error)
            return 1
        print(json.dumps(batch, indent=2))
        return 0
    if args.private_dir is None:
        parser.error("PRIVATE_DIR is required to finalize or --check")
    private = Path(os.path.abspath(args.private_dir))
    if args.check:
        return check(args, private)
    if args.head is not None or args.lineage:
        parser.error("--head and --lineage apply only with --check")
    if args.store is None:
        parser.error("--store is required unless --check")
    try:
        return finalize(args, private)
    except Stop as stop:
        return stop.status


if __name__ == "__main__":
    raise SystemExit(main())
