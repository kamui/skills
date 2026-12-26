# Record the review

Author one JSON input; the finalizer derives mechanical fields, checks consistency against pinned context, and emits `record.json`, `payload.json`, `batch.json`, and `report.md`.

## What you author

`python3 scripts/render_review.py --example <pull-request|range|worktree>` prints a valid example and allowed values. Write every judged key (empty lists included) and omit fields the finalizer derives (run identity from store/packet, `supplied_inputs`, `paths`, `lineage`, file and verification coverage flags).

- **Findings:** One defect each, short imperative title, separate `trigger`, `impact` and `change` sentences, complete replacement. Never anchor on unrelated lines. A path alone goes in `change` without lines.
- **Questions:** `evidence`, `why_it_matters`, `answer` (who/what settles it); no code change.
- **Summary:** Brief `intent`, `issue_fit`, `coverage`, `check_details` and optional `ambiguities` (`term`, 2+ `readings`, `applied`). Omit `coverage_gaps`. Qualifying unmet requirements need a finding or question.
- **Private record:** `requirements`, `files`, `check_evidence`, `verification` (`tasks`, `outstanding`, optional `carried_premises`). List supplied issues/specs in `run.specs`.

## Finalize

Pipe JSON via `--stdin` (or write `<private-dir>/composition.json`) in the reviewed repo; PRs add `--packet <packet>`, local continuations add `--prior-record <prior>`, `--export-dir <dir>` copies all five artifacts atomically:

```sh
python3 scripts/render_review.py --store <store> <private-dir>
```

Never edit generated output. Record an ambiguity when a validation rule contradicts instructions. If a publisher reports a malformed comment, repair its anchor or use a file anchor and finalize again.
