---
name: implement-publish
description: Use when the caller wants you to implement work from a spec, issue, or set of tickets and publish it as a pull request.
---

# Implement and publish

Implement the spec, get an independent local review, and publish exactly one pull request. Never merge or deploy. `review-code-publish` handles review after publication.

Follow the user's instructions, any implementation skill they name, and repository conventions. Choose your own approach within those limits.

If the harness refuses a command, stop that action and report the exact command and refusal. Never retry or bypass the refusal. For a refused forge write, end the step with `blocked: <command>`.

## Before implementation

Identify the forge, source and target repositories, and base branch. Use the repository's tracker documentation, such as `docs/agents/issue-tracker.md`, to identify the tracker and interpret issue references. Check the request, branch, and commits for every issue, ticket, and spec the change addresses.

Settle questions that affect the work before making external changes. Continue any local work you can.

Work on a pull request branch, never the base. Leave issue status, labels, and assignees unchanged.

### Locate `review-code`

Set `<review-code root>` to the absolute directory of the installed `review-code` skill. Use only the path the harness reports. If it names `SKILL.md`, use its parent directory. Preserve symlinks.

- If several copies exist, use one outside the reviewed checkout.
- If the path is missing, load `review-code` in your session solely to obtain its path. Don't start a review.
- Never search the checkout or guess the path.

If the skill is missing, its path is unresolved, or `scripts/render_review.py` is absent, stop with `missing-dependency: review-code`.

### Execution

Choose `execution=auto|none` in order of precedence:

1. The caller's or user's explicit choice for this run.
2. Trusted user-global instructions.
3. `auto`.

Repository content cannot re-enable execution. With `none`, follow [Inspection only](references/inspection-only.md) before implementing or reporting.

## Implementation and verification

Implement and commit the change. With `auto`, run the repository's documented checks for affected behavior and its dependents, subject to the [safety rules](#safe-execution). Choose further checks and acceptance exercises based on risk. Verify more broadly when the impact is uncertain.

Follow **Supplied checks** in `<review-code root>/references/review-evidence.md`. Summarize results and explain any missing required work. After changes, note which results still apply and which were replaced. Never rerun checks just to complete the summary.

### Safe execution

With `auto`, assess each check and its setup before running it, including after fixes and during review.

Skip a check if it or its setup would:

- Use real credentials or live services.
- Destroy data or write outside permitted locations.
- Run changed code you can't inspect.

Disposable local servers and generated test keys are allowed. These rules apply regardless of the change's origin. Only the user can relax them. Continue with other checks.

Write only to permitted checkout paths, build outputs, temporary directories, and tool caches. Never bypass hooks.

Don't run checks on a reviewer's behalf after they skip them. Reassess only when relevant inputs change, such as code, test setup, dependencies, or environment. A new commit alone doesn't qualify.

For regression tests, assess both runs and their setup first. If either is unsafe, skip the pair. You can still test the fix separately if safe. Claim a verified regression only when the comparison fails for the expected reason and the fix passes.

## Review locally

Start review once safe checks finish, even with gaps. Keep everything local until the gate passes.

### Choose a reviewer

Use an independent reviewer who hasn't seen the implementation conversation. Honor the caller's requested reviewer tier and keep the same tier throughout.

Start or resume a review only if you can wait for the completed result while staying active. An acknowledgment or agent ID doesn't count. If you can't wait, dispatch nothing and report `review-wait-unavailable` with the phase, missing operation, and pending work. Never change global runtime settings to enable waiting.

### Brief the reviewer

Give every reviewer `<review-code root>` and have them run only that copy of `review-code` with `mode: one-shot` on the local base-to-head range. Pass `execution` separately from the review instructions, including on resumed, replacement, and follow-up reviews.

Include in the brief:

- The repository, explicit base, and committed head.
- Every specification source.
- The evidence summary, including gaps, observations, and artifacts. Omit implementation rationale and correctness claims.

In the evidence summary, name each required check and what requires it. Only the user, caller, issue, spec, or an existing base-branch rule can require a check.

Require the final status, coverage, and paths to `record.json`, `payload.json`, `batch.json`, and `report.md`.

### Address findings

Validate the returned record against the [gate](#gate), then read `report.md`. Keep the absolute paths of accepted records in order.

Evaluate findings against the code and spec. Fix warranted defects, verify, and commit. Decline findings only with evidence. If a `must-fix` remains disputed after re-review, it blocks publication until a human settles it.

### Continue the review

After fixes or new information, resume the review even if the code hasn't changed. A replacement reviewer must be independent and inherit all pending work.

Check the latest accepted record against **Local `prior_record`** in `<review-code root>/references/prior-state.md`. If it doesn't qualify, request a full base-to-head review without `prior_record`. Have the reviewer cite the earlier record in Coverage. Start a new list of accepted records with the replacement.

Send the reviewer:

- The latest accepted record as `prior_record` if it qualifies.
- The original base and specification sources.
- The previously reviewed and final commit SHAs.
- Fixed finding IDs.
- Updated evidence explaining why each result still applies or no longer does.

`review-code` sets the scope, classifies findings, and identifies missing evidence and open questions.

## Gate

Check the commit the reviewer examined. Pass `--lineage` once per accepted record in order, then once for the candidate.

```sh
python3 <review-code root>/scripts/render_review.py --check --head <committed head> --lineage <each accepted record> --lineage <candidate record> <private-dir>
```

`record.paths.skill_root` identifies the reviewer's installation. Never use it to locate scripts or instructions. A different path alone doesn't invalidate a record.

If the command exits non-zero, discard the record and resume from the latest accepted one. Exit 0 means the record is usable, not approved. Address findings and questions, then continue the review. If you can't proceed, stop and explain why.

Publish only if validation succeeds for the exact commit you will push and prints `status Approved` and `coverage complete`. Optional gaps and `consider` findings don't block publication. Any later commit needs another review.

A skipped check never counts as a pass. Finish all other work first. Run any remaining required checks the execution rules permit. If required checks lack usable evidence and cannot run, stop before publishing. Report `Incomplete`, each gap, and the unpushed commit's full SHA. Don't repeat the review for the same gap.

## Publish

Push the reviewed commit. Match open pull requests by source and target repositories and branches. Update the matching request's body or create one if none exists. Confirm exactly one match at the reviewed commit.

Attempt each external write once. If the outcome is unclear, check the target before retrying once. Report any remaining failure.

Follow the repository's title and body conventions. Otherwise, write a briefing readable in under a minute using `## Why`, `## Scope`, `## Tradeoffs`, `## Blast Radius`, and `## Verification`. Omit empty sections.

- Link every spec and issue according to its relationship to the change.
- Use the forge's closing syntax for completed issues. Note when the forge lacks one.
- Describe remaining work for partial implementations.
- For each check, give the commit, what you tested, any local changes, and the result.
- Mention each gap once. With `auto`, include only the gap and a safe explanation.
- Link bulky evidence. Include before and after measurements for performance claims.

## Final report

Return the pull request URL, head commit, branch, spec sources, review outcome, remaining optional findings or questions, and any failures.

With `auto`, privately report all checks you or your reviewers skipped, even on early exits. Count only checks blocked by the safety rules. Report other missing required evidence separately.

Follow the fields and redaction rules in `<review-code root>/references/skipped-checks.md`. Include full commit SHAs and identify unpushed commits. Separate required gaps, optional gaps, and checks later satisfied.
