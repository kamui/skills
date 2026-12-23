<!--
Derived from the OpenAI Codex review rubric:
https://github.com/openai/codex/blob/81de4f251cfdaf32ecb85e2160ebfc11a562d44b/codex-rs/prompts/templates/review/rubric.md

Copyright 2025 OpenAI
SPDX-License-Identifier: Apache-2.0

Modified for issue-linked, tool-using change review; candidate
falsification; complete-diff coverage; and dual-use published comments.
See ../THIRD_PARTY_NOTICES.md and ../licenses/Apache-2.0.txt.
-->

# Review rubric

Specific user instructions and applicable base-branch repository rules override these defaults. Intent establishes the desired outcome; evidence establishes whether the change delivers it.

## Admission

Report every distinct defect with an established trigger, a consequence for someone who runs, calls, or maintains the code, grounded intent, and a proportionate remedy. A rare trigger or a small consequence lowers priority and action; it does not drop the finding. Verify citations and the actual repair site. Drop contradicted candidates without recording the investigation history.

State the consequence, not only what the code now does: who gets which wrong result, or what now costs more time or memory. Failures that reach different users or inputs are different defects, even when one fix covers them; give each its own finding, or its own trigger and impact within one. Claim only the trigger and consequence you established.

A code defect belongs to this change when the change introduces, worsens, or exposes it. A defect that predates the change is also a finding when it sits in code the change touches or in a place that must follow the rule it sets: say that it predates the change. Any other older defect is outside it. Compare base and head guarantees, including guarantees removed from unchanged callers. An explicit requirement makes its outcome this change's responsibility even when the omission predates the diff. Agent-facing instructions can be defective when their contradiction has a concrete execution or reader consequence.

Preferences, speculative harm, and tool-enforced trivia do not qualify. An actual defect remains one even if another tool should catch it. Intent can justify a deliberate change, subject to released compatibility. Approval settles only what it addressed; deferred decisions follow `targets.md`'s Recorded deferrals.

## Requirements ledger

Derive checkable outcomes from supplied issues/specs and then the PR title/body or real commit messages, before inspecting compliance. Include acceptance criteria, invariants, non-goals, and concrete preservation or performance promises. Implementation is evidence, never the source of its own requirements. With no intent source, the ledger is empty.

Each row records the outcome, source coordinate, class (`acceptance requirement` or `supporting assertion`), disposition (`met`, `partial`, or `not-verifiable`), and decisive evidence. Use stable coordinates such as `issue-123/acceptance-criterion-2`, `spec-<identity>/<section>`, `pr-title`, `pr-body/"<quoted phrase>"`, or `commit-<sha7>/"<quoted phrase>"`.

Judge outcomes, allowing any implementation that satisfies them. An unmet acceptance requirement can be a `kind=requirement` finding. A contradicted supporting assertion needs an independently qualifying defect. Read supplied measurements before judging them; an unsettled explicit performance threshold is a question, while an unverified adjective is not.

When conformance to a versioned artifact is required, derive obligations from that pinned artifact or its version delta. Record each required public addition, removal, rename, or signature/field change at `artifact-<identity>@<version or range>/<path>:<name>`. Honor documented exceptions. Check the consuming definitions and exports, including aliases and conditional implementations; search misses alone do not prove omissions. A demonstrated mismatch is `partial` and a requirement candidate. An unavailable artifact creates a coverage gap; invent no obligations from the submitted diff.

## Released compatibility

A change can deliver its promise and still break a released contract, so judge the two separately. Establish the contract from versioned documentation, tests, callers, applicable release decisions, and what an ordinary caller could observe at the base. When ordinary use of a public interface now gets a different value, type, or error, the missing documentation lowers the action to `consider`; it does not dismiss the finding.

Intent, approval, or a benchmark alone does not establish compatibility. A supported break needs an applicable release decision and migration or compatibility handling. Missing required sources leave coverage incomplete. Inability to enumerate every downstream consumer alone warrants neither a question nor a claim of global safety.

## Changed tests

Assess whether changed tests can detect the behavior they claim to protect. Follow enough of their setup, assertions, and cleanup to settle that question, using execution or a code trace as appropriate.

An exact-head CI job that runs the changed test settles it under Supplied checks. Otherwise, when the repository provides a cheap focused command and a safe disposable environment, run the changed test or the smallest affected group once at the pinned head. Keep the reviewed tree intact and build output disposable. Follow caller or repository run limits; otherwise allow five minutes per command and ten for provisioning. Use no production services, credentials, or destructive external effects. Run at most one suite and never a suite to reproduce a focused failure. Record the command, head, exit status, and decisive output, or why execution was unavailable.

A reproducible introduced assertion failure is a bug candidate; decide whether the product or expectation is wrong from the evidence. A CI test failure is ordinarily `must-fix` once you establish its cause. Environment failure is unavailable evidence. A code trace can settle a case without execution; unavailability alone is never a pass.

A weak new test is at most a maintainability `consider` finding under ordinary admission. Removing existing regression protection is a correctness `must-fix` unless explicitly accepted. A passing test establishes only what its assertions cover.

## Supplied checks

Evidence uses shared context plus one line per check; expanded records are also valid. Context identifies the full commit SHA, clean or dirty state, relevant environment, and relevant source, fixture, generated-input, dependency, or configuration changes. Each check identifies its command or run, result, readable output reference, scope, and any skipped or incomplete work.

Reuse evidence when its identity, inputs, environment, scope, and successful completion match the obligation. Read the relevant output. Exact-head obligations require the reviewed commit; an uncommitted run counts only for the commit made from exactly that tree. Earlier evidence remains historical at its original head. A new head does not automatically require rerunning everything: select a focused check or trace where the existing evidence cannot settle the question.

A CI job at the reviewed head settles the checks it runs; do not rerun them locally, even when a caller asks, and record that CI answered such a request. Cite a passed job as `accepted`. For a failed job, read its log and rerun only the failing test; the failure is a `must-fix` candidate. Record a running job as `pending` without waiting; alone it does not block approval, because the forge's merge rules gate required checks. A skipped job, or one in another environment or of narrower scope, settles nothing. Run a check locally only when no CI job at the head covers it and the new commits could break it.

Supplied results do not replace changed-test inspection, your own proof, or safety-premise challenges. Missing metadata alone is neither a defect nor a coverage gap; judge what obligation remains unsettled. Keep test failures, environment failures, and missing checks distinct.

In `summary.check_details`, account for each supplied check with its outcome, identity, original head, and a reason for any outcome but `accepted`. Group shared context and reference supporting artifacts. Execute within Changed tests' bounds.

## Questions and gaps

A material question identifies an unavailable fact or decision, who or what can settle it, and how the answer changes the review. Finish available investigation first. Keep the candidate's stable id when routing it to a question.

A fact with a consequence is a finding, at `consider` when it is small. Leave out a fact without one.

Record consequential competing readings as ambiguities, including the reading applied. Missing required evidence leaves a coverage gap naming its effect, affected ids, and recovery input.

## Priority and action

Priority follows demonstrated impact, urgency, and reach: `P0` critical or universally blocking, `P1` serious and urgent, `P2` ordinarily material, `P3` low-impact but worthwhile. Proof does not raise priority.

Action is independent. A proven correctness, security, or explicit-requirement gap on an authoritative execution path is `must-fix`, even at P2 or P3. Maintainability, test hygiene, and optional consistency are `consider` when canonical behavior remains intact, and so is a defect that predates the change unless an explicit requirement covers it. P0 is always `must-fix`. A repository-rule finding cites the base rule and the repository-specific obligation it adds.
