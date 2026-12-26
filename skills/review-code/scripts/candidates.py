#!/usr/bin/env python3
"""Candidates of one review: what a searcher records, and the review's findings built from the answers.

A library with no command line. review_context.py calls it for `--brief`, `--record` and `--candidates`;
render_review.py calls it to turn `decisions` into findings and questions. The printed text lives in
references/search-briefs.md. This module fills it in and decides nothing about a candidate. Flagged wording
never drops or rewords one. It asks for `holds`, what the reviewer checked, and judges nothing about its truth.

The store keeps the lists under `candidates`, by brief:
    {"A": {"items": [ITEM, ...], "none": "what was searched" or null, "complete": true}, "B": ...}
    ITEM: {"id": "A1", "path", "start", "end" (null for a whole file), "trigger", "result", "fix", "doubt",
           "placed": false when the location is no changed line, so the answer must give `at`,
           "side": "LEFT" only for a deleted line of a file that still exists}

Input of `--record`, one line per candidate, with ` | ` inside code protected by backticks:
    path:start-end | who triggers it and how | faulty step and what they see | fix | doubt, if any
    none | what was searched
A deleted line is `path:b42` or `path:b42-b44`, as the full diff labels it. A delta counts deleted lines from the
prior head, where no comment can go, so such a location needs `at`, and so does a line of a deleted file. A range
keeps only its deleted lines, in one hunk. `./` in front of a path means that file, whatever its name looks like.

`decisions` maps every recorded id to exactly one answer:
    {"keep": "P2 consider bug", "seen": ["path:line"], "trace": "..."}   seen and trace required on
                                                                        must-fix, security and compatibility
    {"question": "...?", "evidence": "...", "settled_by": "..."}
    {"same_as": "A1"}   {"prior": "<prior item id>"}   {"drop": "reason"}
`keep` and `question` may replace `trigger`, `result`, `title`, `at` (path:start-end) or `id`; `keep` also
`fix`, `fix_at` (another repair site) and `source`. Either needs `holds` when its final trigger, result or
`evidence` has a flagged word: one sentence naming the counterexample looked for and where, with a `path:line`. It
covers every flagged word in the answer, stays in decisions.json and is ignored where nothing needs it. Fixes,
titles and `settled_by` ask for something, so they are not checked.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Any, Iterable, Optional

LETTERS = ("A", "B")
BRIEFS = Path(__file__).absolute().parent.parent / "references" / "search-briefs.md"
MAX_WORDS = 45
MAX_TITLE = 90
MAX_HUNKS = 40
NEAR = 3  # lines, git's usual context
BLOCK_START = r"\n[ \t]*(?:\n|(?:[-*+]|\d{1,9}[.)]|#{1,6})[ \t]|>)"  # what ends a paragraph: a blank line, list item, heading or quote
CODE_SPAN = re.compile(rf"(?<!`)(`+)(?!`)(?:(?!{BLOCK_START})[\s\S])+?(?<!`)\1(?!`)")
FENCED = re.compile(r"^ {0,3}(?P<fence>(?P<mark>`){3,}(?!.*`)|~{3,}).*(?:[\s\S]*?\n {0,3}(?P=fence)(?(mark)`|~)*[^\S\n]*$|[\s\S]*\Z)", re.MULTILINE)
PLACE = re.compile(r"(?P<path>.+?)(?::(?P<old>b?)L?(?P<start>\d+)(?:-(?:(?P=old))?L?(?P<end>\d+))?(?:,\s*[\dbL-]+)*)?")  # the first of several ranges
GIT_SIDE = re.compile(r"^[ab]/")
SEEN = re.compile(r"\S.*:b?\d+(?:-b?\d+)?")
CITED = re.compile(r"[^\s:]:b?\d+")  # a path:line somewhere in a sentence
HUNK = re.compile(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
# A word inside a name, an option, a path or a call, such as `read-only`, `--skip-tests` or `any(`, is no claim.
WORD = r"(?<![\w./-])(?:{})(?![\w/(-])"
FLAGS = {
    "sweeping": re.compile(WORD.format("any|all|always|never|only|every|forever|permanently"), re.IGNORECASE),
    "history": re.compile(WORD.format("no longer|previously|formerly"), re.IGNORECASE),
    "skips": re.compile(WORD.format("skip(?:s|ped|ping)?|bypass(?:es|ed|ing)?"), re.IGNORECASE),
}
HARMLESS = re.compile(r"\b(?:if any|whether any|at all|after all|above all|first of all|not only)\b|\"[^\"\n]*\"|“[^”\n]*”", re.IGNORECASE)
PRIORITIES = ("P0", "P1", "P2", "P3")
ACTIONS = ("must-fix", "consider")
PROVEN_KINDS = ("security", "compatibility")
SHARED = {"trigger", "result", "title", "at", "id"}
ANSWERS = {"keep": SHARED | {"seen", "trace", "fix", "fix_at", "source"}, "question": SHARED | {"seen", "evidence", "settled_by"},
           "same_as": set(), "prior": set(), "drop": set()}


class BadLine(Exception):
    """A recorded line or place the script cannot use, with the reason."""


# --- text ---------------------------------------------------------------------


def section(name: str, **values: str) -> str:
    """One section of search-briefs.md, filled in."""
    for part in BRIEFS.read_text(encoding="utf-8").split("\n## ")[1:]:
        heading, _, body = part.partition("\n")
        if heading.partition(":")[0] == name:
            text = body.strip()
            for key, value in values.items():
                text = text.replace("{" + key + "}", value)
            return f"## {heading}\n\n{text}\n"
    raise ValueError(f"{BRIEFS} has no section `{name}`")


def mask(text: str) -> str:
    """The text with every fenced block and code span blanked, same length. No span reaches across a block."""
    return CODE_SPAN.sub(lambda match: "x" * len(match[0]), FENCED.sub(lambda match: "\n" * len(match[0]), text))


def flagged(*texts: str) -> dict[str, list[str]]:
    """The words in published text that claim reach, history or a skipped step, by the rule that covers them."""
    text = HARMLESS.sub(lambda match: "x" * len(match[0]), "\n".join(map(mask, texts)))
    found = {name: list(dict.fromkeys(match[0].lower() for match in words.finditer(text))) for name, words in FLAGS.items()}
    return {name: hits for name, hits in found.items() if hits}


def one_line(prose: str) -> str:
    """The prose on one line, with the spaces inside code spans kept."""
    parts, last = [], 0
    for span in CODE_SPAN.finditer(prose):
        parts += [re.sub(r"\s+", " ", prose[last:span.start()]), span[0].replace("\n", " ")]
        last = span.end()
    return "".join([*parts, re.sub(r"\s+", " ", prose[last:])]).strip()


def sentence(text: str) -> str:
    """The text on one line with an end mark. A fenced block keeps its own lines."""
    parts, last = [], 0
    for start, end in [*(block.span() for block in FENCED.finditer(text)), (len(text), len(text))]:
        prose = one_line(text[last:start])
        ended = not prose or prose.endswith((".", "!", "?", ":") if start < end else (".", "!", "?"))
        parts += [prose if ended else prose + ".", text[start:end]]
        last = end
    return "\n".join(filter(None, parts))


def title_of(fix: str) -> str:
    """The fix's first sentence, cut between words when it is long."""
    block = FENCED.search(fix)
    fix = one_line(fix[:block.start()]).rstrip(":") if block else one_line(fix)
    end = re.search(r"[.!?](?=\s|$)", mask(fix))
    title = fix[:end.start()] if end else fix
    if len(title) > MAX_TITLE:
        title = title[:MAX_TITLE].rsplit(" ", 1)[0].rstrip(",:")
        if title.count("`") % 2:
            title = title.rpartition("`")[0].rstrip()
        title += "…"
    return title


