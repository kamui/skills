#!/usr/bin/env python3
"""Run python3 tests/review-code/test_render_payload.py to validate payloads and batch emission.

No arguments. Exit 0 on success or 1 on a mismatch.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "review-code" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from payload_fixtures import (
    FINDING_MARKDOWN, OBSERVATION_MARKDOWN, QUESTION_ENTRY, QUESTION_MARKDOWN,
    SUMMARY_BODY, UNANCHORED_FINDING_MARKDOWN, unanchored_payload, valid_payload,
)
from render_review import (
    PERMISSION_SENTENCE, SUMMARY_REFERENCE, WORKFLOW, emit_batch, referenced_items,
    render_reference, run_identity, run_trailer_fields, validate,
)
from review_fixtures import (
    BLOB, CONTEXT, FINDING_FRAGMENT, HEAD, MERGE_BASE, QUESTION_FRAGMENT,
    REPO as REPOSITORY_URL,
)

OTHER_SHA = "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"
MERGE_BASE_BLOB = f"{REPOSITORY_URL}/blob/{MERGE_BASE}"

PLAIN_FINDING_FRAGMENT = "anchor `src/payments.ts:42`; fix `src/retry-policy.ts:18`"
PLAIN_QUESTION_FRAGMENT = "anchor `src/queue.ts (file)`"
# A file the change deletes exists only at the merge-base, so its anchor links there (issue #84).
DELETED_PATH = "src/legacy-queue.ts"
DELETED_ANCHOR = {"type": "file", "path": DELETED_PATH, "side": "LEFT"}
DELETED_FRAGMENT = f"anchor [`{DELETED_PATH}`]({MERGE_BASE_BLOB}/{DELETED_PATH}) (file)"
DELETED_AT_HEAD_FRAGMENT = f"anchor [`{DELETED_PATH}`]({BLOB}/{DELETED_PATH}) (file)"
def plain_payload() -> dict[str, Any]:
    """The same review without `repository_url`: every coordinate is a code span."""
    payload = valid_payload()
    del payload["summary"]["repository_url"]
    payload["summary"]["body"] = SUMMARY_BODY.replace(FINDING_FRAGMENT, PLAIN_FINDING_FRAGMENT).replace(
        QUESTION_FRAGMENT, PLAIN_QUESTION_FRAGMENT
    )
    return payload


def deleted_file_payload() -> dict[str, Any]:
    """The contract example with its question re-anchored on a file the change deletes.

    The question's file anchor carries ``side: LEFT`` and links at the merge-base,
    the only revision the file exists at; the finding's ordinary ``RIGHT`` anchor
    and fix links are unchanged beside it.
    """
    payload = valid_payload()
    payload["items"][1]["anchor"] = dict(DELETED_ANCHOR)
    payload["summary"]["body"] = SUMMARY_BODY.replace(QUESTION_FRAGMENT, DELETED_FRAGMENT)
    return payload


def consider_payload() -> dict[str, Any]:
    """An optional finding with the closing permission sentence."""
    payload = valid_payload()
    finding = payload["items"][0]
    finding["priority"] = "P3"
    finding["action"] = "consider"
    finding["blocking"] = False
    finding["kind"] = "maintainability"
    finding["markdown"] = (
        FINDING_MARKDOWN.replace("[P1] [must-fix]", "[P3] [consider]")
        + f"\n\n{PERMISSION_SENTENCE}"
    )
    finding["trailer"] = (
        f"<!-- finding id=payments/retry-idempotency head={HEAD} priority=P3 "
        "action=consider blocking=false kind=maintainability fix=src/retry-policy.ts:18 -->"
    )
    payload["summary"]["body"] = SUMMARY_BODY.replace("[P1] [must-fix]", "[P3] [consider]")
    return payload


def abbreviation_payload() -> dict[str, Any]:
    """An observation whose abbreviation must not read as a sentence break."""
    payload = valid_payload()
    payload["items"][2]["markdown"] = (
        "The first configuration sentence covers more re-point shapes (e.g. same-shard "
        "moves) than the implementation does. Evidence: `redis.conf:1903`."
    )
    return payload


SUGGESTION_BLOCK = """```suggestion
const key = attempt.idempotencyKey; // **Impact:** and **Change:** here are code, not fields
```"""

SUGGESTION_MARKDOWN = FINDING_MARKDOWN + f"\n\n{SUGGESTION_BLOCK}"


def finding_payload(markdown: str) -> dict[str, Any]:
    """The contract review with its finding's prose replaced; the anchor, trailer, and summary are unchanged."""
    payload = valid_payload()
    payload["items"][0]["markdown"] = markdown
    return payload


