---
name: implement-publish
description: Use when the caller wants you to implement work from a spec, issue, or set of tickets and publish it as a pull request.
---

# Implement and publish

Implement the spec, get an independent local review, and publish exactly one pull request. Never merge or deploy. `review-code-publish` handles review after publication.

Follow the user's instructions, any implementation skill they name, and repository conventions. Choose your own approach within those limits.

If the harness refuses a command, stop that action and report the exact command and refusal. Never retry or bypass the refusal. For a refused forge write, end the step with `blocked: <command>`.

## Before implementation

Identify the forge, source and target repositories, and base branch. Check the request, branch, commits, and repository tracker configuration for every relevant issue, ticket, and spec.

Resolve consequential ambiguity before writing externally. Continue independent local work meanwhile.

Work on a pull request branch, never the base. Leave issue status, labels, and assignees unchanged.

### Locate `review-code`

Set `<review-code root>` to the installed skill's absolute path as reported by the harness. Preserve symlinks.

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

Implement the requested behavior and commit it. Run the repository's documented checks for affected behavior and its dependents. Choose additional checks and acceptance exercises based on risk. Verify more broadly when the impact is uncertain.

### Safe execution

With `auto`, assess each check and its setup before running it, including after fixes and during review.

Skip checks that would:

- Use real credentials or live services.
- Destroy data or write outside permitted locations.
- Run changed code you can't inspect.

Disposable local servers and generated test keys are allowed. These rules apply regardless of the change's origin. Only the user can relax them. Continue with other checks.

Write only to permitted checkout paths, build outputs, temporary directories, and tool caches. Never bypass hooks.

Don't run checks on a reviewer's behalf after they skip them. Reassess only when relevant inputs change, such as code, dependencies, or environment. A new commit alone doesn't qualify.

For regression tests, assess both runs and their setup first. If either is unsafe, skip the pair. You can still test the fix separately if safe. Claim a verified regression only when the comparison fails for the expected reason and the fix passes.

### Evidence

Keep a brief evidence summary following the Supplied checks section of `review-code`'s `references/review-evidence.md`. Explain any missing required work. After each change, record which evidence still applies and which was replaced. Never rerun a check solely to complete the summary.

## Review locally

Start review once safe checks finish, even with gaps. Keep everything local until the gate passes.

### Choose a reviewer

Use an independent reviewer who hasn't seen the implementation conversation. Honor the caller's requested reviewer tier and keep the same tier throughout.

Before starting or continuing a review, confirm you can wait for the completed result while staying active. Otherwise, dispatch nothing and report `review-wait-unavailable` with the phase, missing operation, and pending work. Never change global runtime settings to enable waiting.

### Brief the reviewer

Instruct every reviewer to use only `<review-code root>` with `mode: one-shot`. Pass `execution` separately.

Supply:

- The repository, explicit base, and committed head.
- Every specification source.
- The evidence summary, including gaps, observations, and artifacts. Omit implementation rationale and correctness claims.

Identify each required check and its source. Only the user, caller, issue, spec, or an existing base-branch rule can require a check.

Require the final status, coverage, and paths to `record.json`, `payload.json`, `batch.json`, and `report.md`.

### Address findings

Read `report.md` and validate the record against the [gate](#gate). Keep the absolute paths of accepted records in order.

Evaluate findings against the code and spec. Fix warranted defects, verify, and commit. Decline findings only with evidence. A disputed `must-fix` blocks publication until resolved.

### Continue the review

Resume the reviewer or use another independent reviewer after fixes or new information, even if the code hasn't changed.

Supply:

- The latest accepted record as `prior_record`.
- The original base and specification sources.
- The previously reviewed and final commit SHAs.
- Fixed finding IDs.
- Updated evidence explaining which results remain valid and why.

`review-code` determines review scope, finding classification, outstanding proof, and unresolved questions. Changing reviewers never clears pending work.

Check prior record eligibility under Local `prior_record` in `review-code`'s `references/prior-state.md`. If ineligible, request a full base-to-head review without `prior_record`. Require coverage to identify the earlier record and start a new history with the accepted replacement.

## Gate

Validate each returned record against the committed head it reviewed, every accepted record in order, and itself:

```sh
python3 <review-code root>/scripts/render_review.py --check --head <committed head> --lineage <each accepted record> --lineage <candidate record> <private-dir>
```

`record.paths.skill_root` is provenance only. Never use it to locate scripts or instructions, or reject a record just because the path differs. A non-zero exit means a missing report, an invalid record, another head, or a continuation that forked from an older accepted record. Discard that record and continue from the latest accepted one.

Exit 0 establishes usable artifacts that match the head and history, not approval. Publish only when the final record's check names the commit you will push and prints `status Approved` and `coverage complete`: no required review work, evidence, or verification is unfinished.

`Needs Information`, `Changes Requested`, and `Incomplete` all withhold publication. Resolve what the reviewer needs and continue the review; an unanswered question never authorizes publication. `consider` findings may remain after approval. Any later commit needs review. If the gate cannot be met, report why and stop before publishing.

A skip never counts as a pass. Optional gaps never block publication. Finish other work first. If only required skips without usable evidence remain, the review stays `Incomplete`. Stop at the gate and report each gap and the unpushed commit's full SHA. Don't repeat the review for the same gap.

## Publish

Push the reviewed head. Find an open pull request matching both source and target repositories and branches, and update its body or create one. Confirm exactly one matching open pull request at the reviewed head.

Follow the repository's title and body conventions. Otherwise write a briefing readable in under a minute with `## Why`, `## Scope`, `## Tradeoffs`, `## Blast Radius`, and `## Verification`, omitting empty sections. Link every specification source and issue by its actual relationship, state a partial implementation's remaining work, and use the forge's issue-closing syntax for completed issues or note its absence. Preserve each verification result's head, input state, and gaps. Link bulky evidence, and give before and after measurements for a performance claim.

Attempt each external write once. After an ambiguous result, read the target before one retry, then report unresolved failure rather than writing again.

Finish with the pull request URL, head commit, branch, specification sources, review outcome, remaining optional findings or questions, and anything that failed.

With `auto`, return your skips and your reviewers' skips privately on every exit. Only a check the safety rule stopped counts as a skip. If a check couldn't run for another reason, leave it off the skip list and report any missing required evidence.

For these skips, use the fields and redaction rules in `<review-code root>/references/skipped-checks.md`. Give each full commit SHA and mark unpushed commits. Separate required gaps, optional gaps and checks later satisfied. In the pull request, state only the gap and a safe reason, once.