def slug(text: str, words: int) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", text.lower())[:words])[:60].strip("-")


# --- recording ----------------------------------------------------------------


def deleted_lines(diff: str) -> list[list[int]]:
    """The old line numbers one file's diff deletes, by hunk. Hunks have git's usual context, however much the diff shows."""
    hunks: list[list[int]] = []
    old = unchanged = 0
    for row in diff.split("\n"):
        hunk = HUNK.match(row)
        if hunk:
            old, unchanged = int(hunk[1]), 0
            hunks.append([])
        elif hunks and row[:1] in (" ", ""):
            old, unchanged = old + 1, unchanged + 1
        elif hunks and row[0] in "+-":
            if unchanged > 2 * NEAR:
                hunks.append([])
            unchanged = 0
            if row[0] == "-":
                hunks[-1].append(old)
                old += 1
    return hunks


def known_paths(context: Any, blocks: Iterable[Any] = (), others: Iterable[str] = ()) -> dict[str, Any]:
    """Every changed path, renamed ones under both names, to its manifest row with the lines the full diff's blocks delete.

    A file that a location may name but the full diff does not change has no row: `others`, and the manifest's `shadowed`.
    """
    deleted: dict[str, list[list[int]]] = {}
    for block in blocks:  # a file that becomes a link has two
        deleted.setdefault(block["path"], []).extend(deleted_lines(block["text"]))
    rows = [{**row, "deleted": deleted.get(row["path"], [])}
            for row in context.get("manifest") or [] if isinstance(row, dict) and isinstance(row.get("path"), str)]
    return {**dict.fromkeys([*others, *(name for row in rows for name in row.get("shadowed", ()))]),
            **{row["old_path"]: row for row in rows if row.get("old_path")}, **{row["path"]: row for row in rows}}