def consider_finding_payload(markdown: str) -> dict[str, Any]:
    """The `consider` review with its finding's prose replaced; the title is retagged and the permission sentence appended."""
    payload = consider_payload()
    payload["items"][0]["markdown"] = f"{markdown.replace('[P1] [must-fix]', '[P3] [consider]')}\n\n{PERMISSION_SENTENCE}"
    return payload


def unanchored_finding_payload(markdown: str) -> dict[str, Any]:
    """The `Unanchored findings` review with its body-rendered finding's prose replaced in both places."""
    payload = unanchored_payload()
    payload["items"][0]["markdown"] = markdown
    payload["summary"]["body"] = payload["summary"]["body"].replace(UNANCHORED_FINDING_MARKDOWN, markdown)
    return payload


def reference_payload(
    anchor: dict[str, Any],
    fix: str | None,
    fragment: str,
    repository_url: str | None = REPOSITORY_URL,
) -> dict[str, Any]:
    """A one-finding review whose summary renders `fragment` for an item with `anchor` and `fix`."""
    payload = valid_payload()
    finding = payload["items"][0]
    finding["anchor"] = anchor
    if fix is None:
        del finding["fix"]
        finding["trailer"] = finding["trailer"].replace(" fix=src/retry-policy.ts:18", "")
    else:
        finding["fix"] = fix
        finding["trailer"] = finding["trailer"].replace("fix=src/retry-policy.ts:18", f"fix={fix}")
    del payload["items"][1]
    payload["summary"]["body"] = SUMMARY_BODY.replace(FINDING_FRAGMENT, fragment).replace(QUESTION_ENTRY, "")
    if repository_url is None:
        del payload["summary"]["repository_url"]
    else:
        payload["summary"]["repository_url"] = repository_url
    return payload


def line_anchor(path: str, start: int, end: int | None = None, side: str = "RIGHT") -> dict[str, Any]:
    return {"type": "line", "path": path, "start_line": start, "end_line": start if end is None else end, "side": side}


def render_cases() -> list[tuple[str, dict[str, Any], str | None, str]]:
    """(name, anchor, fix, exact fragment) — every URL-construction rule the contract states."""
    fix = "src/retry-policy.ts:18"
    fix_fragment = f"fix [`src/retry-policy.ts:18`]({BLOB}/src/retry-policy.ts?plain=1#L18)"
    return [
        ("code file, single line, RIGHT, distinct fix", line_anchor("src/payments.ts", 42), fix, FINDING_FRAGMENT),
        (
            "Markdown file line carries ?plain=1",
            line_anchor("README.md", 14),
            None,
            f"anchor [`README.md:14`]({BLOB}/README.md?plain=1#L14)",
        ),
        (
            "range uses L<start>-L<end>",
            line_anchor("src/order.ts", 47, 52),
            None,
            f"anchor [`src/order.ts:47-52`]({BLOB}/src/order.ts?plain=1#L47-L52)",
        ),
        (
            "LEFT anchor stays a code span with a linked fix",
            line_anchor("src/old.ts", 9, side="LEFT"),
            fix,
            f"anchor `src/old.ts:9`; {fix_fragment}",
        ),
        (
            "file anchor links the file and keeps the (file) marker",
            {"type": "file", "path": "src/queue.ts"},
            None,
            QUESTION_FRAGMENT,
        ),
        (
            "file anchor with an explicit RIGHT side links at the head",
            {"type": "file", "path": "src/queue.ts", "side": "RIGHT"},
            None,
            QUESTION_FRAGMENT,
        ),
        (
            "deleted file anchor (LEFT) links at the merge-base",
            dict(DELETED_ANCHOR),
            None,
            DELETED_FRAGMENT,
        ),
        (
            "deleted file anchor keeps its fix linked at the head",
            dict(DELETED_ANCHOR),
            fix,
            f"{DELETED_FRAGMENT}; {fix_fragment}",
        ),
        (
            "range fix uses L<start>-L<end>",
            line_anchor("src/payments.ts", 42),
            "src/retry-policy.ts:18-20",
            f"anchor [`src/payments.ts:42`]({BLOB}/src/payments.ts?plain=1#L42); "
            f"fix [`src/retry-policy.ts:18-20`]({BLOB}/src/retry-policy.ts?plain=1#L18-L20)",
        ),
        (
            "spaces are percent-encoded once",
            line_anchor("docs/my file.md", 3),
            None,
            f"anchor [`docs/my file.md:3`]({BLOB}/docs/my%20file.md?plain=1#L3)",
        ),
        (
            "literal percent is encoded once",
            line_anchor("docs/100%.md", 7),
            None,
            f"anchor [`docs/100%.md:7`]({BLOB}/docs/100%25.md?plain=1#L7)",
        ),
        (
            "parentheses and brackets are encoded",
            line_anchor("src/a(1)[2].ts", 5),
            None,
            f"anchor [`src/a(1)[2].ts:5`]({BLOB}/src/a%281%29%5B2%5D.ts?plain=1#L5)",
        ),
        (
            "path-borne query and fragment are encoded",
            line_anchor("src/a#b?c.ts", 4),
            None,
            f"anchor [`src/a#b?c.ts:4`]({BLOB}/src/a%23b%3Fc.ts?plain=1#L4)",
        ),
    ]


