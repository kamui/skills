"""Review inputs shared by composition, finalization and command-chain tests."""
from __future__ import annotations

HEAD = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
BASE = "b2c3d4e5f60718293a4b5c6d7e8f90123456789a"
MERGE_BASE = "d4e5f60718293a4b5c6d7e8f90123456789abcde"
PRIOR = "0123456789abcdef0123456789abcdef01234567"
CONTEXT = "91d34a2f4c869867167f0b31da7c207f4528e12e3d1ef4f107a5eabb4c18718e"
REPO = "https://github.com/acme/payments"
BLOB = f"{REPO}/blob/{HEAD}"
FINDING_FRAGMENT = (
    f"anchor [`src/payments.ts:42`]({BLOB}/src/payments.ts?plain=1#L42); "
    f"fix [`src/retry-policy.ts:18`]({BLOB}/src/retry-policy.ts?plain=1#L18)"
)
QUESTION_FRAGMENT = f"anchor [`src/queue.ts`]({BLOB}/src/queue.ts) (file)"


def base_composition() -> dict:
    """The output contract's example review as a composition input."""
    return {
        "run": {
            "head": HEAD, "base_ref": "main", "base_sha": BASE, "merge_base": MERGE_BASE, "packet_context": CONTEXT,
            "supplied_inputs": "no", "issues": ["acme/payments#123"], "files": "complete", "verification": "complete", "coverage": "complete", "repository_url": REPO, "merged": False,
        },
        "summary": {
            "status": "Changes Requested",
            "intent": "Add retries for charge submission without changing payment semantics.",
            "issue_fit": "Partial — retry availability is implemented, but acceptance criterion 2's idempotency guarantee remains open.",
            "coverage": "Complete merge-base diff reviewed; payment callers inspected; focused `retry-policy` test run once at the head: pass.",
        },
        "findings": [
            {
                "id": "payments/retry-idempotency", "title": "Preserve the idempotency key across retries",
                "priority": "P1", "action": "must-fix", "kind": "requirement",
                "likelihood": "normal", "requirement_source": "issue",
                "trigger": "The server commits a charge but its response times out and the\nclient retries.",
                "impact": "The retry uses a new idempotency key and can submit a second charge.",
                "change": "In `src/retry-policy.ts`, reuse one idempotency key across every attempt\nfor the same logical charge.",
                "source": "Issue #123, acceptance criterion 2.",
                "anchor": {"type": "line", "path": "src/payments.ts", "start_line": 42, "end_line": 42, "side": "RIGHT"},
                "fix": {"path": "src/retry-policy.ts", "start_line": 18},
            }
        ],
        "questions": [
            {
                "id": "queue/retry-order", "title": "Must retries preserve request order?",
                "evidence": "The new queue retries at the tail, while existing callers consume it\nas FIFO. The issue, tests, and history do not establish whether reordering is allowed.",
                "why_it_matters": "The answer determines whether this is a merge-blocking regression.",
                "answer": "Confirm whether retry order is part of the contract;\nthe maintainer answer settles whether the candidate should re-open as a finding.",
                "anchor": {"type": "file", "path": "src/queue.ts", "side": "RIGHT"},
            }
        ],
        "observations": [
            {
                "fact": "The first configuration sentence covers same-shard re-points more broadly than the implementation does.",
                "evidence": "`redis.conf:1903`, `src/replication.c:2701`.",
            }
        ],
    }


def finding(**overrides) -> dict:
    value = base_composition()["findings"][0]
    value.update(overrides)
    if value["kind"] != "requirement":
        del value["requirement_source"]
    return value


def consider(**overrides) -> dict:
    value = finding(id="payments/retry-naming", title="Name the retry budget constant", priority="P3", action="consider",
                    kind="maintainability", change="Name the budget constant in `src/payments.ts` after the policy it bounds.",
                    anchor={"type": "line", "path": "src/payments.ts", "start_line": 50, "end_line": 50, "side": "RIGHT"})
    del value["fix"]
    value.update(overrides)
    return value


def candidate_task(identity: str = "payments/retry-idempotency", trigger: str = "must-fix", ruling: str = "demonstrated") -> dict:
    return {"id": identity, "type": "candidate", "trigger": trigger, "ruling": ruling,
            "evidence": "`node probe.js` at the head sent two charges."}


def premise_task(identity: str = "premise-1", ruling: str = "holds") -> dict:
    return {"id": identity, "type": "safety-premise", "area": "data-integrity",
            "premise": "The charge lookup always succeeds before `submitCharge()` records the charge.",
            "evidence": "src/charges.ts:31", "ruling": ruling}


def pending_work(identity: str, settled_by: str) -> dict:
    """An unfinished required verification item; its claim reads as the published review states it."""
    return {"id": identity, "claim": f"Nothing has settled `{identity}`.", "settled_by": settled_by}


def verification(tasks: list, outstanding: list | None = None) -> dict:
    return {"tasks": tasks, "outstanding": outstanding or []}


def gate_composition() -> dict:
    """The contract example as a committed local range with the private record's accounting."""
    value = base_composition()
    value["run"].pop("repository_url")
    value["run"].pop("packet_context")
    value["run"].update(target_kind="range", target="main..HEAD", change_description="Keep the key", specs=["spec/retries"],
                        supplied_inputs="yes")
    value["record"] = {
        "repository": "/repo",
        "paths": {"private_dir": "/tmp/x", "store": f"/tmp/x/review-context-{HEAD}.json", "composition": "/tmp/x/composition.json",
                  "skill_root": "/skills/review-code", "evidence_packet": "/tmp/x/evidence.md"},
        "requirements": [{"source": "issue-123/acceptance-criterion-2", "class": "acceptance", "disposition": "partial",
                          "evidence": "src/payments.ts:42 creates a key per attempt"}],
        "files": [{"path": "src/payments.ts", "state": "reviewed"}, {"path": "src/retry-policy.ts", "state": "reviewed"},
                  {"path": "src/queue.ts", "state": "reviewed"}, {"path": "docs/notes.md", "state": "ignored", "reason": "generated"}],
        "check_evidence": [
            {"check": "python3 scripts/test_retry.py", "head": HEAD, "outcome": "accepted", "reason": "same command, clean tree, output read"},
            {"check": "python3 scripts/test_queue.py", "head": PRIOR, "outcome": "historical", "reason": "the delta reaches none of its inputs"},
            {"check": "python3 scripts/test_payments.py", "head": HEAD, "outcome": "reviewer-executed", "reason": "the fixture changed since the supplied run"},
        ],
        "verification": verification([candidate_task()]),
    }
    return value