def within_checkout(path: str) -> str:
    """An absolute path inside the current checkout as git names it, and any other path as it is."""
    here = Path.cwd()
    root = next((folder for folder in (here, *here.parents) if (folder / ".git").exists()), None)
    if root is None or not os.path.isabs(path):
        return path
    folder, name = os.path.split(path)
    relative = os.path.relpath(os.path.join(os.path.realpath(folder), name), os.path.realpath(root))
    return path if Path(relative).parts[:1] == ("..",) else relative


def other_readings(name: str) -> set[str]:
    """The files a location may mean when it is also the name of this one."""
    match = PLACE.fullmatch(name)
    parts = {name, match["path"] if match else name}
    return (parts | {GIT_SIDE.sub("", part) for part in parts}) - {name}


def read_place(text: str, known: dict[str, Any]) -> tuple[dict[str, Any], Optional[re.Match[str]]]:
    """The changed file a location names, with the match that holds its lines, or None for the whole file.

    The text may be a file name that looks like a line, `a/` and `b/` may be git's, and a path may be absolute. Every
    reading that names a file counts, and two of them are refused.
    """
    written = text.strip().strip("`")
    match = PLACE.fullmatch(written)
    if match is None:
        raise BadLine("the location is empty")
    exact = written.startswith("./")
    found: dict[tuple[str, bool], Optional[dict[str, Any]]] = {}
    for name, lined in ((written, False), (match["path"], match["start"] is not None)):
        for path in (name[2:],) if exact else (within_checkout(name), GIT_SIDE.sub("", name)):
            if path in known:
                row = known[path]
                found[row["path"] if row else path, lined] = row
        if exact and found:
            break
    changed = {key: row for key, row in found.items() if row}
    if not changed:
        named = next(iter(found))[0] if found else match["path"]
        raise BadLine(f"`{named}` is not a changed file")
    if len(found) > 1:
        lines = written[len(match["path"]):]
        clear = " or ".join(f"`./{path}`" if not lined else f"`./{path}{lines}`" if path + lines not in known else f"`{path}{lines}-{lines[1:]}`"
                            for path, lined in changed)
        outside = "".join(f", and `{path}` is not a changed file" for (path, _lined), row in found.items() if not row)
        raise BadLine(f"`{written}` has more than one reading{outside}. Write {clear}")
    (_path, lined), row = next(iter(changed.items()))
    return row, match if lined else None


