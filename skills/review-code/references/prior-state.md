# Re-review and prior state

Use only the supplied prior state, and never refetch. Preserve stable ids and prior trailers.

## Packet prior state and duplicate-review shortcut

Record the reviewer identity's prior reviewed heads (`head=` in the run trailer -> `--prior-head`), stable ids, and unresolved items. `python3 scripts/forge_packet.py later-state packet.json --review <id>` lists activity created or edited after the review, `thread-state` lines for threads whose resolved state may have changed and `minor-finding` lines for its summary `P3`s with any later disposition.

Return `duplicate-review` (existing URL; rerun with shortcut `off` only on request) only when `python3 scripts/forge_packet.py shortcut packet.json --review <id> --merge-base <merge-base> --supplied-inputs <yes|no> --execution <auto|none>` permits it. It prints identity mismatches, gaps, later activity and `thread-state` lines. Exit 0 permits the shortcut; exit 1 permits it only if every printed line is a `thread-state` line you match to that review's own prior-item classification (`resolved` <-> `fixed`/`accepted`/`obsolete`; `unresolved` <-> `not-fixed`/open) and record.

## Delta scope and carrying state

Inspect the `delta-*` sections of the `--prior-head` store. Review `delta-diff` (`--section delta-diff`) and set `run.prior_head` to the full 40-character `--prior-head` SHA when all hold: `ancestor: yes`, `merge-base-unchanged: yes`, prior trailer has `files=complete` (or `coverage=complete` if no `files` key), and `delta-overlap` shows bounded interactions. Otherwise review the full diff, omit `run.prior_head`, and record the failed condition. Widen a delta to the full enclosing range at head when a hunk overlaps an open prior finding. Choose the scope before you start the search, because you cannot pass `--brief` when building a `--prior-head` store.

At an unchanged head, review the full diff and omit `run.prior_head` if the setting differs from the pull request trailer's `execution` or a local `prior_record`'s `run.execution`, counting a missing field as `auto`. This full re-review lifts the `consider` limit below.

When `ancestor: yes`, even on a full diff, report a new `consider` finding only if changes since the prior head introduce, worsen or expose it, no earlier review covered its file, or it comes from settling a prior question or `Unfinished verification` item. For candidates omitted under this limit, name the harm and cite `outside re-review scope` in `left_out`. A requested full re-review lifts the limit.

Only `fixed`, `accepted` and `obsolete` settle a finding. Neither follow-up exception below applies to security, data loss, corruption, requirement breaches or lost regression protection.

- A rarer variant of a settled finding with no worse outcome never blocks and may be omitted. Use the usual rules for `P0`, `P1` or regressions the fix caused in normal use.
- A new `P2` with a `rare` trigger is always `consider`.

Answer a candidate that repeats a prior item with `{"prior": "<id>"}`. Carry unresolved items; keep prior `Unfinished verification` in `outstanding` until a task or exact-head check settles it. On a delta, copy unchanged prior `Settled premises` to `verification.carried_premises` (`id`, `area`, `premise`, `head`); re-challenge any affected by delta, callers, config or dependencies, or unsettled. On any full diff, carry no premises; challenge needed premises at head.

## Local `prior_record`

Continue a local finalized `review-code-record/1` in a new private directory (leave prior untouched), building the store with `--base-ref <base> --prior-head <prior head>` (delta requires no prior `unreviewed` file) and finalizing with `--prior-record <prior>`.

A record from before `review-code-record/1`, or whose `record.repository` holds part of a login, host, port or token, or a character the finalizer refuses (like `#` or `%23`, except in an absolute or file URI path), is not a prior record: review head in full without `--prior-record` and cite it in Coverage. Otherwise:

1. **Classify** every rendered prior finding/question in `prior_items` (`action`, `classification`, decisive `note`; recheck claimed fixes at head; `reply`/`thread_id`/`comment_id` stay null).
2. **Carry open items:** record each `still-open`, `not-verifiable`, and `disputed` item as a candidate and give its `keep` or `question` answer the prior `id`. Keep carried `must-fix` items as `must-fix`. Never re-render `fixed`, `accepted`, or `obsolete` items.
3. **Prove again:** an open mandatory finding, changed mandatory claim, new mandatory candidate, or uncarried premise needs fresh proof at head (or stays `outstanding`).

## Replies and classification

Read reply prose first and verify in code. Agents may add `reply to=`. Humans need none. Classify prior items as `fixed`, `obsolete`, `not-verifiable`, `still-open`, `accepted` or `disputed`. If a fix fails on the original input, use `still-open` unless a rule below applies.

- A `P3` from an earlier **Minor findings** section has no thread. Check its impact and any claimed fix at head. Silence never means fixed. If it stays `P3` with no claimed fix, use `accepted` with the reason in `note`. If a claimed fix failed or it rates `P2` or higher, use `still-open` and carry it under its `id` as in step 2, rated at head.
- Use `accepted` for verified refutation, authorized human risk acceptance or an original `consider` item declined for a valid reason or resolved without reply or fix. Accept findings that never qualified under current rules and blockers reduced to `P3` on the original input. Accept declined blockers you rate `consider` at head under `SKILL.md`, even if the reply doesn't argue for it. In `note`, cite verified evidence refuting the basis or showing why it doesn't block and what remains. Never rely on the decline or the addresser's rating alone.
- Any other declined item still valid after one verified re-review becomes `disputed`. Keep its blocking effect until a human settles it. Don't repost or draft a `reply`.

For packets, save drafts in `prior_items[].reply` with the thread's node id (`thread_id`) and first comment's numeric id (`comment_id`). Both are null without a thread. Never mutate forge threads. Only the finalizer appends `<!-- prior-item id=… classification=… head=… -->` to `fixed`, `accepted`, `obsolete` and `still-open` replies.
