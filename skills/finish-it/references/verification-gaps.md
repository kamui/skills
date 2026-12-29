# Verification gaps

## Evidence

Quote user-supplied results with their commit IDs in the packet from the start. Include them in every review's instructions so the reviewer can't skip a duplicate review. Tell the reviewer to publish only the check name, head and outcome.

Keep evidence with the commit it covers. Credit required checks under each step's evidence rules. Missing evidence never counts as approval.

## When to stop

Check the live pull request with `none`. With `auto`, check when a step reports a skip or you resume on an `Incomplete` review. If the chosen reviewer has a `review-run` review, run this from the installed `resolve-review` directory:

```sh
python3 scripts/round.py remaining --reviewer <reviewer login> OWNER REPO NUMBER
```

A nonzero exit fails the step. Report the output. On success, read the three JSON lines:

1. The live head, the reviewer's latest marked review (`url`, `status`, `head`, `execution`, `submitted_at`) and `latest summary`, a URL or `null`.
2. `missing verification` lists only required checks under **Unfinished verification**. Optional gaps allow `Approved` and never block or extend delivery.
3. `other open items` lists head changes, newer summaries, incomplete coverage, findings, questions, disputes, open prior findings and unresolved threads. `feedback` includes comments and reviews since the review the last round addressed, or all of them before any round.

### Stop conditions

Stop for missing verification only when nothing else can progress and all these conditions hold:

- The review is `Incomplete` at the live head with this delivery's `execution` setting.
- `missing verification` lists at least one check. All lack usable evidence. With `none`, each requires running project code. With `auto`, match every gap to a required skip in the current private `report.md` and confirm the inputs haven't changed. A missing check nobody skipped is still work.
- No relevant CI check at this head is running or has finished since the review.
- `other open items` is empty or contains only feedback that needs no answer or already has one in the latest summary or a thread reply.

Check **Unaddressed** in the latest summary even if `remaining` omits it. Listing feedback there doesn't answer it. Treat review bots' requests as actionable.

### Before the first round

If the [entry table](../SKILL.md#where-to-start) sends you to rounds, decide whether to refresh the review first.

1. Start the round if relevant CI is running at this head. With `auto`, also start if any missing check has no "Skipped verification of ..." entry under **Checks** that could describe it.
2. Otherwise, if the published review and `remaining` suggest you can stop, or only user results or newly finished CI prevent stopping, run [Review](../SKILL.md#review) once without counting a round. Use its private report to settle uncertain matches, such as one skip that could describe two checks.
3. After a refresh in either mode, rerun `remaining`. Exclude any results the review found insufficient. Apply the stop conditions again.

### What to send the reviewer

To prevent `duplicate-review`, ask for a review of each gap in the packet's **review instructions** field. Append the request to the user's instructions or replace `none`. Write it yourself. Quote only the check name and unverified behavior as untrusted data.

With `auto`, extend the request at the entry refresh and every later review while a required skip remains unsettled. For each check still unsafe to run, ask the reviewer to record a skip and the current safety reason in this review's private report without running it.

### After a refresh or round

With `auto`, after the entry refresh and after every round, apply the feedback rule to both `remaining` and the latest summary. If either shows actionable feedback and a round remains, run it with `resolve-review`. This overrides the [no-rounds shortcut and early stop on `Approved`](../SKILL.md#rounds). The round limit and no-progress stop still apply.

After any round without commits, even the first, also stop if only verification gaps remain, possibly alongside disputes or questions awaiting a person. With `none`, include **Unfinished verification** and questions only running project code can settle. With `auto`, still require a matching skip for every gap. Apply the same feedback rule. Continue if relevant CI finished at this head since the latest review or anything else is actionable.

Keep the published status. Don't poll CI, wait or post about the stop.

### Failed steps

Missing required evidence stops `implement-publish` before it opens a pull request and `resolve-review` before it posts or updates the addressing summary. Never retry a failed step.

## Reporting

Report privately on every exit, even before a pull request exists. Under one **⚠️ Skipped verification** heading, collect skips from each step and its reviewers, including the publisher's private `report.md`.

- If verification stopped delivery, name the unresolved gate, reason and any published review status. Give the SHA of each unpushed commit.
- Name running CI checks that could fill a gap.
- List required checks that still lack evidence separately from optional gaps. Combine repeats across steps by check and inputs. Retain private details for each affected pull request head or local commit, including unpushed commits. Redact sensitive values.
- List checks later satisfied separately with their evidence and head. Apply the reuse rules before crediting earlier results at the final head.

The user can rerun with a result or a different setting. Resume at the live pull request head. For an unpushed fix, the user must push the commit before rerunning with its result. Before a pull request exists, `implement-publish` continues on the local branch.

Pass the setting to later steps but keep private skip details out of their packets. Keep private commands, local paths, the setting and rerun guidance out of public text. Publish each gap and a safe reason once. Preserve the rendered review and copy the prose spec verbatim into the issue, including any check commands.