def parse_place(text: str, known: dict[str, Any]) -> dict[str, Any]:
    """Resolve `path:start-end` or `path` to a changed file."""
    row, match = read_place(text, known)
    if match is None:
        return {"path": row["path"], "start": None, "end": None}
    start, end = int(match["start"]), int(match["end"] or match["start"])
    deleted = row["status"].startswith("D")
    if deleted or match["old"]:
        # GitHub shows context lines on the RIGHT side, so a LEFT comment starts and ends on a deleted line.
        gone = next(filter(None, ([line for line in hunk if start <= line <= end] for hunk in row["deleted"])), None)
        if gone is None:
            raise BadLine(f"`{match[0]}` holds no line that the diff deletes")
        return {"path": row["path"], "start": gone[0], "end": gone[-1], **({} if deleted else {"side": "LEFT"})}
    last = row["lines"] + bool(row.get("unterminated"))
    if start < 1 or end < start or start > last:
        raise BadLine(f"`{match[0]}` is no line range of the file, which has {last} lines")
    return {"path": row["path"], "start": start, "end": min(end, last)}


def in_old_version(text: str, known: dict[str, Any]) -> bool:
    """Whether a location is numbered in the old version: a `b` line, or a line of a deleted file."""
    try:
        row, match = read_place(text, known)
    except BadLine:
        return False
    return match is not None and (bool(match["old"]) or row["status"].startswith("D"))


def locate(text: str, known: dict[str, Any], section: str) -> dict[str, Any]:
    """The recorded location, kept as written when no changed line matches it. The answer then names one."""
    try:
        place = parse_place(text, known)
        if section == "diff" or place["start"] is None or not in_old_version(text, known):
            return {**place, "placed": True}
    except BadLine:
        pass
    return {"path": text.strip().strip("`"), "start": None, "end": None, "placed": False}


def place_text(item: dict[str, Any]) -> str:
    if item["start"] is None:
        return item["path"]
    mark = "b" if "side" in item else ""
    return f"{item['path']}:{mark}{item['start']}" + (f"-{mark}{item['end']}" if item["end"] != item["start"] else "")


def split_fields(line: str, known: dict[str, Any]) -> list[str]:
    """The fields of one row, without a list number in front."""
    line = re.sub(r"^\|\s*|\s*\|$", "", line.strip())
    cuts = [(match.start(), match.end()) for match in re.finditer(r"\s\|(?=\s|$)", mask(line))]
    starts, ends = [0, *(end for _start, end in cuts)], [*(start for start, _end in cuts), len(line)]
    fields = [line[start:end].strip() for start, end in zip(starts, ends)]
    if len(fields) < 5 or not re.fullmatch(r"[AB]?\d{1,2}[.):]?", fields[0]):
        return fields
    if fields[0] in known and len(fields) == 5:
        raise BadLine(f"`{fields[0]}` is a list number or the changed file of that name. Leave the number out, or write `./{fields[0]}` for the file")
    return fields[1:]


def parse_lines(text: str, known: dict[str, Any], section: str) -> tuple[list[dict[str, Any]], Optional[str], list[str]]:
    """The usable candidates, what an empty search covered, and one problem per unusable line."""
    items: list[dict[str, Any]] = []
    none: Optional[str] = None
    problems: list[str] = []
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        problems.append("nothing was sent; send one line per candidate, or `none | what you searched`")
    for line in lines:
        try:
            fields = split_fields(line, known)
            if fields[0].lower() == "none" and not (len(fields) > 3 and fields[0] in known):
                if len(fields) < 2 or not fields[1]:
                    raise BadLine("say what you searched: `none | what you searched`")
                none = " ".join(fields[1:])
                continue
            if len(fields) not in (4, 5) or not all(fields[:4]):
                raise BadLine(f"expected 4 filled fields and an optional doubt, got {len(fields)}. Put code that contains ` | ` in backticks")
            items.append({**locate(fields[0], known, section), "trigger": sentence(fields[1]), "result": sentence(fields[2]),
                          "fix": sentence(fields[3]), "doubt": fields[4] if len(fields) == 5 else ""})
        except BadLine as error:
            problems.append(f"`{line.strip()[:70]}`: {error}")
    return items, none, problems


