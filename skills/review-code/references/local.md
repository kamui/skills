# Range or working-tree target

Read when inferring a branch base, reviewing a working tree, or resolving local issues. Local targets have no forge packet or posting identity and are always first reviews unless `prior_record` is supplied.

## Resolve and pin

- **Range:** A named ref, `<base>...<head>`, `<base>..<head>`, or "since X" — interpret both separators as a merge-base diff (single ref uses `HEAD` as head). Unresolved ref/merge-base returns `target-unresolved`; never review another ref. A range on a dirty tree notes "uncommitted changes not reviewed" in Coverage.
- **Working tree:** Selected by explicit working-tree request, or a session prompt naming nothing or "my changes". In `session`, state before snapshotting that tracked changes and non-ignored untracked files are included and take scope directives (confirm target on a bare dirty-tree prompt; unanswered stops as `target-unresolved`). In `one-shot`, target and base must be explicit up front; a bare invocation returns `target-unresolved` without snapshotting.
- **Base order (branch or working tree):** (1) caller's explicit base (required on detached HEAD; else ask in session / `target-unresolved` in one-shot), (2) open PR base via `gh pr view <branch> --json state,baseRefName,url` (`OPEN` only; record URL as base source, never fetch its packet or substitute pushed head), (3) remote default branch, then `origin/HEAD`. For a short base branch name, prefer `origin/<base>` over local `<base>` (keep explicit SHAs/full refs exact). If current branch is the base branch, base is real `HEAD` (uncommitted changes only). Failed optional lookup falls through; unresolvable base asks in session / returns `target-unresolved` in one-shot.

## Snapshot and context

Create a private directory outside the checkout with `mktemp -d`. For an explicit range, run:
```sh
python3 scripts/review_context.py --base <base> --head <head> --store <private-dir>/review-context.json
```
For a working tree (unborn `HEAD` returns `snapshot-failed`), run once:
```sh
python3 scripts/review_context.py --worktree --base <base> --store <private-dir>/review-context.json
```
Retain the store and do not rebuild. Non-zero exit returns `snapshot-failed` if named by snapshotting, else `script-failure`. An empty working-tree manifest with no dirty submodules returns `nothing-to-review` (an empty explicit range still produces a record). Snapshots leave index, refs, and working files intact (working files win over staging); dirty submodule content is unreviewed and goes in `outstanding` unless explicitly ignored.

## Issues and record inputs

Cite real commit messages (`source_head` for snapshots, never snapshot commits) as `commit-<sha7>/"<quoted>"`; uncommitted changes supply no description. Resolve issues from user specs, then unique branch/commit references (`docs/agents/issue-tracker.md` when present); a required missing issue is an `issue-required` material question. Omit `repository_url` on local targets so coordinates stay code spans; retain base source / base-inference PR URL in Coverage prose.
