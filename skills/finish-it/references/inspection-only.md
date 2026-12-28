# Inspection only

## Setting and evidence

Keep `execution=none`. Run no project code for verification here or through subagents. Never bypass a Git hook, even if it runs project code. Never switch to `auto` or ask on the pull request for permission to run a check.

Quote user-supplied results with their heads as packet evidence for implement and resolve. Include them as review instructions at every review to disable the duplicate-review shortcut. Tell the reviewer to publish only the check's name, head and outcome. Never publish private commands or local paths.

Ask each step to report skipped checks by head, required and optional separately. Include required checks satisfied under that step's evidence rules. Missing evidence never counts as approval.

## When to stop

If the reviewer identity has published a review with a `review-run` trailer, run this from the installed `resolve-review` directory:

```sh
python3 scripts/round.py remaining --reviewer <reviewer login> OWNER REPO NUMBER
```

On a non-zero exit, report the output and fail the step. Read three JSON lines on success:

1. The live head and latest such review with `url`, `status`, `head`, `execution` and `submitted_at`. `latest summary` gives the addressing summary's URL or `null`.
2. `missing verification` lists only required checks under **Unfinished verification**. Optional gaps allow `Approved` and never block or extend delivery.
3. `other open items` lists head changes, newer summaries, incomplete file coverage, findings, questions, disputed or open prior findings and unresolved threads. `feedback` covers comments and reviews since the review the last round addressed, or all before any round.

Stop when all hold:

- The review is `Incomplete` at the live head with `execution=none`.
- `missing verification` is nonempty. Each item requires running project code and lacks usable evidence.
- No relevant CI check at this head has finished since the review or is still running.
- `other open items` is empty or contains only `feedback` asking for nothing, such as "thanks" or a coverage report, or already answered in the latest summary or a thread reply. Listing feedback as **Unaddressed** doesn't answer it. Treat review bots' requests as actionable.

**At entry**, if the table says rounds, run step 5 once, uncounted, when all conditions hold or only user-supplied results or newly finished CI checks at this head prevent stopping. Name those checks in review instructions to prevent `duplicate-review`. This catches changed requirements too. Recheck with `remaining`, excluding results a newer review still finds insufficient.

**After any round without commits**, even the first, also stop if verification remains missing, alone or alongside disputes and questions awaiting a person. Count Unfinished verification items and questions only running project code can settle. Apply the same feedback rule. Continue if relevant CI at this head finished since the latest review or anything else is actionable. Don't poll CI.

Keep the published status. Don't wait or post about the stop.

**Failed steps.** Missing required evidence blocks `implement-publish` before opening a pull request and `resolve-review` before posting or updating its addressing summary. Never retry.

## Reporting

Report privately on every exit, even before a pull request exists:

- Say the delivery used `execution=none` and ran no project code for verification. Note any Git hook that did.
- If verification stopped delivery, name the unresolved gate, reason and any published review status. Give the SHA of each unpushed local commit.
- Name any running CI check that could fill a gap so the user can rerun afterward.
- List required checks that still lack evidence separately from optional gaps. Combine repeats across steps, naming each affected pull request head or local commit.
- List checks later satisfied separately with the evidence and head it covers. Earlier results count at the final head only under the reuse rules.

The user can supply a result or change the setting on rerun. A rerun starts at the pull request's live head. To use a result for an unpushed fix, the user pushes that commit first, then reruns with the result. Before a pull request exists, `implement-publish` continues on the local branch.

Keep private commands, local paths, the setting and rerun guidance out of issues created from prose, pull request descriptions, replies and addressing summaries. Copy the prose spec verbatim into the issue, including any check commands. Preserve the rendered review.
