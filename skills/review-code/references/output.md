# Record the review

Author one JSON input. The finalizer builds findings and questions from the recorded candidates, derives mechanical fields, checks consistency against pinned context, and emits `record.json`, `payload.json`, `batch.json`, and `report.md`.

## What you author

`python3 scripts/render_review.py --example <pull-request|range|worktree>` prints a valid example and allowed values. Write every judged key (empty lists included) and omit fields the finalizer derives (run identity from store/packet, `supplied_inputs`, `paths`, `lineage`, file and verification coverage flags).

- **Decisions:** The finalizer derives each id, title and anchor from the candidate. `keep` and `question` may set `id`, or `at` as `path:start-end`, the smallest changed range showing the defect. `keep` may set `source` and `fix_at`, a repair site elsewhere as `path` or `path:start-end`.
- **Summary:** Brief `intent`, `issue_fit`, `coverage`, `check_details` and optional `ambiguities` (`term`, 2+ `readings`, `applied`). Omit `coverage_gaps`. Qualifying unmet requirements need a finding or question.
- **Private record:** `requirements`, `files`, `check_evidence`, `verification` (`tasks`, `outstanding`, optional `carried_premises`). List supplied issues/specs in `run.specs`.

## Finalize

Pipe JSON via `--stdin` in the reviewed repo; PRs add `--packet <packet>`, local continuations add `--prior-record <prior>`, `--export-dir <dir>` copies all five artifacts atomically:

```sh
python3 scripts/render_review.py --store <store> <private-dir>
```

Never edit generated output. Record an ambiguity when a validation rule contradicts instructions. If a publisher reports a malformed comment, repair its `at` or give the path alone and finalize again.
