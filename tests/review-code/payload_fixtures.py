"""Expected review payloads shared by composition and publication tests."""
from __future__ import annotations

from typing import Any

from render_review import WORKFLOW
from review_fixtures import (
    BASE as BASE_SHA, BLOB, CONTEXT, FINDING_FRAGMENT, HEAD, MERGE_BASE, QUESTION_FRAGMENT, REPO as REPOSITORY_URL,
)

RUN_TRAILER = (
    f"<!-- review-run head={HEAD} base-ref=main base-sha={BASE_SHA} "
    f"merge-base={MERGE_BASE} workflow={WORKFLOW} packet_context={CONTEXT} "
    "supplied_inputs=no execution=auto issues=acme/payments#123 files=complete verification=complete coverage=complete -->"
)


QUESTION_ENTRY = f"## Open questions\n\n- [Question] Must retries preserve request order? — {QUESTION_FRAGMENT}\n\n"

SUMMARY_BODY = f"""**Changes Requested (advisory)** — 1 must-fix finding, 1 open question.

**Intent:** Add retries for charge submission without changing payment semantics.

**Issue fit:** Partial — retry availability is implemented, but acceptance criterion 2's idempotency guarantee remains open.

**Coverage:** Complete merge-base diff reviewed; payment callers inspected; focused `retry-policy` test run once at the head: pass.

**Reviewed:** `a1b2c3d` against merge-base `d4e5f6a`.

## Findings

- [P1] [must-fix] Preserve the idempotency key across retries — {FINDING_FRAGMENT}

{QUESTION_ENTRY}{RUN_TRAILER}
"""

FINDING_MARKDOWN = """**[P1] [must-fix] Preserve the idempotency key across retries**

The server commits a charge but its response times out and the client retries. The retry uses a new idempotency key and can submit a second charge. In `src/retry-policy.ts`, reuse one idempotency key across every attempt for the same logical charge. Issue #123, acceptance criterion 2."""

QUESTION_MARKDOWN = """**[Question] Must retries preserve request order?**

**Evidence:** The new queue retries at the tail, while existing callers consume it
as FIFO. The issue, tests, and history do not establish whether reordering is allowed.

**Why it matters:** The answer determines whether this is a merge-blocking regression.

**Change no code for this.** Confirm whether retry order is part of the contract;
the maintainer answer settles whether the candidate should re-open as a finding."""

OBSERVATION_MARKDOWN = (
    "The first configuration sentence covers same-shard re-points more broadly than "
    "the implementation does. Evidence: `redis.conf:1903`, `src/replication.c:2701`."
)


def valid_payload() -> dict[str, Any]:
    """The rendering reference's own example review, in payload form."""
    return {
        "summary": {"body": SUMMARY_BODY, "trailer": RUN_TRAILER, "repository_url": REPOSITORY_URL},
        "items": [
            {
                "type": "finding",
                "id": "payments/retry-idempotency",
                "markdown": FINDING_MARKDOWN,
                "trailer": (
                    f"<!-- finding id=payments/retry-idempotency head={HEAD} priority=P1 "
                    "action=must-fix blocking=true kind=requirement fix=src/retry-policy.ts:18 -->"
                ),
                "priority": "P1",
                "action": "must-fix",
                "blocking": True,
                "kind": "requirement",
                "anchor": {
                    "type": "line",
                    "path": "src/payments.ts",
                    "start_line": 42,
                    "end_line": 42,
                    "side": "RIGHT",
                },
                "fix": "src/retry-policy.ts:18",
            },
            {
                "type": "question",
                "id": "queue/retry-order",
                "markdown": QUESTION_MARKDOWN,
                "trailer": f"<!-- question id=queue/retry-order head={HEAD} action=question -->",
                "anchor": {"type": "file", "path": "src/queue.ts"},
            },
            {"type": "observation", "markdown": OBSERVATION_MARKDOWN},
        ],
    }


UNANCHORED_FRAGMENT = f"anchor [`scripts/__pycache__/validate_review.cpython-314.pyc`]({BLOB}/scripts/__pycache__/validate_review.cpython-314.pyc) (file)"

UNANCHORED_FINDING_MARKDOWN = """**[P2] [must-fix] Remove the committed bytecode cache**

The change is merged: the diff adds a CPython bytecode cache as a tracked file, and nothing ignores it. The file anchor is lost on GitHub's batch endpoint, so this finding lives in the body. Every self-test run rewrites the file and dirties the working tree. Delete the file and ignore `__pycache__/`."""


def unanchored_payload() -> dict[str, Any]:
    """A file-anchored finding placed in `Unanchored findings` instead of `Findings`.

    GitHub's review batch cannot carry a file subject, so this is the layout
    every file-anchored finding produces there. Its complete prose uses the
    word ``anchor``, which must not count as a rendered entry.
    """
    payload = valid_payload()
    finding = payload["items"][0]
    finding["id"] = "scripts/committed-pycache"
    finding["markdown"] = UNANCHORED_FINDING_MARKDOWN
    finding["trailer"] = (
        f"<!-- finding id=scripts/committed-pycache head={HEAD} priority=P2 "
        "action=must-fix blocking=true kind=maintainability -->"
    )
    finding["priority"] = "P2"
    finding["kind"] = "maintainability"
    finding["anchor"] = {"type": "file", "path": "scripts/__pycache__/validate_review.cpython-314.pyc"}
    del finding["fix"]
    del payload["items"][1]
    payload["summary"]["body"] = f"""**Changes Requested (advisory)** — 1 must-fix finding.

**Intent:** Render summary coordinates as commit-pinned links.

**Issue fit:** Met; the one blocker is a committed bytecode cache, not the feature.

**Coverage:** Complete merge-base diff reviewed, the committed cache included.

**Reviewed:** `a1b2c3d` against merge-base `d4e5f6a`.

## Unanchored findings

GitHub's review batch cannot carry a file subject, so this finding's complete prose is here.

- [P2] [must-fix] Remove the committed bytecode cache — {UNANCHORED_FRAGMENT}

{UNANCHORED_FINDING_MARKDOWN}

{RUN_TRAILER}
"""
    return payload
