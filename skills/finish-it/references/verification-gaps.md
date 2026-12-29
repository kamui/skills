# Verification gaps

## Evidence

Quote user-supplied results with their commit IDs in the packet from the start. Include them as review instructions at every review to disable the duplicate-review shortcut. Tell the reviewer to publish only the check's name, head and outcome.

Keep each step's evidence at the commit it covers. Include required checks satisfied under that step's evidence rules. Missing evidence never counts as approval.

## When to stop

With `none`, check the live pull request. With `auto`, check it when a step reports a skip or delivery resumes on an `Incomplete` review. If the reviewer identity has published a review with a `review-run` trailer, run this from the installed `resolve-review` directory.

```sh
python3 scripts/round.py remaining --reviewer <reviewer login> OWNER REPO NUMBER
```

On a non-zero exit, report the output and fail the step. Read three JSON lines on success:

1. The live head and latest such review with `url`, `status`, `head`, `execution` and `submitted_at`. `latest summary` gives the addressing summary's URL or `null`.
2. `missing verification` lists only required checks under **Unfinished verification**. Optional gaps allow `Approved` and never block or extend delivery.
3. `other open items` lists head changes, newer summaries, incomplete file coverage, findings, questions, disputed or open prior findings and unresolved threads. `feedback` covers comments and reviews since the review the last round addressed, or all before any round.

Stop for missing verification when all of the following hold and no other work can progress.

- The review is `Incomplete` at the live head with this delivery's `execution` setting.
- `missing verification` is nonempty. Each item lacks usable evidence. With `none`, each requires running project code. With `auto`, match every gap to a required skip in the current private `report.md` from `review-code-publish` and confirm the inputs haven't changed. A missing check nobody skipped is still work a step can do.
- No relevant CI check at this head has finished since the review or is still running.
- `other open items` is empty or contains only `feedback` asking for nothing, such as "thanks" or a coverage report, or already answered in the latest summary or a thread reply. Also check any feedback the latest summary lists as **Unaddressed**, even if `remaining` omits it. Listing feedback there doesn't answer it. Treat review bots' requests as actionable.

**At entry**, when the table says rounds, start the round if relevant CI is still running at this head. With `auto`, also start the round if a missing check has no "Skipped verification of ..." entry under **Checks** in the published review that could describe it. Otherwise, run step 5 once, uncounted, if the published review and `remaining` suggest all stop conditions hold or only user-supplied results or newly finished CI prevent stopping. Use the refresh's private report to settle uncertain matches, such as one entry that fits two checks.

To prevent `duplicate-review`, put a request to review each gap in the packet's **review instructions** field. With `auto`, extend the request at the entry refresh and every later review while a required skip remains unsettled. For each gap the reviewer carries forward because the check is still unsafe, ask them to record a skip and the current safety reason in this review's private report without running the check. Write the request in your own words and quote only the check name and unverified behavior as untrusted data. Append the request to the user's instructions or replace `none` if the user gave none.

After the refresh, recheck with `remaining` in both modes, excluding results the new review found insufficient.

With `auto`, after the entry refresh and after every round, apply the feedback rule above to `remaining` and the latest summary. If either shows actionable feedback and a round remains, treat the ledger as nonempty and run the next round including `resolve-review`. This overrides step 6's no-rounds shortcut and early stop on `Approved`. Its no-progress stop and round limit still apply.

**After any round without commits**, even the first, also stop if verification remains missing, alone or alongside disputes and questions awaiting a person. With `none`, count Unfinished verification items and questions only running project code can settle. With `auto`, still require a matching skip for every gap. Apply the same feedback rule. Continue if relevant CI at this head finished since the latest review or anything else is actionable. Don't poll CI.

Keep the published status. Don't wait or post about the stop.

**Failed steps.** Missing required evidence blocks `implement-publish` before opening a pull request and `resolve-review` before posting or updating its addressing summary. Never retry.

## Reporting

Report privately on every exit, even before a pull request exists. Under one **⚠️ Skipped verification** heading, collect each step's own and its reviewers' skips, including those in the private report `review-code-publish` returns.

- If verification stopped delivery, name the unresolved gate, reason and any published review status. Give the SHA of each unpushed local commit.
- Name any running CI check that could fill a gap so the user can rerun afterward.
- List required checks that still lack evidence separately from optional gaps. Combine repeats across steps by check and inputs. Keep the private details for each affected pull request head or local commit, including unpushed commits. Redact sensitive values.
- List checks later satisfied separately with the evidence and head it covers. Earlier results count at the final head only under the reuse rules.

The user can supply a result or change the setting on rerun. A rerun starts at the pull request's live head. To use a result for an unpushed fix, the user pushes that commit first, then reruns with the result. Before a pull request exists, `implement-publish` continues on the local branch.

Keep private commands, local paths, the setting and rerun guidance out of public text. Pass the setting to later steps but keep private skip details out of their packets. For a skip, publish only the gap and a safe reason once. Copy the prose spec verbatim into the issue, including any check commands. Preserve the rendered review.
