#!/usr/bin/env python3
"""Run the mechanical steps of one addressing round.

Usage: python3 scripts/round.py inventory [--execution auto|none] OWNER REPO NUMBER
       python3 scripts/round.py pending OWNER REPO NUMBER
       python3 scripts/round.py remaining --reviewer LOGIN OWNER REPO NUMBER
       python3 scripts/round.py check [--before PATH ...] DIR COMMAND [ARG ...]
       python3 scripts/round.py evidence DIR
       python3 scripts/round.py brief DIR
       python3 scripts/round.py drafts [--assess] DIR  (--assess reads the assessment from stdin)
       python3 scripts/round.py publish DIR DIGEST
       python3 scripts/round.py reconcile DIR [--created GENERAL_COMMENT_ID ...]
Input: the launcher's private collection directory and JSON/JSONL records.
The inventory saves the execution setting in that directory for check and brief.
Exit 0 on success, 1 for incomplete collection, a failed check or a check that
also passes without the change, 2 on input or execution errors.
"""
from __future__ import annotations

import argparse
import codecs
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from run_block import FENCE


SCRIPTS = Path(__file__).resolve().parent
REFERENCE = SCRIPTS.parent / "references" / "addressing-protocol.md"
REVIEWER_SECTIONS = ("Independent review", "Reading a finding", "Rating a finding", "Reply comments", "Questions",
                     "Thread state", "Addressing summary")
RECOVERY_SECTIONS = ("Independent review", "Reused and CI evidence", "GitHub verbs", "Collecting review activity",
                     "Reading check runs", "Manual steps", "Thread write loop")
