# Re-review and prior state

Use only the supplied prior state, and never refetch. Preserve stable ids and prior trailers.

## Packet prior state and duplicate-review shortcut

Record the reviewer identity's prior reviewed heads (`head=` in the run trailer -> `--prior-head`), stable ids, and unresolved items. `python3 scripts/forge_packet.py later-state packet.json --review <id>` lists activity created/edited after a review plus `thread-state` lines for threads whose resolved state cannot be assumed unchanged.

Return `duplicate-review` (existing URL; rerun with shortcut `off` only on request) only when `python3 scripts/forge_packet.py shortcut packet.json --review <id> --merge-base <merge-base> --supplied-inputs <yes|no>` permits it. It checks head, base ref/SHA, merge-base, `workflow`, `packet_context`, and `supplied_inputs=no` in both runs (legacy `context=` trailers never qualify), then prints `later-state` lines (new/edited PR, issue, review, comment, or reply other than that review's own unedited publication; packet gaps; unsettled thread states). Exit 0 permits the shortcut; exit 1 permits it only if every printed line is a `thread-state` line you match to that review's own prior-item classification (`resolved` <-> `fixed`/`accepted`/`obsolete`; `unresolved` <-> `not-fixed`/open) and record. Any other line, unmatched thread, or truncated packet defeats it.

## Delta scope and carrying state

Inspect the `delta-*` sections of the `--prior-head` store. Review `delta-diff` (`--section delta-diff`) and set `run.prior_head` to the full 40-character `--prior-head` SHA when all hold: `ancestor: yes`, `merge-base-unchanged: yes`, prior trailer has `files=complete` (or `coverage=complete` if no `files` key), and `delta-overlap` shows bounded interactions. Otherwise review the full diff, omit `run.prior_head`, and record the failed condition. Widen a delta to the full enclosing range at head when a hunk overlaps an open prior finding. Choose the scope before you start the search, because you cannot pass `--brief` when building a `--prior-head` store.

When `ancestor: yes`, even on a full diff, report a new `consider` finding only if changes since the prior head introduce, worsen or expose it, no earlier review covered its file, or it comes from settling a prior question or `Unfinished verification` item. For candidates omitted under this limit, name the harm and cite `outside re-review scope` in `left_out`. A requested full re-review lifts the limit.

Only `fixed`, `accepted` and `obsolete` settle a finding. A rarer variant with no worse outcome need not be reported and never blocks. Apply the usual rules instead for `P0`, `P1`, security, data loss, corruption, requirement breaches, lost regression protection or a regression the fix caused in normal use.

If the fix fails on the original input, keep the finding `still-open` unless the evidence warrants `accepted` under Replies and classification. Accept a decline if you verify that what remains is `consider` at head. Apply the dispute rule to a declined finding that still blocks.

In a follow-up, a new `P2` finding with a `rare` trigger is `consider`, whatever other action rule applies, except for security, data loss, corruption, requirement breaches or lost regression protection.

Answer a candidate that repeats a prior item with `{"prior": "<id>"}`. Carry unresolved items; keep prior `Unfinished verification` in `outstanding` until a task or exact-head check settles it. On a delta, copy unchanged prior `Settled premises` to `verification.carried_premises` (`id`, `area`, `premise`, `head`); re-challenge any affected by delta, callers, config or dependencies, or unsettled. On any full diff, carry no premises; challenge needed premises at head.

## Local `prior_record`

Continue a local finalized `review-code-record/1` in a new private directory (leave prior untouched), building the store with `--base-ref <base> --prior-head <prior head>` (delta requires no prior `unreviewed` file) and finalizing with `--prior-record <prior>`.

A record from before `review-code-record/1`, or whose `record.repository` holds part of a login, host, port or token, or a character the finalizer refuses (like `#` or `%23`, except in an absolute or file URI path), is not a prior record: review head in full without `--prior-record` and cite it in Coverage. Otherwise:

1. **Classify** every rendered prior finding/question in `prior_items` (`action`, `classification`, decisive `note`; recheck claimed fixes at head; `reply`/`thread_id`/`comment_id` stay null).
2. **Carry open items:** record each `still-open`, `not-verifiable`, and `disputed` item as a candidate and give its `keep` or `question` answer the prior `id`. Keep carried `must-fix` items as `must-fix`. Never re-render `fixed`, `accepted`, or `obsolete` items.
3. **Prove again:** an open mandatory finding, changed mandatory claim, new mandatory candidate, or uncarried premise needs fresh proof at head (or stays `outstanding`).

## Replies and classification

Read reply prose first and verify in code. Agents may add `reply to=`. Humans need none. Classify prior items as `fixed`, `accepted`, `obsolete`, `still-open` or `not-verifiable`. Use `accepted` for verified refutation, authorized human risk acceptance, or a `consider` item declined for a valid reason or resolved without reply or fix. Accept findings that never qualified under current rules and blockers reduced to `P3` on the original input. Accept a declined blocker you rate `consider` at head under `SKILL.md`, even if the reply doesn't argue for it. In `note`, show what refutes it or why it doesn't block and what remains. Never rely on the decline or the addresser's rating alone. Any other declined item still valid after one verified re-review becomes `disputed`. Stop reposting it, keep blocking effect until a human settles it and draft no `reply`.

For packet prior state, save drafted replies in `prior_items[].reply` with the thread's node id (`thread_id`) and first comment's numeric id (`comment_id`, both null if no thread; `review-code` never mutates forge threads). The finalizer appends `<!-- prior-item id=… classification=… head=… -->` on `fixed`, `accepted`, `obsolete`, and `still-open` replies (never write it yourself).