def _mutate(mutation) -> dict[str, Any]:
    payload = valid_payload()
    mutation(payload)
    return payload


def compatibility_payload() -> dict[str, Any]:
    """A compatibility finding uses the same fields and publication path."""
    payload = valid_payload()
    finding = payload["items"][0]
    finding["kind"] = "compatibility"
    finding["trailer"] = finding["trailer"].replace("kind=requirement", "kind=compatibility")
    return payload


def _rewrite_fragment(payload: dict[str, Any], replacement: str) -> None:
    payload["summary"]["body"] = payload["summary"]["body"].replace(FINDING_FRAGMENT, replacement)


def failing_cases() -> list[tuple[str, dict[str, Any], str]]:
    """(name, payload, rule expected in the violation output)."""

    def abbreviate_head(payload):
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace(HEAD, "a1b2c3d")

    def abbreviate_run_head(payload):
        payload["summary"]["trailer"] = payload["summary"]["trailer"].replace(f"head={HEAD}", "head=a1b2c3d")

    def uppercase_merge_base(payload):
        payload["summary"]["trailer"] = payload["summary"]["trailer"].replace(
            MERGE_BASE, MERGE_BASE.upper()
        )

    # The five validator bypasses issue #82 reproduced against the code-span rule.
    def drop_reference_suffix(payload):
        _rewrite_fragment(payload, "")
        payload["summary"]["body"] = payload["summary"]["body"].replace("retries — \n", "retries\n")

    def malformed_links(payload):
        _rewrite_fragment(
            payload,
            f"anchor [src/payments.ts:42]({BLOB}/src/payments.ts); fix [src/retry-policy.ts:18]({BLOB}/src/retry-policy.ts)",
        )

    def disagreeing_anchor(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace("payments.ts:42", "payments.ts:41").replace("#L42", "#L41"))

    def anchors_override_with_malformed_fix(payload):
        payload["summary"]["anchors"] = ["src/payments.ts:42"]
        _rewrite_fragment(payload, FINDING_FRAGMENT.split("; fix ")[0] + "; fix `src/retry-policy.ts`")

    def wrong_repository(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace(f"{REPOSITORY_URL}/blob", "https://github.com/other/repo/blob", 1))

    def wrong_revision(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace(HEAD, OTHER_SHA, 1))

    def wrong_path(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace("/src/payments.ts?plain", "/src/other.ts?plain"))

    def wrong_line_fragment(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace("#L42)", "#L43)"))

    def missing_plain(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace("payments.ts?plain=1#L42", "payments.ts#L42"))

    def branch_in_revision_slot(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace(f"/blob/{HEAD}/src/payments", "/blob/main/src/payments"))

    def merge_base_in_revision_slot(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.replace(f"/blob/{HEAD}/src/payments", f"/blob/{MERGE_BASE}/src/payments"))

    def extra_rendered_entry(payload):
        payload["summary"]["body"] = payload["summary"]["body"].replace(
            "\n## Open questions",
            f"- [P2] [consider] An entry with no item — anchor [`src/extra.ts:1`]({BLOB}/src/extra.ts?plain=1#L1)\n\n## Open questions",
        )

    def coordinate_shaped_anchor_in_prose(payload):
        payload["summary"]["body"] = payload["summary"]["body"].replace(
            "\n## Open questions",
            "The old anchor `src/legacy.ts:7` no longer exists.\n\n## Open questions",
        )

    def bare_code_span_with_repository_url(payload):
        _rewrite_fragment(payload, PLAIN_FINDING_FRAGMENT)

    def linked_left_anchor(payload):
        payload["items"][0]["anchor"]["side"] = "LEFT"

    def fix_rendered_without_item_fix(payload):
        del payload["items"][0]["fix"]
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace(" fix=src/retry-policy.ts:18", "")

    def fix_missing_for_item_with_fix(payload):
        _rewrite_fragment(payload, FINDING_FRAGMENT.split("; fix ")[0])

    def duplicate_fragment(payload):
        payload["summary"]["body"] = payload["summary"]["body"].replace(
            f"— {FINDING_FRAGMENT}", f"— {FINDING_FRAGMENT} ({FINDING_FRAGMENT})"
        )

    def stray_branch_link(payload):
        payload["summary"]["body"] = payload["summary"]["body"].replace(
            "**Coverage:**", f"**Coverage:** See [`AGENTS.md`]({REPOSITORY_URL}/blob/main/AGENTS.md).", 1
        )

    def stray_merge_base_link(payload):
        payload["summary"]["body"] = payload["summary"]["body"].replace(
            "**Coverage:**", f"**Coverage:** See [`AGENTS.md`]({MERGE_BASE_BLOB}/AGENTS.md).", 1
        )

    def deleted_file_linked_at_head(payload):
        payload["items"][1]["anchor"] = dict(DELETED_ANCHOR)
        payload["summary"]["body"] = SUMMARY_BODY.replace(QUESTION_FRAGMENT, DELETED_AT_HEAD_FRAGMENT)

    def deleted_file_as_code_span(payload):
        payload["items"][1]["anchor"] = dict(DELETED_ANCHOR)
        payload["summary"]["body"] = SUMMARY_BODY.replace(QUESTION_FRAGMENT, f"anchor `{DELETED_PATH} (file)`")

    def file_anchor_with_unknown_side(payload):
        payload["items"][1]["anchor"] = {"type": "file", "path": "src/queue.ts", "side": "BOTH"}

    def bad_repository_url(payload):
        payload["summary"]["repository_url"] = "github.com/acme/payments"

    def consider_without_permission(payload):
        finding = payload["items"][0]
        finding["priority"] = "P3"
        finding["action"] = "consider"
        finding["blocking"] = False
        finding["markdown"] = FINDING_MARKDOWN.replace("[P1] [must-fix]", "[P3] [consider]")
        finding["trailer"] = (
            f"<!-- finding id=payments/retry-idempotency head={HEAD} priority=P3 "
            "action=consider blocking=false kind=requirement fix=src/retry-policy.ts:18 -->"
        )

    def consider_permission_not_last(payload):
        payload_finding = consider_payload()["items"][0]
        payload_finding["markdown"] = (
            payload_finding["markdown"].replace(f"\n\n{PERMISSION_SENTENCE}", "")
            + f"\n\n{PERMISSION_SENTENCE}\n\n**Impact:** trailing text after the permission sentence."
        )
        payload["items"][0] = payload_finding
        payload["summary"]["body"] = SUMMARY_BODY.replace("[P1] [must-fix]", "[P3] [consider]")

    def p0_consider(payload):
        finding = payload["items"][0]
        finding["priority"] = "P0"
        finding["action"] = "consider"
        finding["blocking"] = False
        finding["markdown"] = FINDING_MARKDOWN.replace("[P1] [must-fix]", "[P0] [consider]") + f"\n\n{PERMISSION_SENTENCE}"
        finding["trailer"] = (
            f"<!-- finding id=payments/retry-idempotency head={HEAD} priority=P0 "
            "action=consider blocking=false kind=requirement fix=src/retry-policy.ts:18 -->"
        )

    def p3_must_fix(payload):
        finding = payload["items"][0]
        finding["priority"] = "P3"
        finding["markdown"] = FINDING_MARKDOWN.replace("[P1]", "[P3]")
        finding["trailer"] = finding["trailer"].replace("priority=P1", "priority=P3")
        payload["summary"]["body"] = SUMMARY_BODY.replace("[P1]", "[P3]")

    def must_fix_not_blocking(payload):
        payload["items"][0]["blocking"] = False
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace("blocking=true", "blocking=false")

    def consider_blocking(payload):
        finding = consider_payload()["items"][0]
        finding["blocking"] = True
        finding["trailer"] = finding["trailer"].replace("blocking=false", "blocking=true")
        payload["items"][0] = finding
        payload["summary"]["body"] = SUMMARY_BODY.replace("[P1] [must-fix]", "[P3] [consider]")

    def question_with_priority(payload):
        payload["items"][1]["priority"] = "P2"

    def question_requests_code(payload):
        payload["items"][1]["markdown"] = QUESTION_MARKDOWN + "\n\n**Change:** Reorder the queue."

    def question_without_framing(payload):
        payload["items"][1]["markdown"] = QUESTION_MARKDOWN.replace(
            "**Change no code for this.** ", ""
        )

    def four_observations(payload):
        payload["items"].extend(
            {"type": "observation", "markdown": OBSERVATION_MARKDOWN} for _ in range(3)
        )

    def observation_with_should(payload):
        payload["items"][2]["markdown"] = (
            "The configuration should cover same-shard re-points. Evidence: `redis.conf:1903`."
        )

    def observation_two_sentences(payload):
        payload["items"][2]["markdown"] = (
            "The configuration covers same-shard re-points. The implementation narrows it. "
            "Evidence: `redis.conf:1903`."
        )

    def observation_without_evidence(payload):
        payload["items"][2]["markdown"] = "The configuration covers same-shard re-points."

    def unknown_trailer_key(payload):
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace(
            "kind=requirement", "kind=requirement confidence=high"
        )

    def missing_trailer_key(payload):
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace("kind=requirement ", "")

    def wrong_workflow(payload):
        payload["summary"]["trailer"] = payload["summary"]["trailer"].replace(
            f"workflow={WORKFLOW}", "workflow=v5b-19"
        )

    def older_context_trailer(payload):
        for key in ("trailer", "body"):
            payload["summary"][key] = payload["summary"][key].replace(
                f"packet_context={CONTEXT} supplied_inputs=no", f"context={CONTEXT}")

    def malformed_packet_context(payload):
        for key in ("trailer", "body"):
            payload["summary"][key] = payload["summary"][key].replace(f"packet_context={CONTEXT}", "packet_context=abc123")

    def malformed_supplied_inputs(payload):
        for key in ("trailer", "body"):
            payload["summary"][key] = payload["summary"][key].replace("supplied_inputs=no", "supplied_inputs=maybe")

    def malformed_trailer(payload):
        payload["items"][0]["trailer"] = "<!-- finding id payments/retry-idempotency -->"

    def line_anchor_without_side(payload):
        del payload["items"][0]["anchor"]["side"]

    def reversed_anchor_range(payload):
        payload["items"][0]["anchor"]["start_line"] = 44

    def file_anchor_with_extra_field(payload):
        payload["items"][1]["anchor"] = {"type": "file", "path": "src/queue.ts", "start_line": 1}

    def equal_fix_range(payload):
        payload["items"][0]["fix"] = "src/retry-policy.ts:18-18"
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace(
            "fix=src/retry-policy.ts:18", "fix=src/retry-policy.ts:18-18"
        )

    def trailer_disagreement(payload):
        payload["items"][0]["trailer"] = payload["items"][0]["trailer"].replace("priority=P1", "priority=P2")

    title = FINDING_MARKDOWN.split("\n\n", 1)[0]
    prose_cases = [
        ("finding with only a title", finding_payload(title), "finding-prose"),
        ("finding with only code", finding_payload(title + "\n\n" + SUGGESTION_BLOCK), "finding-prose"),
        ("consider with only permission", consider_finding_payload(title), "finding-prose"),
        ("unanchored finding with only a title", unanchored_finding_payload(UNANCHORED_FINDING_MARKDOWN.split("\n\n", 1)[0]), "finding-prose"),
    ]

    percent_anchor = line_anchor("docs/100%.md", 7)
    injection_path = "src/a](https://evil.example)b.ts"

    return [
        ("abbreviated finding head", _mutate(abbreviate_head), "trailer-sha"),
        ("abbreviated run head", _mutate(abbreviate_run_head), "trailer-sha"),
        ("uppercase merge-base", _mutate(uppercase_merge_base), "trailer-sha"),
        ("bypass 1: summary drops the anchor and fix suffix", _mutate(drop_reference_suffix), SUMMARY_REFERENCE),
        ("bypass 2: summary renders malformed links", _mutate(malformed_links), SUMMARY_REFERENCE),
        ("bypass 3: summary anchor disagrees with the item", _mutate(disagreeing_anchor), SUMMARY_REFERENCE),
        ("bypass 4: summary.anchors override hides a malformed fix", _mutate(anchors_override_with_malformed_fix), SUMMARY_REFERENCE),
        ("bypass 4: summary.anchors is no longer accepted", _mutate(anchors_override_with_malformed_fix), "schema"),
        ("bypass 5: wrong repository", _mutate(wrong_repository), SUMMARY_REFERENCE),
        ("bypass 5: wrong revision", _mutate(wrong_revision), SUMMARY_REFERENCE),
        ("bypass 5: wrong path", _mutate(wrong_path), SUMMARY_REFERENCE),
        ("bypass 5: wrong line fragment", _mutate(wrong_line_fragment), SUMMARY_REFERENCE),
        ("missing ?plain=1", _mutate(missing_plain), SUMMARY_REFERENCE),
        ("branch name in the revision slot", _mutate(branch_in_revision_slot), SUMMARY_REFERENCE),
        ("merge-base SHA in the revision slot", _mutate(merge_base_in_revision_slot), SUMMARY_REFERENCE),
        (
            "double encoding",
            reference_payload(percent_anchor, None, f"anchor [`docs/100%.md:7`]({BLOB}/docs/100%2525.md?plain=1#L7)"),
            SUMMARY_REFERENCE,
        ),
        (
            "Markdown-link injection through a path",
            reference_payload(
                line_anchor(injection_path, 5),
                None,
                f"anchor [`{injection_path}:5`]({BLOB}/{injection_path}?plain=1#L5)",
            ),
            SUMMARY_REFERENCE,
        ),
        ("extra rendered entry with no item", _mutate(extra_rendered_entry), SUMMARY_REFERENCE),
        ("coordinate-shaped anchor reference in prose", _mutate(coordinate_shaped_anchor_in_prose), SUMMARY_REFERENCE),
        ("bare code span for a RIGHT anchor with repository_url", _mutate(bare_code_span_with_repository_url), SUMMARY_REFERENCE),
        ("linked LEFT anchor", _mutate(linked_left_anchor), SUMMARY_REFERENCE),
        ("fix rendered for an item without one", _mutate(fix_rendered_without_item_fix), SUMMARY_REFERENCE),
        ("fix missing for an item with one", _mutate(fix_missing_for_item_with_fix), SUMMARY_REFERENCE),
        ("fragment rendered twice", _mutate(duplicate_fragment), SUMMARY_REFERENCE),
        ("stray branch link elsewhere in the body", _mutate(stray_branch_link), SUMMARY_REFERENCE),
        ("stray merge-base link elsewhere in the body", _mutate(stray_merge_base_link), SUMMARY_REFERENCE),
        ("deleted file anchor linked at the head", _mutate(deleted_file_linked_at_head), SUMMARY_REFERENCE),
        ("deleted file anchor as a bare code span with repository_url", _mutate(deleted_file_as_code_span), SUMMARY_REFERENCE),
        ("repository_url is not a web URL", _mutate(bad_repository_url), "schema"),
        ("consider without permission sentence", _mutate(consider_without_permission), "field-order"),
        ("permission sentence not last", _mutate(consider_permission_not_last), "field-order"),
        ("P0 marked consider", _mutate(p0_consider), "priority-action"),
        ("P3 marked must-fix", _mutate(p3_must_fix), "priority-action"),
        ("must-fix not blocking", _mutate(must_fix_not_blocking), "priority-action"),
        ("consider blocking", _mutate(consider_blocking), "priority-action"),
        ("question with priority", _mutate(question_with_priority), "question-form"),
        ("question requesting code", _mutate(question_requests_code), "question-form"),
        ("question without framing", _mutate(question_without_framing), "question-form"),
        ("four observations", _mutate(four_observations), "observation-cap"),
        ("observation using should", _mutate(observation_with_should), "observation-form"),
        ("observation with two sentences", _mutate(observation_two_sentences), "observation-form"),
        ("observation without evidence", _mutate(observation_without_evidence), "observation-form"),
        ("unknown trailer key", _mutate(unknown_trailer_key), "trailer-grammar"),
        ("missing trailer key", _mutate(missing_trailer_key), "trailer-grammar"),
        ("wrong workflow", _mutate(wrong_workflow), "trailer-grammar"),
        ("older context= run trailer without packet identity", _mutate(older_context_trailer), "trailer-grammar"),
        ("malformed packet_context", _mutate(malformed_packet_context), "trailer-grammar"),
        ("malformed supplied_inputs", _mutate(malformed_supplied_inputs), "trailer-grammar"),
        ("malformed trailer", _mutate(malformed_trailer), "trailer-grammar"),
        ("line anchor without side", _mutate(line_anchor_without_side), "anchor-shape"),
        ("reversed anchor range", _mutate(reversed_anchor_range), "anchor-shape"),
        ("file anchor with extra field", _mutate(file_anchor_with_extra_field), "anchor-shape"),
        ("file anchor with a side outside LEFT/RIGHT", _mutate(file_anchor_with_unknown_side), "anchor-shape"),
        ("equal fix range", _mutate(equal_fix_range), "fix-coordinate"),
        ("trailer priority disagreement", _mutate(trailer_disagreement), "trailer-agreement"),
        ("payload is not an object", [], "schema"),
        *prose_cases,
    ]