INSPECTION_SECTIONS = ("Inspection only", "Reused and CI evidence")
SKIP_SECTIONS = ("Skipped checks",)
INSPECTING = "This round uses execution=none. Run no project code for verification. Skip tests, probes and imports of project modules, even in a temporary copy. The Inspection only rules override instructions here to run checks or probes."
ASSESS_PAIR = "# Apply Skipped checks to both runs, their setup and the files the comparison restores. Skip the pair if either run is unsafe."
INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "README.md", "docs/agents/issue-tracker.md")
# Without these, a repository's or user's Git setup can empty, reorder, recolor or drop what a diff shows.
RAW_DIFF = ("-c", "diff.relative=false", "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--submodule=short", "--ignore-submodules=none")
CODE_BUDGET = 24000  # characters of source printed with an inventory or a brief
NEARBY = 30
CHECK_TAIL = 40
DRAFT_WAIT = 90  # seconds, below the usual two-minute tool limit
# Inline replies identify empty wrapper reviews to exclude during reconciliation.
COLLECTIONS = ("inline-comments", "reviews", "general-comments", "threads")
PENDING = "minor findings without a disposition"
MINOR_DISPOSITIONS = ("implemented", "already-addressed", "declined", "needs-info", "blocked")
PROTOCOL = re.compile(r"^<!-- (?:review-run|finding|question|prior-item|reply|addressed) ", re.MULTILINE)
CODE_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\1[`~]*\s*$", re.DOTALL | re.MULTILINE)
SUMMARY_ANCHOR = re.compile(r"^anchor \[?`([^`\n]+):(\d+)(?:-\d+)?`", re.MULTILINE)
HIDDEN_PATCH = re.compile(r"^index ([0-9a-f]+)\.\.([0-9a-f]+).*\n(?=Binary files .* differ$)", re.MULTILINE)
FIELDS = ("id", "commit_id", "state", "path", "line", "original_line", "in_reply_to_id",
          "pull_request_review_id", "html_url", "body", "firstCommentId", "isResolved", "isOutdated")


def emit(value):
    print(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def records(path):
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    record = json.loads(line)
                    if not isinstance(record, dict):
                        raise ValueError(f"expected an object in {path}")
                    yield record


def block(marker, *bindings):
    return [sys.executable, str(SCRIPTS / "run_block.py"), str(REFERENCE), "--marker", marker, "--", *bindings]


def collect(owner, repo, number, execution=None):
    result = subprocess.run(
        block("flatten.py", f"owner={owner}", f"repo={repo}", f"n={number}"),
        stdout=subprocess.PIPE, text=True, encoding="utf-8",
    )
    outcome, _, path = result.stdout.rstrip("\n").rpartition("\n")[2].partition(" ")
    directory = Path(path)
    if execution and outcome in ("complete", "incomplete"):
        (directory / "execution.json").write_text(json.dumps(execution), encoding="utf-8")
    if result.returncode != 0:
        print(result.stdout, end="")
        raise SystemExit(1 if result.returncode == 1 else 2)
    if outcome != "complete":
        raise ValueError("missing complete collection path")
    if read(directory / "pr.json")["number"] != number:
        raise ValueError("PR number mismatch")
    return directory


def inspection_only(directory):
    path = directory / "execution.json"
    return path.exists() and read(path) != "auto"


def compact(row):
    data = {k: row[k] for k in FIELDS if row.get(k) is not None}
    if row.get("user"):
        data["user"] = {k: row["user"].get(k) for k in ("login", "type")}
    return data


def sections():
    text = FENCE.sub("", REFERENCE.read_text(encoding="utf-8"))
    parts = re.split(r"^#{2,3} (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def print_sections(wanted):
    for name, text in sections().items():
        if name in wanted:
            print(f"## {name}\n{text.rstrip()}\n")


def print_feedback(directory):
    emit({"pr": read(directory / "pr.json")})
    for name in COLLECTIONS:
        for row in read(directory / (name + ".json")):
            emit({name: compact(row)})
    emit({PENDING: pending_minor(directory)})


def trailers(row, kind):
    """The key=value fields of each `kind` trailer that is on its own line outside a code fence."""
    body = CODE_FENCE.sub("", row.get("body") or "")
    for fields in re.findall(rf"^<!-- {kind} (.+) -->\s*$", body, re.MULTILINE):
        yield dict(token.partition("=")[::2] for token in fields.split())


def latest_reviews(directory):
    """Each reviewer's latest review with a run trailer."""
    latest = {}
    for review in sorted(read(directory / "reviews.json"), key=lambda row: row.get("submitted_at") or ""):
        if review.get("submitted_at") and any(trailers(review, "review-run")):
            latest[(review.get("user") or {}).get("login")] = review
    return list(latest.values())


def pending_minor(directory):
    """The P3 ids each reviewer's latest summary carries that no later general comment gives a disposition."""
    comments = [(max(row.get("created_at") or "", row.get("updated_at") or ""), fields["to"])
                for row in read(directory / "general-comments.json") for fields in trailers(row, "reply") if "to" in fields]
    return [fields["id"] for review in latest_reviews(directory) for fields in trailers(review, "finding")
            if fields.get("priority") == "P3"
            and not any(to == fields["id"] and stamp > review["submitted_at"] for stamp, to in comments)]


def print_code(directory):
    root = Path(git("rev-parse", "--show-toplevel"))
    spots = {}
    for row in read(directory / "inline-comments.json"):
        if row.get("path"):
            spots.setdefault(row["path"], []).append(row.get("line") or row.get("original_line") or 1)
    base = "origin/" + read(directory / "pr.json").get("baseRefName", "")
    changed = subprocess.run(["git", *RAW_DIFF, "--name-only", "-z", base + "...HEAD"], cwd=root,
                             capture_output=True, text=True, encoding="utf-8")
    if changed.returncode:
        emit({"changed files": f"unavailable against {base}"})
    for path in changed.stdout.split("\0"):
        if path:
            spots.setdefault(path, [])
    # A minor finding has no comment, only its summary entry's anchor, which is free text and may name any path.
    for review in latest_reviews(directory):
        for path, line in SUMMARY_ANCHOR.findall(review["body"]):
            if path in spots:
                spots[path].append(int(line))
    left, hidden = CODE_BUDGET, []
    for path, lines in spots.items():
        file = root / path
        text = file.read_text(encoding="utf-8", errors="replace") if file.is_file() else "\0"
        rows = [f"{n}\t{row}" for n, row in enumerate(text.splitlines(), 1)]
        if len(text) > left:
            rows = [row for n, row in enumerate(rows, 1) if any(abs(n - spot) <= NEARBY for spot in lines)]
        size = sum(map(len, rows))
        if "\0" in text or not rows or size > left:
            hidden.append(path)
            continue
        left -= size
        print(f"--- {path}")
        print("\n".join(rows))
    if hidden:
        emit({"not shown": hidden})


def inventory(args):
    inspecting = args.execution == "none"
    if inspecting:
        print(INSPECTING + "\n")
    print_sections(INSPECTION_SECTIONS if inspecting else SKIP_SECTIONS)
    directory = collect(args.owner, args.repo, args.number, args.execution)
    target = [args.owner, args.repo, args.number]
    (directory / "target.json").write_text(json.dumps(target), encoding="utf-8")
    print_sections(sections().keys() - set(RECOVERY_SECTIONS) - set(INSPECTION_SECTIONS) - set(SKIP_SECTIONS))
    omitted = [name for name in RECOVERY_SECTIONS if not (inspecting and name in INSPECTION_SECTIONS)]
    print(f"Omitted from {REFERENCE}: {', '.join(omitted)}\n")
    root = Path(git("rev-parse", "--show-toplevel"))
    emit({"repository instructions": [name for name in INSTRUCTIONS if (root / name).is_file()]})
    print_feedback(directory)
    expected, local = read(directory / "pr.json")["headRefOid"], inputs()
    if local["head"] == expected:
        print_code(directory)
    if local["head"] != expected or not local["clean"]:
        emit({"checkout differs": local})
    script, branch = f"python3 {Path(__file__).resolve()}", read(directory / "pr.json").get("headRefName")
    checking = "" if inspecting else f"{ASSESS_PAIR}\n{script} check --before <repository-relative path to fixed source file> {directory} <command>\n"
    print(f"""Next commands:
{checking}{script} brief {directory}
git push origin HEAD:{branch} && {script} publish {directory} <digest>""")
    print("inventory", directory)


def pending(args):
    emit({PENDING: pending_minor(collect(args.owner, args.repo, args.number))})


def login(user):
    """Match app logins across REST and GraphQL, which omits the [bot] suffix."""
    return ((user or {}).get("login") or "").lower().removesuffix("[bot]")


def stamp(row):
    return max(row.get(name) or "" for name in ("submitted_at", "created_at", "updated_at"))


def bullets(body, heading):
    """Read the bullets under a published review heading."""
    found = re.search(rf"^## {heading}\n\n((?:- .*(?:\n|\Z))+)", body, re.MULTILINE)
    return [line[2:] for line in found[1].splitlines()] if found else []


def remaining(args):
    directory = collect(args.owner, args.repo, args.number)
    pr, reviewer = read(directory / "pr.json"), login({"login": args.reviewer})
    rows = {name: read(directory / (name + ".json")) for name in COLLECTIONS}
    reviews = [row for row in rows["reviews"] if login(row.get("user")) == reviewer and any(trailers(row, "review-run"))]
    if not reviews:
        raise ValueError(f"no review by {args.reviewer} has a review-run trailer")
    review = max(reviews, key=stamp)
    body, run = review["body"], list(trailers(review, "review-run"))[-1]
    status = re.match(r"\*\*([^*(]+?)(?: \(advisory\))?\*\*", body)
    summaries = [row for row in rows["general-comments"]
                 if any(trailers(row, "addressed")) or (row.get("body") or "").startswith("**Addressed** at")]
    summary = max(summaries, key=stamp, default={})
    # Feedback can arrive after the round reads the pull request but before it posts its summary.
    covered = max((stamp(row) for row in reviews if stamp(row) < stamp(summary)), default="")

    left = []
    if run.get("head") != pr["headRefOid"]:
        left.append({"review covers another head": run.get("head")})
    if stamp(summary) > stamp(review):
        left.append({"summary newer than the review": summary.get("html_url")})
    if run.get("files") != "complete":
        left.append({"files not fully reviewed": bullets(body, "Coverage gaps")})
    left += [{kind: fields["id"]} for kind in ("finding", "question") for fields in trailers(review, kind)]
    left += [{"prior finding": item} for heading in ("Disputed", "Prior findings") for item in bullets(body, heading)]
    comments = {row["id"]: row for row in rows["inline-comments"]}
    left += [{"unresolved thread": compact(comments.get(thread["firstCommentId"], thread))}
             for thread in rows["threads"] if not thread["isResolved"]]
    author = login(pr["author"])
    for name in ("reviews", "inline-comments", "general-comments"):
        for row in rows[name]:
            text = row.get("body") or ""
            parties = (reviewer,) if any(trailers(row, "review-run")) else (reviewer, author)
            protocol = login(row.get("user")) in parties and PROTOCOL.search(text)
            if text.strip() and stamp(row) >= covered and not protocol and row not in summaries:
                left.append({"feedback": compact(row)})
    emit({"head": pr["headRefOid"], "review": {
        "url": review.get("html_url"), "status": status and status[1], "head": run.get("head"),
        "execution": run.get("execution", "auto"), "submitted_at": review.get("submitted_at")}, "latest summary": summary.get("html_url")})
    emit({"missing verification": bullets(body, "Unfinished verification")})
    emit({"other open items": left})


def change(*options):
    """The blocks of a diff. Decoded leniently, because a file can be text without being UTF-8."""
    shown = subprocess.run(["git", *RAW_DIFF, *options], stdout=subprocess.PIPE, check=True).stdout
    return [part for part in re.split(r"^(?=diff --git )", shown.decode("utf-8", "replace"), flags=re.MULTILINE) if part]


def blob_kind(blob):
    """What a blob holds, or None when that side is absent, empty or not a file."""
    data = subprocess.run(["git", "cat-file", "blob", blob], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    if not data:
        return None
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    return "binary" if b"\0" in data else "text"


def read_command(kinds):
    """A bash or zsh command that prints a change's text as UTF-8, compared when both sides are text."""
    sides = [f"git cat-file blob {blob}" + (" | iconv -f UTF-16 -t UTF-8" if kind == "utf-16" else "")
             for blob, kind in kinds.items() if kind in ("text", "utf-16")]
    return sides[0] if len(sides) == 1 else f"diff -u <({sides[0]}) <({sides[1]})"


def print_change(first):
    """Print the round's diff, with the text of files that an attribute makes Git call binary."""
    blocks, patches, unshown = change(first, "HEAD"), None, []
    for position, block in enumerate(blocks):
        marker = HIDDEN_PATCH.search(block)
        kinds = {blob: blob_kind(blob) for blob in marker.groups()} if marker else {}
        present = {kind for kind in kinds.values() if kind}
        if not present - {"binary"}:
            continue
        if present == {"text"}:
            patches = change("--text", first, "HEAD") if patches is None else patches
            patch = next((text for text in patches if text.startswith(block[:marker.end()])), "")
            if 0 < len(patch) <= CODE_BUDGET:
                blocks[position] = patch
                continue
        unshown.append(read_command(kinds))
    print("".join(blocks).strip() or "No code changed.")
    if unshown:
        emit({"Read the omitted text with these commands before assessing the change": unshown})


def brief(args):
    directory, state = args.directory, inputs()
    if not state["clean"]:
        raise ValueError("commit or remove local changes before review")
    first, inspecting = read(directory / "pr.json")["headRefOid"], inspection_only(directory)
    if inspecting:
        print(INSPECTING + "\n")
    print_sections(REVIEWER_SECTIONS + (INSPECTION_SECTIONS if inspecting else SKIP_SECTIONS + ("Reused and CI evidence",)))
    print_feedback(directory)
    for entry in records(directory / "checks.jsonl"):
        if entry["exit"] is not None:
            emit({"check": entry})
    print_code(directory)
    print_change(first)
    emit({"original_head": first, "final_head": state["head"]})
    if inspecting:
        print(INSPECTING)
    print(f"Submit the assessment with: python3 {Path(__file__).resolve()} drafts --assess {directory.resolve()} <<'EOF'")


def confirmed_replies(directory, comments):
    confirmed = set()
    for entry in records(directory / "write-results.jsonl"):
        if entry["step"] != "reply" or entry["outcome"] != "confirmed":
            continue
        row = comments.get(entry.get("created_id"))
        if row and isinstance(row.get("body"), str) and row.get("in_reply_to_id") == entry["target"]:
            digest = hashlib.sha256(row["body"].encode("utf-8")).hexdigest()
            if digest == entry["body_sha256"]:
                confirmed.add(row["id"])
    return confirmed


def reconcile(args):
    fresh, delta = changes(args.directory, args.created)
    emit({"head": read(fresh / "pr.json")["headRefOid"]})
    show(delta)
    print("reconciled", fresh)


def show(delta):
    for name, old, row in delta:
        emit({"edited" if old else "new": name, "record": compact(row)})


def changes(initial, created, expected_head=None):
    if not (initial / "target.json").is_file():
        raise ValueError("reconciliation requires a complete initial inventory")
    fresh = collect(*read(initial / "target.json"), "none" if inspection_only(initial) else "auto")
    if expected_head and read(fresh / "pr.json")["headRefOid"] != expected_head:
        raise ValueError("live head moved during publication")
    wrappers = set()
    delta = []
    for name in COLLECTIONS:
        filename = name + ".json"
        before = {row["id"]: row for row in read(initial / filename)}
        after = {row["id"]: row for row in read(fresh / filename)}
        excluded = set()
        if name == "inline-comments":
            excluded = confirmed_replies(initial, after)
            wrappers = {after[i].get("pull_request_review_id") for i in excluded}
        elif name == "general-comments":
            excluded = set(created)
        for key, row in after.items():
            if key in before:
                if row.get("body") != before[key].get("body"):
                    delta.append((name, before[key], row))
            elif key not in excluded:
                if name == "reviews" and key in wrappers and not row.get("body"):
                    continue
                delta.append((name, None, row))
    return fresh, delta


def refuse_drift(initial, packet):
    fresh, delta = changes(initial, [], packet["head"])
    for name in COLLECTIONS:
        after = {row["id"]: row for row in read(fresh / (name + ".json"))}
        for row in read(initial / (name + ".json")):
            if row["id"] not in after or after[row["id"]].get("isResolved") != row.get("isResolved"):
                raise ValueError("feedback disappeared or thread state changed, refresh review")
    if not all(status_comment(name, row) for name, _, row in delta):
        show(delta)
        raise ValueError("feedback changed before publication, refresh review")


def status_comment(name, row):
    return name == "general-comments" and (row.get("user") or {}).get("type") == "Bot"


def git(*args):
    return subprocess.run(["git", *args], stdout=subprocess.PIPE, text=True,
                          encoding="utf-8", check=True).stdout.strip()


def inputs():
    return {"head": git("rev-parse", "HEAD"), "cwd": str(Path.cwd()),
            "clean": not git("status", "--porcelain", "--untracked-files=normal")}


def run_check(directory, command, env=None, **details):
    state = inputs()
    entry = dict(state, command=command, exit=None, **details)
    with (directory / "checks.jsonl").open("a", encoding="utf-8") as log:
        print(json.dumps(entry), file=log, flush=True)
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = directory / f"check-{time.time_ns()}.txt"
        output.write_bytes(result.stdout)
        entry.update(exit=result.returncode, stable=state == inputs(), output=str(output))
        print(json.dumps(entry), file=log)
    print("\n".join(result.stdout.decode("utf-8", "replace").splitlines()[-CHECK_TAIL:]))
    emit(entry)
    return entry


def check(args):
    if inspection_only(args.directory):
        raise ValueError("No check ran under execution=none. Continue without it and report the missing evidence.")
    if not args.command:
        raise ValueError("missing check command")
    if not args.before:
        return int(run_check(args.directory, args.command)["exit"] != 0)
    if not inputs()["clean"]:
        raise ValueError("commit local changes before comparing with the original code")

    def run_isolated(**details):
        # Same-size edits within one second can reuse stale bytecode even with -B.
        with tempfile.TemporaryDirectory() as cache:
            env = dict(os.environ, PYTHONPYCACHEPREFIX=cache)
            return run_check(args.directory, args.command, env, **details)

    if run_isolated()["exit"] != 0:
        return 1
    original = read(args.directory / "pr.json")["headRefOid"]
    root = git("rev-parse", "--show-toplevel")

    def restore(source):
        subprocess.run(["git", "restore", "--source", source, "--worktree", "--", *args.before],
                       cwd=root, check=True)

    try:
        restore(original)
        entry = run_isolated(original={"head": original, "paths": args.before})
    finally:
        restore("HEAD")
    if entry["exit"] == 0:
        print("The check also passes with the original code, so it does not demonstrate the fix.")
    return int(entry["exit"] == 0)


def evidence(args):
    current = inputs()
    latest = {}
    for entry in records(args.directory / "checks.jsonl"):
        if "original" not in entry:
            latest[tuple(entry["command"])] = entry
    for entry in latest.values():
        if (current["clean"] and all(entry[k] == v for k, v in current.items())
                and entry["exit"] == 0 and entry["stable"]):
            emit({"candidate": entry})


def reviewed_packet(directory):
    target = read(directory / "target.json")
    plan = read(directory / "round.json")
    metadata = {name: plan.pop(name) for name in ("title", "body") if name in plan}
    if set(plan) != {"head", "review_ids", "replies", "summary"}:
        raise ValueError("expected head, review_ids, replies, summary and optionally title and body")
    if plan["head"] != git("rev-parse", "HEAD"):
        raise ValueError("local HEAD differs from draft head")
    trailer = f"<!-- addressed head={plan['head']} -->"
    if not isinstance(plan["summary"], str) or not plan["summary"].endswith(trailer):
        raise ValueError("summary must end with the full addressed trailer")
    minor, given = pending_minor(directory), {}
    for fields in trailers({"body": plan["summary"]}, "reply"):
        given.setdefault(fields.get("to"), []).append(fields.get("disposition"))
    missing = [i for i in minor if len(given.get(i, [])) != 1 or given[i][0] not in MINOR_DISPOSITIONS]
    if missing:
        raise ValueError(f"give each minor finding one `reply to` trailer on its own line in the summary, with a disposition "
                         f"from {', '.join(MINOR_DISPOSITIONS)}: {', '.join(missing)}")
    if any(trailer in row["body"] for row in read(directory / "general-comments.json")):
        raise ValueError("update existing same-head summary manually")
    pr = read(directory / "pr.json")
    reviews = {row["id"]: row for row in read(directory / "reviews.json")}
    if not plan["review_ids"]:
        raise ValueError("name the addressed reviews in review_ids")
    request = []
    questions = set()
    for review_id in plan["review_ids"]:
        review = reviews[review_id]
        questions.update(re.findall(r"<!-- question id=(\S+) head=", review.get("body") or ""))
        user = review["user"]
        if user["type"] == "Bot" or user["login"] in request:
            continue
        if user["login"].lower() != pr["author"]["login"].lower():
            request.append(user["login"])
        elif f"@{user['login']}" not in plan["summary"]:
            raise ValueError("the PR author cannot be requested, mention them in the summary")
    answers = set(re.findall(r"<!-- reply to=(\S+) disposition=answered\b", plan["summary"]))
    if questions and not answers <= questions:
        raise ValueError(f"unknown answer ids {sorted(answers - questions)}. Copy question ids exactly from {sorted(questions)}")
    threads = {t["firstCommentId"]: t for t in read(directory / "threads.json")}
    rows = []
    for row in plan["replies"]:
        thread = threads[row["comment_id"]]
        if set(row) != {"id", "comment_id", "body", "action"} or not row["body"]:
            raise ValueError("expected id, comment_id, nonempty body and action")
        rows.append(dict(row, thread_id=thread["id"], is_resolved=thread["isResolved"]))
    packet = dict(target=target, url=pr["url"], request=request, head=plan["head"],
                  summary=plan["summary"], replies=rows, metadata=metadata)
    digest = hashlib.sha256(json.dumps(packet, sort_keys=True).encode("utf-8")).hexdigest()
    return packet, digest


def drafts(args):
    directory, head = args.directory, git("rev-parse", "HEAD")
    assessment = sys.stdin.read().strip() if args.assess else ""
    if not assessment and head not in {entry["head"] for entry in records(directory / "assessments.jsonl")}:
        raise ValueError("submit a finished assessment of this head with --assess to open the drafts")
    deadline = time.monotonic() + DRAFT_WAIT
    while not (directory / "round.json").exists() and time.monotonic() < deadline:
        time.sleep(0.25)
    packet, digest = reviewed_packet(directory)
    with (directory / "assessments.jsonl").open("a", encoding="utf-8") as log:
        print(json.dumps({"digest": digest, "head": head, "assessment": assessment}), file=log)
    emit(packet)
    print("digest", digest)


def gh(*args, data=None):
    return subprocess.run(["gh", *args], input=data, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8", check=True).stdout


def confirm_head(packet):
    number = packet["target"][2]
    live = json.loads(gh("pr", "view", str(number), "--json", "url,headRefOid"))
    if live["url"] != packet["url"] or live["headRefOid"] != packet["head"]:
        raise ValueError("target or live head differs from review")


def confirm_target(packet):
    slug = "/".join(packet["target"][:2])
    os.environ.pop("GH_REPO", None)
    if json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"].lower() != slug.lower():
        raise ValueError("target checkout differs from inventory")
    confirm_head(packet)


def write_threads(directory, packet, rows):
    if (directory / "write-results.jsonl").exists():
        raise ValueError("prior thread attempts exist, reconcile manually")
    with (directory / "writes.jsonl").open("x", encoding="utf-8") as stream:
        for row in rows:
            print(json.dumps(row), file=stream)

    loop = block("write-loop.sh", f"private-dir={directory}", f"pr={packet['target'][2]}")
    status = subprocess.run(loop).returncode
    if status == 1:
        confirm_head(packet)
        status = subprocess.run(loop).returncode
    if status:
        raise ValueError("thread loop incomplete, inspect results before manual closeout")


def edit_metadata(directory, packet):
    wanted, number = packet["metadata"], str(packet["target"][2])
    if not wanted:
        return

    def live():
        return json.loads(gh("pr", "view", number, "--json", "title,body"))

    if live() != {name: read(directory / "pr.json")[name] for name in ("title", "body")}:
        raise ValueError("title or description changed after inventory")
    title = ["--title", wanted["title"]] if "title" in wanted else []
    body = ["--body-file", "-"] if "body" in wanted else []
    gh("pr", "edit", number, *title, *body, data=wanted.get("body"))
    after = live()
    if any(after[name].strip() != text.strip() for name, text in wanted.items()):
        raise ValueError("title or description edit not confirmed")
    emit({"edited": sorted(wanted)})


def publish(args):
    directory = args.directory
    packet, digest = reviewed_packet(directory)
    if digest != args.digest:
        raise ValueError("publication differs from reviewed packet")
    if digest not in {entry["digest"] for entry in records(directory / "assessments.jsonl")}:
        raise ValueError("no assessment was recorded for this packet")
    owner, repo, number = packet["target"]
    comments = f"repos/{owner}/{repo}/issues/{number}/comments"
    confirm_target(packet)
    refuse_drift(directory, packet)
    write_threads(directory, packet, packet["replies"])
    edit_metadata(directory, packet)
    confirm_head(packet)
    with (directory / "publication.jsonl").open("x", encoding="utf-8") as log:
        def journal(**entry):
            print(json.dumps(entry), file=log, flush=True)

        journal(posting=digest)
        summary = json.loads(gh("api", "--method", "POST", comments, "--input", "-",
                                data=json.dumps({"body": packet["summary"]})))
        if (not isinstance(summary, dict) or type(summary.get("id")) is not int or not summary.get("html_url")
                or summary.get("body") != packet["summary"]):
            raise ValueError("ambiguous summary response, reconcile before retry")
        journal(created=summary["id"])
        emit({"summary": summary["html_url"]})
        states = carry_late_feedback(directory, packet, summary, journal)
        confirm_head(packet)
        for login in packet["request"]:
            journal(requesting=login)
            gh("pr", "edit", str(number), "--add-reviewer", login)
            journal(requested=login)
    emit({"published": packet["head"], "threads": states, "requested": packet["request"]})
    print("Every write is confirmed and reconciled. Report from this receipt.")


def late_entry(old, row):
    before, after = (old or {}).get("body") or "", row["body"]
    line = f"- [{'Edited' if old else 'New'} feedback from {row['user']['login']}]({row['html_url']})"
    added = after[len(before):].strip() if after.startswith(before) else ""
    # Quote plain sentences only. Markup could forge a trailer, a mention or a heading.
    return line + (f"\n  > {added}" if re.fullmatch(r"[\w .,?!'():;-]{1,400}", added) else "")


def carry_late_feedback(directory, packet, summary, journal):
    fresh, delta = changes(directory, [summary["id"]], packet["head"])
    late = [(old, row) for name, old, row in delta
            if row.get("body") and row["user"]["login"] != summary["user"]["login"]
            and not status_comment(name, row)]
    show([entry for entry in delta if status_comment(entry[0], entry[2])])
    threads = {t["firstCommentId"]: t for t in read(fresh / "threads.json")}
    states = {row["comment_id"]: "resolved" if threads[row["comment_id"]]["isResolved"] else "open"
              for row in packet["replies"]}
    if not late:
        return states
    current = {row["id"]: row for row in read(fresh / "general-comments.json")}
    if current.get(summary["id"], {}).get("body") != packet["summary"]:
        raise ValueError("published summary missing or changed")
    reopen = {}
    for _, row in late:
        thread = threads.get(row.get("in_reply_to_id") or row["id"])
        if thread and thread["isResolved"]:
            reopen[thread["id"]] = dict(
                id=f"late-{row['id']}", comment_id=thread["firstCommentId"], thread_id=thread["id"],
                action="reopen", is_resolved=True,
                body="Reopening: feedback here changed after this round's inventory and has not been assessed yet.")
    if reopen:
        (directory / "late").mkdir()
        write_threads(directory / "late", packet, list(reopen.values()))
    notice = ("**Unaddressed** — this feedback arrived after the round's inventory and still needs the PR author:\n\n"
              + "\n".join(late_entry(old, row) for old, row in late)
              + "\n\nThe rest covers only the feedback inventoried before that.\n\n")
    owner, repo, _ = packet["target"]
    journal(amending=summary["id"])
    amended = json.loads(gh("api", "--method", "PATCH", f"repos/{owner}/{repo}/issues/comments/{summary['id']}",
                            "--input", "-", data=json.dumps({"body": notice + packet["summary"]})))
    if amended.get("id") != summary["id"] or amended.get("body") != notice + packet["summary"]:
        raise ValueError("ambiguous summary update, reconcile before retry")
    journal(amended=summary["id"])
    emit({"unaddressed, listed above the summary": [compact(row) for _, row in late]})
    return {**states, **{row["comment_id"]: "reopened" for row in reopen.values()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for action in (inventory, pending, remaining):
        start = commands.add_parser(action.__name__)
        start.add_argument("owner")
        start.add_argument("repo")
        start.add_argument("number", type=int)
        start.set_defaults(run=action)
        if action is remaining:
            start.add_argument("--reviewer", required=True, metavar="LOGIN", help="read this reviewer's latest review with a review-run trailer")
        if action is inventory:
            start.add_argument("--execution", choices=("auto", "none"), default="auto",
                               help="choose none to print the inspection rules and refuse checks for this round")
    for action in (check, evidence, brief, drafts, publish, reconcile):
        sub = commands.add_parser(action.__name__)
        sub.set_defaults(run=action)
        if action is check:
            sub.add_argument("--before", action="append", default=[], metavar="PATH",
                             help="also run with this repository-relative path as it was at the inventoried head, expecting failure")
        if action is drafts:
            sub.add_argument("--assess", action="store_true", help="record the assessment given on stdin first")
        sub.add_argument("directory", type=Path)
        if action is reconcile:
            sub.add_argument("--created", nargs="+", type=int, default=[])
        if action is publish:
            sub.add_argument("digest")
        if action is check:
            sub.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"round: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