def lists_of(store: Any) -> dict[str, Any]:
    lists = store.get("candidates") if isinstance(store, dict) else None
    return lists if isinstance(lists, dict) else {}


def missing_lists(store: Any) -> list[str]:
    return [letter for letter in LETTERS if not (lists_of(store).get(letter) or {}).get("complete")]


def all_items(store: Any) -> list[dict[str, Any]]:
    return [item for letter in LETTERS for item in (lists_of(store).get(letter) or {}).get("items", [])]


def section_flag(section: str) -> str:
    return "" if section == "diff" else f" --section {section}"


def section_in_use(store: Any, delta: bool) -> str:
    """The section the recorded lists were searched in, or the declared scope when there is no list."""
    recorded = [entry.get("section", "diff") for entry in lists_of(store).values()]
    delta = "delta-diff" in recorded if recorded else delta and bool((store.get("context") or {}).get("delta"))
    return "delta-diff" if delta else "diff"


def add(store: Any, letter: str, text: str, blocks: Iterable[Any], section: str = "diff") -> tuple[list[dict[str, Any]], list[str]]:
    """Append the usable lines to one list, given the full diff's blocks. A resent line is not added twice, so a retry is safe."""
    entry = store.setdefault("candidates", {}).setdefault(letter, {"items": [], "none": None, "complete": False})
    if section != "diff":
        entry["section"] = section
    known = known_paths(store["context"], blocks, () if section == "diff" else known_paths(store["context"]["delta"]))
    parsed, none, problems = parse_lines(text, known, section)
    added = []
    for item in parsed:
        if all({**item, "id": old["id"]} != old for old in entry["items"]):
            item["id"] = f"{letter}{len(entry['items']) + 1}"
            entry["items"].append(item)
            added.append(item)
    entry["none"] = None if entry["items"] else none or entry["none"]
    entry["complete"] = not problems
    return added, problems


def changed_runs(blocks: Iterable[Any]) -> list[dict[str, Any]]:
    """Each changed place in the stored diff, by its lines at the head, or at the base for a deleted file.

    `old` holds its first and last line in the old version.
    """
    runs: list[dict[str, Any]] = []
    for block in blocks:
        body = block["text"].split("\n")
        deleted, inside, line, old, last = any(row.startswith("deleted file mode") for row in body[:6]), False, 0, 0, None
        for row in body:
            hunk = HUNK.match(row)
            if hunk:
                inside, line, old, last = True, int(hunk[1] if deleted else hunk[2]), int(hunk[1]), None
            elif inside and row[:1] in ("+", "-"):
                if last is not None and line - last["end"] <= NEAR:
                    last["end"], last["old"][1] = max(last["end"], line), max(last["old"][1], old)
                else:
                    last = {"path": block["path"], "start": max(line, 1), "end": max(line, 1), "old": [old, old]}
                    runs.append(last)
                line += deleted or row[0] == "+"
                old += row[0] == "-"
            elif inside and row[:1] in (" ", ""):  # diff.suppressBlankEmpty prints an empty context line bare
                line += 1
                old += 1
    return runs


def without_candidate(runs: list[dict[str, Any]], items: list[dict[str, Any]]) -> list[str]:
    def covered(run: dict[str, Any]) -> bool:
        def near(item: dict[str, Any]) -> bool:
            start, end = run["old"] if "side" in item else (run["start"], run["end"])
            return item["start"] is None or (item["start"] <= end + NEAR and item["end"] >= start - NEAR)
        return any(item["path"] == run["path"] and near(item) for item in items)
    return [place_text(run) for run in runs if not covered(run)]


