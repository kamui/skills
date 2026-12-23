# Record the review

Read for PR or re-review records, vocabularies, or forge comment repair. Author one JSON input; the finalizer derives mechanical fields, checks consistency against pinned context, and emits `record.json`, `payload.json`, `batch.json`, and `report.md`.

## What you author

`python3 scripts/render_review.py --example <pull-request|range|worktree>` prints a valid example and allowed values. Write every judged key (empty lists included) and omit fields the finalizer derives (run identity from store/packet, `supplied_inputs`, `paths`, `lineage`, file and verification coverage flags).

- **Findings:** One defect each, short imperative title, separate `trigger`/`impact`/`change` sentences, optional `source`, complete replacement. Anchor on the smallest changed range showing the defect (or file anchor; never unrelated lines). Put cross-file repair sites in `fix` with a path and optional line range. A path alone appears in `change` without a line coordinate. Inline `"proof"` on mandatory findings (`must-fix`, security, compatibility) synthesizes the `demonstrated` task.
- **Questions:** `evidence`, `why_it_matters`, `answer` (who/what settles it); no code change.
- **Summary:** Brief `intent`, `issue_fit`, `coverage`, `check_details` and optional `ambiguities` (`term`, 2+ `readings`, `applied`). Omit `coverage_gaps`. Unmet requirements need a finding or question.
- **Private record:** `requirements`, `files` (rows or `"all-reviewed"` on first full review with all diff chunks consumed), `check_evidence` (use `{"ran_at_head":"command","result":"exit and observation"}` only for your own check on the reviewed head. Otherwise supply `check`, `head` (SHA, `head` or `merge-base`), `outcome` and `reason`. Undated checks stay in prose), `verification` (`tasks`, `outstanding`, optional `carried_premises`). List supplied issues/specs in `run.specs`.

## Finalize

Pipe JSON via `--stdin` (or write `<private-dir>/composition.json`) in the reviewed repo; PRs add `--packet <packet>`, local continuations add `--prior-record <prior>`, `--export-dir <dir>` copies all five artifacts atomically:

```sh
python3 scripts/render_review.py --store <store> <private-dir>
```

On a composition validation error, repair `composition.json` and rerun (never edit generated output or drop verified findings; record an ambiguity if a validation rule contradicts instructions). If a publisher reports a malformed forge comment, repair its anchor (or use a file anchor) and finalize again. After exit 0, do not read `report.md` back or re-render.
