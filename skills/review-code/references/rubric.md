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

Read when formal issues/specs, versioned-artifact conformance, released compatibility, changed tests, supplied checks/CI, or non-trivial admission questions apply. User instructions and base-branch repo rules override defaults.

## Admission notes

Preferences, speculative harm, and tool-enforced trivia do not qualify; an actual defect remains one even if another tool should catch it. Intent can justify a deliberate change, subject to released compatibility. Approval settles only what it addressed. An explicit requirement makes its outcome this change's responsibility even if omitted before the diff. Agent-facing instructions are defective when a contradiction has a concrete execution or reader consequence.

## Requirements ledger

Derive checkable outcomes from supplied issues/specs, then PR title/body or commit messages, before judging compliance (acceptance criteria, invariants, non-goals, preservation/performance promises). Implementation never redefines its own requirements. Empty when no intent source exists.

Each row records `source`, `class` (`acceptance`, `supporting`, or `artifact`), `disposition` (`met`, `partial`, or `not-verifiable`), and decisive `evidence`, using stable coordinates (`issue-123/acceptance-criterion-2`, `spec-<id>/<section>`, `pr-title`, `pr-body/"<quoted>"`, `commit-<sha7>/"<quoted>"`). Allow any satisfying implementation. Unmet `acceptance` can be `kind=requirement`; contradicted `supporting` needs an independent defect. Read supplied measurements before judging them; an unsettled explicit threshold is a question, an unverified adjective is not.

For versioned-artifact conformance, derive obligations from the pinned artifact or its delta at `artifact-<id>@<version>/<path>:<name>` (`class=artifact`). Honor documented exceptions; check definitions, exports, aliases, and conditional implementations (search misses alone do not prove omission). Mismatch is `partial` and a requirement candidate; an unavailable artifact is a coverage gap.

## Released compatibility

Judge delivered promise and released compatibility separately from versioned docs, tests, callers, release decisions, and ordinary base behavior. Missing docs lower an undocumented public break to `consider` rather than dismissing it. Supported breaks need a release decision and migration/compatibility handling. Inability to enumerate all downstream consumers warrants neither a question nor a claim of global safety.

## Changed tests

Verify changed tests detect the behavior they claim to protect (trace or execute setup, assertions, cleanup). Exact-head CI settles it under Supplied checks; otherwise, if a cheap focused command and disposable environment exist, run the changed test or smallest affected group once at head within the shorter of caller limits and 2 minutes (awaited; no production services, credentials, or destructive effects; at most one suite, never a suite to reproduce a focused failure). Record command, head, exit status, and decisive output, or why unavailable.

Reproducible introduced failures are bug candidates; a CI failure is `must-fix` once cause is established; environment failure is unavailable evidence (a code trace can still settle it). Weak new tests are maintainability `consider`; removing existing regression protection is correctness `must-fix` unless explicitly accepted.

## Supplied checks

Evidence uses shared context (full commit SHA, clean/dirty state, environment, and source/fixture/generated/dependency/config changes) plus one line per check (command/run, result, readable output ref, scope, skipped/incomplete work); expanded records are also valid.

Reuse evidence when identity, inputs, environment, scope, and passing output match the obligation (read the output). Exact-head obligations require the reviewed commit (uncommitted runs count only for a commit from that exact tree); earlier runs stay `historical` at their original head.

Exact-head CI settles the checks it runs — do not rerun locally, even if asked; record that CI answered it. Cite passed jobs as `accepted`; for failed jobs, read the log and rerun only the failing test (`must-fix` candidate); record running jobs as `pending` without waiting (merge rules gate required checks). Skipped, narrower, or different-environment jobs settle nothing. Run locally only when no exact-head CI covers it and new commits could break it.

Supplied results do not replace changed-test inspection, your own proof, or safety-premise challenges. Keep test failures, environment failures, and missing checks distinct. Account for each supplied check in `summary.check_details` (outcome, identity, original head, reason for any outcome except `accepted`) within Changed tests' bounds.

## Questions, ambiguities, and gaps

A material question names an unavailable fact/decision, who/what settles it, and how it changes the decision; investigate first and keep the candidate's stable id. Omit facts without consequence. Record consequential competing readings in `ambiguities` (with `applied`), unreviewed files in `coverage_gaps`, and non-file gaps in `outstanding`. A repo-rule finding cites the base rule and obligation added.
