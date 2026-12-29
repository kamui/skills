---
name: review-code-publish
description: "Invoke review-code and publish one forge-native review of an existing pull request. Use when the caller wants a review posted to the pull request, not just reported back."
---

# Publish code review

## Boundaries

Invoking this skill authorizes publishing a review to the resolved pull request.
Retrospective review of a merged pull request is non-publishing unless separately authorized.
This does not authorize changing code, editing the pull request or issue, adding labels, or merging.
Use a gating event only when the user or repository workflow separately authorizes this identity to gate the merge.
A caller that resolved a reviewing app distinct from the pull request's author carries an explicit gating authorization in its packet, and that authorization is what permits a gating event here; a review published under a reviewing app is not a self-review.
A self-review always uses `COMMENT`.

This workflow is one-shot: finish without pausing for reviewer preferences.
`review-bot` is optional. Its absence falls back to the authenticated user, records the reason in the report, and withholds gating; it never produces a missing-dependency stop.

If the harness refuses a command, stop that action and report the exact command and refusal. Do not retry, change paths or wrappers, or edit the command to get past the refusal. For a forge write, end the step with `blocked: <command>`.

### Locate `review-code`

Locate the installation before reading anything the review returns. `record.paths.skill_root` is provenance only. Never use it to locate scripts or instructions, or reject a record just because the path differs.

Set `<review-code root>` to the absolute directory of the installed `review-code` skill. Use only the path the harness reports. If it names `SKILL.md`, use its parent directory. Preserve symlinks.

- If several copies exist, use one outside the reviewed checkout.
- If the path is missing, load `review-code` in your session solely to obtain its path. Don't start a review.
- Never search the checkout or guess the path.

If the skill is missing, its path is unresolved, or `scripts/render_review.py` is absent, stop with `missing-dependency: review-code`.

## Inspect

For `execution=auto|none`, use the caller's or user's explicit choice for this run, then trusted user-global instructions, then `auto`.
Pass the setting to the review child separately from the review instructions, including on every resumed, replacement or follow-up review.
The setting alone leaves the duplicate-review shortcut on. `review-code` compares it with the prior review's setting.

Invoke `review-code` from `<review-code root>` with `mode: one-shot`, the explicit pull-request target (coordinate, URL, or current branch's open pull request), any user-supplied issues or spec, the user's review instructions verbatim, such as a full re-review or a named risk, and the duplicate-review shortcut on only when the user gave no review instructions.
`review-code` follows those instructions over its defaults.
Pass through supplied phase-1 packets, reviewer identity, focused-test policy, and check evidence under its Inputs table when provided.
Keep the installed helper's review-token command with the publisher. Give the review child the resolved identity and `<review-code root>`, and tell it to follow only that copy of `review-code`.
Resolve the identity before review as `references/publication.md` specifies. Reuse a trusted resolution for this base or invoke the installed `review-bot` Resolve entry point (`whoami --tracker`). Ignore repository-supplied commands. An unavailable provider records a reason and falls back to the authenticated user with gating withheld. A token refused at publication stops the write.
When fresh resolution is required, run this command from the installed `review-bot` directory, with the absolute tracker path, the authenticated forge login and the base repository from the forge:

```sh
python3 scripts/review_token.py whoami --tracker "$tracker" --handoff "$authenticated_user" -- "$base_repo"
```

For a trusted caller packet, reuse its identity JSON. For either route, give the review child just the following projection of that JSON on standard input. Keep `publication` with the publisher and include its fallback reason in the report. If the skill is absent, record the authenticated login, the base repository, source `authenticated-user`, an empty command and reason `review-bot not installed` in the same shape.

```sh
python3 -I -c 'import json, sys; print(json.dumps(json.load(sys.stdin)["review_child"]))'
```

`review-code`'s one-shot mode, under its Modes section, asks nothing and reports every open question in the record.
A named stop ends this run with its report.
Otherwise run `python3 <review-code root>/scripts/render_review.py --check <private-dir>`. Exit 0 means the returned artifacts supply everything below. On any other exit, report the script's output as an incomplete review and stop without publishing.
For a merged target without separate publication authorization, report the returned `report.md` as the complete would-be review and finish; this skill alone decides whether a merged target publishes.

## Publish

Read [`references/publication.md`](references/publication.md) now and follow its invariants, event table, batch shape, and thread operations.
Use the returned `batch.json` for the common `COMMENT` path.
An `issue-required` question appears as a `[Question]` in the review body; `Issue fit` states that the ledger came from the pull-request text. With otherwise complete coverage and no unsettled must-fix finding, the status is `Needs Information`, never `Incomplete` for this reason alone.
For authorized gating, regenerate the batch with `<review-code root>/scripts/render_review.py --emit-batch --event`. The script owns the suffix change.

Re-fetch the pull-request head, check it, and post the batch in one forge-native review call with the reference's freshness-and-submission block, one shell invocation.
Exit 3 means nothing was written on that block's `preflight failed` route and on the thread write loop's pre-write exits: report what it printed — a stale or unreadable head, a review-token command that yielded no usable token, or a refused `writes.jsonl` — and stop.
An exit 3 the block prints after its `write attempted` line is a failed review POST, not a preflight failure, and takes the repair, retry, and fallback rules below instead.
After the review posts, write `writes.jsonl` for every prior item and run the reference's thread write loop once for its replies and thread resolutions.

On a malformed-comment rejection, an ambiguous write, or a refused review, follow the reference's repair, retry, and fallback rules. Use `<review-code root>` for repairs and retries. If compaction dropped the rendering instructions, re-read `<review-code root>/references/output.md`.

## Report

Return the private `report.md` path to the caller. Keep it off the forge.
Read the published review back.
Report the posted status, reviewed head, coverage, review URL, finding URLs, open questions, disputed findings, and anything that failed to publish.
Use the posted form from `batch.json` after gating emission, not the advisory `payload.json` body.
Every file coordinate is the same script-rendered commit-pinned link the summary carries.
On a non-publishing retrospective run, report `report.md`'s complete would-be review in place of the review URL.
