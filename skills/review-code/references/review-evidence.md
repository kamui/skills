# Review evidence

## What did the author agree to deliver?

State what callers must be able to do before reading the implementation, and accept any solution meeting it.

Add one `record.requirements` row per outcome, or leave empty without a source, with stable `source` like `issue-123/criterion-2`, `class`, `disposition` and decisive `evidence`.

- Use `acceptance` only for an explicit requirement, including preserved behavior. Omission can break it even if base omits it. Cite the base rule for policy.
- Use `supporting` for context, including pull request bodies, commit messages, review replies and added or changed documentation like `DESIGN.md`. A mismatch needs a separate defect. For speed targets, check measurements and workload. Ask about missing results only if a threshold affects the verdict.
- Use `artifact` for a versioned contract, citing `artifact-<id>@<version>/<path>:<name>`. Inspect that version or delta, follow aliases, exports and platform branches, and apply documented exceptions.

Record `met` when evidence covers the outcome, `partial` with what fails or is missing, and `not-verifiable` with missing work under verification. Report a missed requirement only if it passes `SKILL.md` admission.

## Released compatibility

A change can satisfy its issue and still break a released caller. Compare the same call against the release contract and the base. Check documented extension points, tests and ordinary use. For a subclass, follow the call that used to dispatch to its override. The method can still exist after callers stop using it.

For a supported break, locate the release decision and the migration or compatibility path. Check exactly what the decision covers. Limit your conclusion to the paths you checked. You do not need an inventory of downstream users.

## Supplied checks

Record the full commit, working tree state and environment once for checks that share them. Note any changes to source, fixtures, generated files, dependencies or configuration. For each check, give the command or job, scope, result, where to read the output and what it skipped. Include the criterion, method and observation for an acceptance exercise.

Read the output before reusing a pass. Match the tested inputs, environment and scope to the claim. A run with local edits counts for a later commit only if it tested that exact tree. Keep previous results at their original commits.

Account for each supplied check in `summary.check_details`. Give its identity, original commit when known, outcome and the reason for any outcome other than `accepted`. Use `record.check_evidence` for checks with a known commit.

- Cite a matching pass at the reviewed head as `accepted`. Skip the local repeat even if requested.
- For a `failed` job, read the log. Rerun only the failing test within the limits below. A failure caused by the change requires a fix. Use `unavailable` for an environment that prevented the check.
- Record a running job as `pending` and continue. The forge enforces required checks at merge time.
- Keep an earlier run as `historical`. A skipped job, narrower test or different environment leaves the missing scope open.

## Changed tests

Trace the setup, assertion and cleanup even after a green run. Identify the failure that would turn the test red.

When the change can affect an uncovered check, run the smallest relevant test group once at the head if a disposable environment permits it. Use at most one suite and the shorter of two minutes or the caller's limit. Avoid live services, credentials and destructive operations. Never expand to a suite to reproduce a focused failure. For `reviewer-executed` checks, give the command, commit, exit status and decisive output. Explain any check you could not run.

## What remains open?

Investigate before asking. Keep the item's id. Name the missing decision, who can make it and how each answer affects the review. For competing interpretations, put the `term`, plausible `readings` and the one you `applied` in `summary.ambiguities`.

Mark each unread file `unreviewed` in `record.files`. The renderer lists each path and its optional one-line `reason` under Coverage gaps. For other unfinished checks, add an entry to `record.verification.outstanding` with the `id`, the unresolved `claim` and the observation that would settle it in `settled_by`.
