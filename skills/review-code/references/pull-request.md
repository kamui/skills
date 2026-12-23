# Pull-request target

Read when the target is a pull request.

Resolve originating issues from closing references, then explicit PR-body links, user specs, then unique branch/commit references. With none, use the change description and report issue alignment unavailable; a required missing issue is an `issue-required` material question, not a stop or coverage gap alone.

Resolve repository, PR, reviewer identity, base ref/SHA, head SHA, merge-base, state, and merged state. Return `target-closed-unmerged` for a closed unmerged PR. Drafts are reviewable; a merged PR is reviewable only as a retrospective/audit review (carries retrospective Mode line, never published).

Create a private directory outside the checkout (`mktemp -d`) and fetch the PR, closing issues/comments, reviews, threads, and comments in one persisted collection against the base repository:

```sh
python3 scripts/forge_packet.py fetch --repo <owner>/<repo> --pr <pr> --dir <private-dir> [--issue <reference> ...]
```

Pass known non-closing issues as `--issue <number>` or `--issue <owner>/<repo>#<number>`. The helper paginates everything, saves responses, writes `<private-dir>/packet.json`, and prints completeness and any `gap` lines. If the fetched PR body links additional non-closing issues, run once more with only those `--issue` flags (do not refetch later). On non-zero exit, report output and stop. Save any live CI check output (e.g., `gh pr checks <pr>`) to a file in `<private-dir>`.

Compute `git merge-base <base SHA> <head SHA>` from `packet.json` (on another forge, save the smallest equivalent packet) and build the store once:
`python3 scripts/review_context.py --merge-base <merge-base> --head <head> --store <private-dir>/review-context.json` (re-reviews add `--base-ref <base> --prior-head <prior head>`).

If the packet contains any prior review, reply, or trailer-bearing comment from the reviewer identity — matching with any trailing `[bot]` stripped on both sides — this is a re-review: read [`prior-state.md`](prior-state.md) now. Treat comments without trailers as first-class evidence. The finalizer takes PR run identity (`head`, `base`, `merge-base`, `state`, `merged`, `repository_url`, `issues`, `packet_context`) from the packet and store.
