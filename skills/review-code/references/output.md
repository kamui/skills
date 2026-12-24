# Record the review

Read for PR or re-review records, vocabularies, or forge comment repair. Author one JSON input. The finalizer builds findings and questions from the recorded candidates, derives mechanical fields, checks consistency against pinned context, and emits `record.json`, `payload.json`, `batch.json`, and `report.md`.

## What you author

`python3 scripts/render_review.py --example <pull-request|range|worktree>` prints a valid example and allowed values. Write every judged key (empty lists included) and omit fields the finalizer derives (run identity from store/packet, `supplied_inputs`, `paths`, `lineage`, file and verification coverage flags).

- **Decisions:** One answer per recorded candidate, `keep`, `question`, `same_as`, `prior` or `drop`. The finalizer derives the id, title and anchor from the candidate. `keep` and `question` may set `trigger`, `result`, `title`, `at` (`path:start-end`, the smallest changed range showing the defect) or `id`. `keep` may also set `fix`, `source` and `fix_at`, a repair site elsewhere as `path` or `path:start-end`. Either needs `holds` when its final text has a flagged word. `seen` and `trace` become the `demonstrated` task that `must-fix`, security and compatibility findings need.
- **New failures:** Record a line with `review_context.py --from <store> --record B`, then answer it.
- **Summary:** Brief `intent`, `issue_fit`, `coverage`, `check_details` and optional `ambiguities` (`term`, 2+ `readings`, `applied`). Omit `coverage_gaps`. Unmet requirements need a finding or question.
- **Private record:** `requirements`, `files` (rows or `"all-reviewed"` on first full review with all diff chunks consumed), `check_evidence`, `verification` (`tasks`, `outstanding`, optional `carried_premises`). List supplied issues/specs in `run.specs`.

## Finalize

Pipe JSON via `--stdin` in the reviewed repo; PRs add `--packet <packet>`, local continuations add `--prior-record <prior>`, `--export-dir <dir>` copies all five artifacts atomically:

```sh
python3 scripts/render_review.py --store <store> <private-dir>
```

`--stdin` saves the input as `decisions.json`, and `composition.json` is built from it. On a validation error, repair `decisions.json` and rerun (never edit generated output or drop verified findings; record an ambiguity if a validation rule contradicts instructions). If a publisher reports a malformed forge comment, repair its `at` (or give the path alone) and finalize again. After exit 0, do not read `report.md` back or re-render.
