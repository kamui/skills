# Re-review and prior state

Read when a PR packet holds prior state from the reviewer identity (matching with trailing `[bot]` stripped on both sides), or a local target supplies `prior_record`. PRs take prior state only from the persisted packet (never refetch); local targets take it only from `prior_record`. Preserve stable ids and prior trailers.

## Packet prior state and duplicate-review shortcut

From the persisted packet, record the reviewer identity's prior reviewed heads (`head=` in the run trailer -> `--prior-head`), stable ids, and unresolved items. `python3 scripts/forge_packet.py later-state packet.json --review <id>` lists activity created/edited after a review plus `thread-state` lines for threads whose resolved state cannot be assumed unchanged.

Return `duplicate-review` (existing URL; rerun with shortcut `off` only on request) only when `python3 scripts/forge_packet.py shortcut packet.json --review <id> --merge-base <merge-base> --supplied-inputs <yes|no>` permits it. It checks head, base ref/SHA, merge-base, `workflow`, `packet_context`, and `supplied_inputs=no` in both runs (legacy `context=` trailers never qualify), then prints `later-state` lines (new/edited PR, issue, review, comment, or reply other than that review's own unedited publication; packet gaps; unsettled thread states). Exit 0 permits the shortcut; exit 1 permits it only if every printed line is a `thread-state` line you match to that review's own prior-item classification (`resolved` <-> `fixed`/`accepted`/`obsolete`; `unresolved` <-> `not-fixed`/open) and record. Any other line, unmatched thread, or truncated packet defeats it.

## Delta scope and carrying state

Inspect `delta-conditions`, `delta-manifest`, and `delta-overlap` from the single `--prior-head` store build. Review `delta-diff` (`--section delta-diff`) when all hold: `ancestor: yes`, `merge-base-unchanged: yes`, prior trailer has `files=complete` (or `coverage=complete` if no `files` key), and `delta-overlap` shows bounded interactions. Otherwise review the full diff and record the failed condition. Choose the scope first, then start the search with `--from <store> --brief A`. Always widen a delta review to: (a) the full enclosing range at head when a delta hunk overlaps an open prior finding, and (b) full review of any prior `Coverage gaps` path.

Carry every unresolved item and classify it. Open the code each one names at the head. Answer a candidate that repeats a prior item with `{"prior": "<id>"}`. Keep each prior `Unfinished verification` item in `outstanding` until a task or exact-head check settles it. Copy unchanged settled premises from the prior summary (`Settled premises`) into `record.verification.carried_premises` (`id`, `area`, `premise`, `head`); re-challenge any premise affected by the delta, callers, config, or dependencies, and any premise not previously settled.

## Local `prior_record`

Continue a local finalized `review-code-record/1` in a new private directory (leave prior untouched), building the store with `--base-ref <base> --prior-head <prior head>` (delta requires no prior `unreviewed` file) and finalizing with `--prior-record <prior>`:

1. **Classify** every rendered prior finding/question in `prior_items` (`action`, `classification`, decisive `note`; recheck claimed fixes at head; `reply`/`thread_id`/`comment_id` stay null).
2. **Carry open items:** record each `still-open`, `not-verifiable`, and `disputed` item as a candidate and give its answer (`keep` or `question`) the prior `id` (`must-fix` stays `must-fix`); never re-render `fixed`, `accepted`, or `obsolete` (new defects take new ids).
3. **Prove again:** an open mandatory finding, changed mandatory claim, new mandatory candidate, or uncarried premise needs fresh proof at head (or stays `outstanding`).
4. **Keep state:** prior `outstanding` survives until a task or exact-head check settles it. Pre-`review-code-record/1` records are not prior records: review head in full without `--prior-record` and cite the earlier record in Coverage.

## Replies and classification

Read replies as prose first (agent replies may carry `<!-- reply to=<id> disposition=<disposition> head=<sha> -->`; never require or add trailers for humans) and verify against current code. Classify each prior item as `fixed`, `accepted` (technical refutation verified or authorized human accepted residual risk — author `declined` alone is not acceptance), `obsolete`, `still-open`, or `not-verifiable`. A declined item remaining valid after one verified re-review becomes `disputed` (stop reposting, keep blocking effect until a human settles it, draft no `reply`).

For packet prior state, save drafted replies in `prior_items[].reply` with the thread's node id (`thread_id`) and first comment's numeric id (`comment_id`, both null if no thread; `review-code` never mutates forge threads). The finalizer validates ids against `--packet`, keeps them out of `payload.json`, and appends `<!-- prior-item id=… classification=… head=… -->` on `fixed`, `accepted`, `obsolete`, and `still-open` replies (never write it yourself; `not-verifiable` carries none).