EMIT_BATCH_CASES = 15


def emit_batch_cases() -> list[str]:
    """Failures from the ``--emit-batch`` cases: the projection, the CLI on a valid payload, the CLI on an invalid
    one, a compatibility finding, and the CLI on issue #134's reproduction, whose two missing fields are refused before any batch prints."""
    failures: list[str] = []
    payload = valid_payload()
    finding, question = payload["items"][0], payload["items"][1]
    batch = emit_batch(payload)
    want = {
        "commit_id": HEAD,
        "event": "COMMENT",
        "body": SUMMARY_BODY,
        "comments": [
            {
                "path": "src/payments.ts",
                "line": 42,
                "side": "RIGHT",
                "body": f"{FINDING_MARKDOWN}\n\n{finding['trailer']}",
            }
        ],
    }
    if batch != want:
        failures.append(f"emit-batch on the contract example: got {batch!r}, want {want!r}")
    if question["anchor"]["type"] != "file" or any(c["path"] == question["anchor"]["path"] for c in batch["comments"]):
        failures.append("emit-batch: the file-anchored question must produce no comment")
    if validate(payload):
        failures.append("emit-batch: the contract example must still validate after projection")
    finding["anchor"] = line_anchor("src/payments.ts", 40, 42)
    del finding["fix"]
    finding["trailer"] = finding["trailer"].replace(" fix=src/retry-policy.ts:18", "")
    ranged = emit_batch(payload)["comments"]
    want_ranged = {
        "path": "src/payments.ts",
        "line": 42,
        "side": "RIGHT",
        "start_line": 40,
        "start_side": "RIGHT",
        "body": f"{FINDING_MARKDOWN}\n\n{finding['trailer']}",
    }
    if ranged != [want_ranged]:
        failures.append(f"emit-batch multi-line anchor: got {ranged!r}, want {[want_ranged]!r}")

    command = [sys.executable, str(SCRIPTS / "render_review.py"), "--emit-batch"]
    valid = subprocess.run(command, input=json.dumps(valid_payload()), capture_output=True, text=True, encoding="utf-8")
    try:
        printed = json.loads(valid.stdout)
    except ValueError:
        printed = None
    if valid.returncode != 0 or printed != want or valid.stderr:
        failures.append(f"--emit-batch on the contract example: exit {valid.returncode}, stdout {valid.stdout!r}, stderr {valid.stderr!r}")

    compatibility = compatibility_payload()
    emitted = subprocess.run(command, input=json.dumps(compatibility), capture_output=True, text=True, encoding="utf-8")
    try:
        printed = json.loads(emitted.stdout)
    except ValueError:
        printed = None
    expected = dict(want)
    expected["comments"] = [dict(want["comments"][0])]
    expected["comments"][0]["body"] = f"{FINDING_MARKDOWN}\n\n{compatibility['items'][0]['trailer']}"
    if emitted.returncode != 0 or printed != expected or emitted.stderr:
        failures.append(f"--emit-batch on a compatibility finding: exit {emitted.returncode}, stdout {emitted.stdout!r}, stderr {emitted.stderr!r}")

    invalid_payload = _mutate(lambda p: p["items"][2].__setitem__("markdown", OBSERVATION_MARKDOWN.replace("covers", "should cover", 1)))
    violations = validate(invalid_payload)
    if len(violations) != 1:
        failures.append(f"--emit-batch fixture: expected exactly one violation, got: {'; '.join(violations)}")
    invalid = subprocess.run(command, input=json.dumps(invalid_payload), capture_output=True, text=True, encoding="utf-8")
    if invalid.returncode != 1 or invalid.stdout != "".join(f"{line}\n" for line in violations):
        failures.append(f"--emit-batch on one violation: exit {invalid.returncode}, stdout {invalid.stdout!r}")
    # The status is a model judgment; these cases exercise only transport grammar.
    for status, event, expected_rule in [
        ("Changes Requested (advisory)", "REQUEST_CHANGES", None),
        ("Approved (advisory)", "APPROVE", None),
        ("Changes Requested (advisory)", "APPROVE", "event-status"),
        ("Approved (advisory)", "REQUEST_CHANGES", "event-status"),
        ("Incomplete", "APPROVE", "event-status"),
        ("Needs Information", "REQUEST_CHANGES", "event-status"),
        ("Approved", "APPROVE", "status-line"),
        ("Incomplete (advisory)", "APPROVE", "status-line"),
        ("Unknown", "APPROVE", "status-line"),
        ("Unknown", "COMMENT", None),
    ]:
        sample = valid_payload()
        sample["summary"]["body"] = sample["summary"]["body"].replace(
            "Changes Requested (advisory)", status, 1
        )
        before = copy.deepcopy(sample)
        result = subprocess.run(
            command + ["--event", event], input=json.dumps(sample),
            capture_output=True, text=True, encoding="utf-8",
        )
        if expected_rule:
            if result.returncode != 1 or f": {expected_rule}: " not in result.stdout or '"commit_id"' in result.stdout:
                failures.append(f"gating {status}/{event}: expected {expected_rule}, got {result.returncode}: {result.stdout!r}")
            continue
        expected = dict(want)
        expected["event"] = event
        expected["body"] = sample["summary"]["body"]
        if event != "COMMENT":
            expected["body"] = expected["body"].replace(" (advisory)**", "**", 1)
        try:
            printed = json.loads(result.stdout)
        except ValueError:
            printed = None
        if result.returncode != 0 or printed != expected or result.stderr:
            failures.append(f"gating {status}/{event}: unexpected batch {result.returncode}: {result.stdout!r}")
        direct = emit_batch(sample, event)
        if sample != before or direct != expected:
            failures.append(f"gating {status}/{event}: input changed or projection disagrees")
        edited = copy.deepcopy(sample)
        edited["summary"]["body"] = direct["body"]
        if validate(edited):
            failures.append(f"gating {status}/{event}: emitted body does not validate")
    return failures


