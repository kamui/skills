# Pull-request target

Read when the target is a pull request.

Resolve originating issues from closing references, then other explicit PR-body links, user-supplied issues/specs, then unique branch or commit references. Use every clearly relevant issue. With none, use the change description and report issue alignment unavailable; a required missing issue is an `issue-required` material question, not a stop or coverage gap alone.

Resolve the repository, pull request, reviewer identity, base ref and SHA, head SHA, merge-base, state, and merged state. Return `target-closed-unmerged` when the target is closed without merge: it is abandoned or rejected. Invocation permits reviewing a draft. A merged pull request is reviewable only when invoked as a retrospective or audit review; its record carries the retrospective Mode line, and `review-code` never publishes.

Before the fetch, create the pull-request private directory outside the working tree with `mktemp -d`, never a predictable shared path; context construction reuses it. Fetch the pull request, its closing issues with their comments, and its reviews, review threads, and comments as **one persisted logical collection**, running in the reviewed repository against the pull request's base repository:

```sh
python3 scripts/forge_packet.py fetch --repo <owner>/<repo> --pr <pr> --dir <private-dir> [--issue <reference> ...]
```

Pass each explicitly referenced non-closing issue from the resolution order above that you already know, such as a user-supplied issue or a unique branch or commit reference, as `--issue <number>` or `--issue <owner>/<repo>#<number>`; one already among the closing issues is skipped. The helper follows every connection to its last page, saves each response, and writes `<private-dir>/packet.json`, the private record's forge section. It prints the packet's path, whether it is complete, and one `gap` line for every connection that did not finish. When the packet's pull-request body links further non-closing issues, run the same command once more with only those `--issue` values: it fetches just those and rewrites `packet.json`. Do not fetch these again later. On a non-zero exit, report its output and stop the step.

When inspection reads current CI for the pushed head, such as with `gh pr checks <pr>`, save its output to a new file in `<private-dir>`.

Compute the merge-base locally with `git merge-base <base SHA> <head SHA>` from the packet's `pr`; the forge does not return it. On another forge, make the equivalent smallest set of calls and save them as the same packet. Build the context store once in the same directory with `python3 scripts/review_context.py --merge-base <merge-base> --head <head> --store <private-dir>/review-context.json`; a re-review adds `--base-ref <base> --prior-head <prior head>`.

When the packet holds any prior review, reply, or trailer-bearing comment from the reviewer identity, this run is a re-review. Match that identity with a trailing `[bot]` ignored on both sides: this packet's `author{login}` omits the `[bot]` suffix that the same app's REST records carry, so an unnormalized compare makes every app re-review look like a first review. On a match: read [`prior-state.md`](prior-state.md) now and record the prior state it names. Treat comments without trailers as first-class evidence. The packet and store pin `head`, `base`, `merge-base`, `state`, `merged`, and the base repository URL that coordinate links resolve under as the run identity, and the finalizer takes them from there.