# --- replies ------------------------------------------------------------------


def span(items: list[dict[str, Any]]) -> str:
    ids = [item["id"] for item in items]
    return "no candidate" if not ids else ids[0] if len(ids) == 1 else f"{ids[0]} to {ids[-1]}"


def brief(letter: str, record: str) -> str:
    return "\n".join([section(f"Brief {letter}"), section("Record", record=record)])


def reader_brief(letter: str, record: str, diff: str) -> str:
    """A reader's role, the diff or its first part, and the brief."""
    return "\n".join([section("Reader"), diff + "\n", brief(letter, record)])


def large_change_brief(letter: str, record: str, revisions: str) -> str:
    """The same for a diff the reader prints with git."""
    return "\n".join([section("Reader"), section("Large change", range=revisions), brief(letter, record)])


def second_search(store: Any, blocks: Iterable[Any], record: str) -> str:
    items = lists_of(store)["A"]["items"]
    places = without_candidate(changed_runs(blocks), items)
    more = f" and {len(places) - MAX_HUNKS} more" if len(places) > MAX_HUNKS else ""
    hunks = (f"These changed lines have no candidate. Take them first: {', '.join(places[:MAX_HUNKS])}{more}." if places
             else "Every changed place has a candidate nearby.")
    return "\n".join([section("Second search", recorded=span(items), hunks=hunks, record=record), section("Brief B")])


def tighten(store: Any, record: str) -> str:
    """Every candidate with its flagged words, then the rules and the candidates that need more than wording."""
    items = all_items(store)
    if not items:
        return "Both lists are empty. Finalize with `\"decisions\": {}`.\n"
    rows, long = [], []
    for item in items:
        doubt = f" | doubt: {item['doubt']}" if item["doubt"] else ""
        words = [word for hits in flagged(item["trigger"], item["result"]).values() for word in hits]
        mark = f"[{', '.join(words)}] " if words else ""
        rows.append(f"{item['id']} {mark}{place_text(item)} | {item['trigger']} | {item['result']} | {item['fix']}{doubt}")
        if len(f"{item['trigger']} {item['result']}".split()) > MAX_WORDS:
            long.append(item["id"])
    unplaced = [item["id"] for item in items if not item["placed"]]
    text = section("Tighten", record=record, merge_base=store["context"]["merge_base"],
                   long=f"Too long: {', '.join(long)}." if long else "", unplaced=f"Needed for: {', '.join(unplaced)}." if unplaced else "")
    return "## Candidates (flagged words in brackets; a question also publishes its trigger and result)\n\n" + "\n".join(rows) + "\n\n" + re.sub(r" +\n", "\n", text)


# --- answers ------------------------------------------------------------------


class Built:
    """Findings and questions built from the answers, the problems, and which answer each item came from."""

    def __init__(self) -> None:
        self.items: dict[str, list[dict[str, Any]]] = {"findings": [], "questions": []}
        self.origin: dict[str, list[str]] = {"findings": [], "questions": []}
        self.problems: list[str] = []
        self.reported: set[str] = set()  # item ids with a problem already named


def text_of(answer: dict[str, Any], key: str, default: str = "") -> str:
    value = answer.get(key, default)
    return "\n".join(value.splitlines()).strip() if isinstance(value, str) else ""  # the renderer splits lines this way too