# Checks ``main`` runs outside the ``passing``, ``failing_cases``, and emit-batch lists: the two
# code-span renders without ``repository_url``, the fragments of the contract example and of the
# deleted-file review, the fragment and ``validate`` with an abbreviated merge-base, and the bare
# code-span hint.
AD_HOC_CASES = 7


def main() -> int:
    failures: list[str] = []
    run = {"head": HEAD, "merge_base": MERGE_BASE, "repository_url": REPOSITORY_URL}
    plain_run = {"head": HEAD, "merge_base": MERGE_BASE, "repository_url": None}
    passing: list[tuple[str, dict[str, Any]]] = [
        ("contract example review", valid_payload()),
        ("compatibility finding", compatibility_payload()),
        ("code-span fallback without repository_url", plain_payload()),
        ("consider finding", consider_payload()),
        ("observation with abbreviation", abbreviation_payload()),
        ("file-anchored finding laid out in Unanchored findings", unanchored_payload()),
        ("deleted file anchor at the merge-base beside an ordinary RIGHT link", deleted_file_payload()),
        ("finding without the optional source", finding_payload(FINDING_MARKDOWN.replace(" Issue #123, acceptance criterion 2.", ""))),
        ("suggestion block quoting field labels", finding_payload(SUGGESTION_MARKDOWN)),
        ("prose quoting a field label in a code span", finding_payload(FINDING_MARKDOWN + " Keep the `**Impact:**` label.")),
        ("consider finding with a suggestion block before the permission sentence", consider_finding_payload(SUGGESTION_MARKDOWN)),
    ]
    for name, anchor, fix, fragment in render_cases():
        item: dict[str, Any] = {"type": "finding", "anchor": anchor}
        if fix is not None:
            item["fix"] = fix
        rendered = render_reference(item, run)
        if rendered != fragment:
            failures.append(f"render {name}: got {rendered!r}, want {fragment!r}")
        passing.append((f"render {name}", reference_payload(anchor, fix, fragment)))
    plain_left = render_reference({"type": "finding", "anchor": line_anchor("src/old.ts", 9, side="LEFT")}, plain_run)
    if plain_left != "anchor `src/old.ts:9`":
        failures.append(f"render without repository_url: got {plain_left!r}")
    plain_deleted = render_reference({"type": "finding", "anchor": dict(DELETED_ANCHOR)}, plain_run)
    if plain_deleted != f"anchor `{DELETED_PATH} (file)`":
        failures.append(f"render deleted file anchor without repository_url: got {plain_deleted!r}")
    def fragments(payload: dict[str, Any]) -> list[str | None]:
        identity = run_identity(payload["summary"], run_trailer_fields(payload["summary"]))
        return [render_reference(item, identity) for _index, item in referenced_items(payload["items"])]

    if fragments(valid_payload()) != [FINDING_FRAGMENT, QUESTION_FRAGMENT]:
        failures.append(f"fragments of the contract example: got {fragments(valid_payload())!r}")
    if fragments(deleted_file_payload()) != [FINDING_FRAGMENT, DELETED_FRAGMENT]:
        failures.append(f"fragments of the deleted-file review: got {fragments(deleted_file_payload())!r}")
    no_merge_base = deleted_file_payload()
    no_merge_base["summary"]["trailer"] = no_merge_base["summary"]["trailer"].replace(MERGE_BASE, "d4e5f60")
    no_merge_base["summary"]["body"] = no_merge_base["summary"]["body"].replace(MERGE_BASE, "d4e5f60")
    if fragments(no_merge_base) != [FINDING_FRAGMENT, None]:
        failures.append(f"fragments with an abbreviated merge-base: got {fragments(no_merge_base)!r}")
    if "trailer-sha" not in {line.split(": ", 2)[1] for line in validate(no_merge_base)}:
        failures.append("validate with an abbreviated merge-base: expected a `trailer-sha` violation")
    for name, payload in passing:
        lines = validate(payload)
        if lines:
            failures.append(f"{name}: expected no violations, got: {'; '.join(lines)}")
    for name, payload, rule in failing_cases():
        lines = validate(payload)
        if not lines:
            failures.append(f"{name}: expected a `{rule}` violation, got none")
        elif rule not in {line.split(": ", 2)[1] for line in lines}:
            failures.append(f"{name}: expected a `{rule}` violation, got: {'; '.join(lines)}")
    bare = validate(_mutate(lambda p: _rewrite_fragment(p, PLAIN_FINDING_FRAGMENT)))
    if not any("bare code-span form" in line for line in bare):
        failures.append(f"bare code span: expected the rendering hint, got: {'; '.join(bare)}")
    failures.extend(emit_batch_cases())
    for failure in failures:
        print(failure)
    if failures:
        print(f"render_review: {len(failures)} payload case(s) failed")
        return 1
    print(f"render_review: payload tests passed ({len(passing) + len(failing_cases()) + AD_HOC_CASES + EMIT_BATCH_CASES} cases, emit-batch included)")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