def proof_of(answer: dict[str, Any], required: bool) -> tuple[Optional[str], str]:
    """The reviewer's own trace and cited lines as one evidence line, or what is missing from them."""
    seen, trace = answer.get("seen", []), " ".join(text_of(answer, "trace").split())
    cited = [seen] if isinstance(seen, str) else seen
    if not isinstance(cited, list) or not all(isinstance(place, str) for place in cited):
        return None, '`seen` lists the lines you opened, such as ["src/a.py:40", "src/b.py:12-15"]'
    wrong = [place.strip() for place in cited if not SEEN.fullmatch(place.strip())]
    if wrong:
        return None, (f"`seen` needs a line for {', '.join(f'`{place[:120]}`' for place in wrong)}; write each entry as `path:line` or "
                      "`path:start-end`")
    if required and not (cited and trace):
        return None, ("a must-fix, security or compatibility finding needs `seen` (the lines that show the failure) and `trace` "
                      "(how the caller reaches them and what fails)")
    if not cited and not trace:
        return None, ""
    return " ".join(filter(None, [sentence(trace) if trace else "", f"Lines: {', '.join(p.strip() for p in cited)}." if cited else ""])), ""


def build(decisions: Any, store: Any, prior_items: Any, blocks: Iterable[Any], delta: bool = False) -> Built:
    """Turn one answer per candidate into findings and questions, given the full diff's blocks. Every problem is collected."""
    built = Built()
    known = known_paths(store.get("context") or {}, blocks)
    section_used = section_in_use(store, delta)
    command = f"review_context.py --from <store>{section_flag(section_used)}"
    for letter in missing_lists(store):
        built.problems.append(f"decisions: list {letter} is not recorded; run `{command} --brief {letter}` and follow it")
    items = all_items(store)
    if not isinstance(decisions, dict):
        built.problems.append("decisions: map every recorded id to its answer")
        return built
    recorded = {item["id"] for item in items}
    unanswered = [item["id"] for item in items if item["id"] not in decisions]
    if unanswered:
        built.problems.append(f"decisions: no answer for {', '.join(unanswered)}")
    for name in sorted(set(decisions) - recorded):
        built.problems.append(f"decisions.{name[:20]}: never recorded; add a new failure with `{command} --record B`")
    prior = {row["id"] for row in prior_items if isinstance(row, dict) and isinstance(row.get("id"), str)} if isinstance(prior_items, list) else set()
    given = {answer["id"] for answer in decisions.values() if isinstance(answer, dict) and isinstance(answer.get("id"), str)}
    taken = prior | given

    def problem(name: str, text: str) -> None:
        built.problems.append(f"decisions.{name}: {text}")

    for item in items:
        name, answer = item["id"], decisions.get(item["id"])
        if name not in decisions:
            continue
        if isinstance(answer, dict):
            answer = {key: part for key, part in answer.items() if part is not None}
        kinds = [key for key in ANSWERS if key in answer] if isinstance(answer, dict) else []
        if len(kinds) != 1:
            problem(name, f"give exactly one of {', '.join(ANSWERS)}")
            continue
        kind = kinds[0]
        unknown = sorted(set(answer) - ANSWERS[kind] - {kind, "holds"})
        if unknown:
            problem(name, f"`{kind}` takes no {', '.join(unknown)}")
        value = text_of(answer, kind)
        blank = [key for key in answer if key not in ("seen", "holds") and not text_of(answer, key)]
        if blank:
            problem(name, f"write text in {', '.join(blank)}")
            continue
        if kind == "prior" and value not in prior:
            problem(name, f"`{value}` is not in `prior_items`")
        if kind == "same_as":
            seen_ids = [name]
            while value in recorded and value not in seen_ids and isinstance(decisions.get(value), dict) and "same_as" in decisions[value]:
                seen_ids.append(value)
                value = text_of(decisions[value], "same_as")
            if value not in recorded or value in seen_ids:
                problem(name, "`same_as` must lead to another candidate with its own answer")
        if kind not in ("keep", "question"):
            continue

        place = item
        if "at" in answer:
            try:
                place = parse_place(answer["at"], known)
            except BadLine as error:
                problem(name, f"at: {error}")
                continue
        elif not item["placed"]:
            prior_line = " (a delta counts deleted lines from the prior head)" if section_used != "diff" and in_old_version(item["path"], known) else ""
            problem(name, f"`{item['path']}` is no changed line{prior_line}; add `at` with the changed lines that cause the failure, as `path:start-end`")
            continue
        row = known.get(place["path"], {})
        anchor: dict[str, Any] = {"type": "file", "path": place["path"]}
        if place["start"] is not None:
            anchor = {"type": "line", "path": place["path"], "start_line": place["start"], "end_line": place["end"],
                      "side": "LEFT" if "side" in place or str(row.get("status", "")).startswith("D") else "RIGHT"}
        trigger, result = sentence(text_of(answer, "trigger", item["trigger"])), sentence(text_of(answer, "result", item["result"]))
        fix = sentence(text_of(answer, "fix", item["fix"]))
        title = text_of(answer, "title") or (value if kind == "question" else title_of(fix))
        identity = text_of(answer, "id")
        if not identity:
            base = f"{slug(Path(place['path']).stem, 6) or 'file'}/{slug(title, 7) or name.lower()}"
            identity, count = base, 2
            while identity in taken:
                identity, count = f"{base}-{count}", count + 1
            taken.add(identity)
        entry: dict[str, Any] = {"id": identity, "title": title}
        words = [word for hits in flagged(trigger, result, text_of(answer, "evidence")).values() for word in hits]
        if words and "holds" not in answer:
            problem(name, f"the final text says {', '.join(f'`{word}`' for word in words)}; name the case you traced instead, or add "
                          "`holds`: one sentence with the counterexample you looked for and where, as `path:line`")
        elif words and not CITED.search(text_of(answer, "holds")):
            problem(name, "`holds` names where you looked for the counterexample, with at least one `path:line`")
        if kind == "question":
            if "evidence" not in answer or "settled_by" not in answer:
                problem(name, "a question needs `evidence` (what you saw) and `settled_by` (who or what can settle it)")
                built.reported.add(identity)
            wrong = proof_of(answer, False)[1]
            if wrong:
                problem(name, wrong)
            why = "Possible failure:"
            for part in (trigger, result):  # a fence opens on its own line, and nothing follows one on its closing line
                why += ("\n" if "\n" in why or FENCED.match(part) else " ") + part
            entry.update(evidence=text_of(answer, "evidence"), why_it_matters=why,
                         answer=text_of(answer, "settled_by"), anchor=anchor)
            built.items["questions"].append(entry)
            built.origin["questions"].append(name)
            continue
        verdict = value.split()
        priority = [word for word in verdict if word in PRIORITIES]
        action = [word for word in verdict if word in ACTIONS]
        rest = [word for word in verdict if word not in PRIORITIES + ACTIONS]
        if not (len(priority) == len(action) == len(rest) == 1):
            problem(name, "`keep` is a priority, an action and a kind, such as `P1 must-fix bug`")
            continue
        entry.update(priority=priority[0], action=action[0], kind=rest[0], trigger=trigger, impact=result, change=fix, anchor=anchor)
        if "source" in answer:
            entry["source"] = text_of(answer, "source")
        if "fix_at" in answer:
            site = PLACE.fullmatch(text_of(answer, "fix_at"))
            if site is None or site["old"]:
                problem(name, "`fix_at` is one place at the head, as `path` or `path:start-end`")
            else:
                entry["fix"] = {"path": site["path"], **({"start_line": int(site["start"]), "end_line": int(site["end"] or site["start"])}
                                                         if site["start"] else {})}
        proof, wrong = proof_of(answer, action[0] == "must-fix" or rest[0] in PROVEN_KINDS)
        if wrong:
            problem(name, wrong)
            built.reported.add(identity)
        elif proof:
            entry["proof"] = proof
        built.items["findings"].append(entry)
        built.origin["findings"].append(name)
    order = sorted(range(len(built.origin["findings"])), key=lambda index: built.items["findings"][index]["priority"])
    built.items["findings"] = [built.items["findings"][index] for index in order]
    built.origin["findings"] = [built.origin["findings"][index] for index in order]
    return built
