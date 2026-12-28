# Skipped checks

Record each `auto` skip once in `record.check_evidence`. Redact sensitive values even in private fields.

```json
{"check":"migration","head":"head","outcome":"skipped","command":"make migrate","unverified":"migration rollback","reason":"The setup uses a live database.","rerun":"Point the fixture at a disposable local database first."}
```

Leave these skips out of `summary.check_details`. The finalizer adds `unverified` and `reason` to Checks. Give only the gap and a safe explanation. Keep commands, private paths and rerun guidance out of all public text, including `settled_by`.

If the code looks malicious, write "Do not run" in `rerun` and assess it under the usual finding rules. Never suggest running it.

A skip never counts as a pass or settles earlier work. If another rule requires the missing evidence, add it to `verification.outstanding` with a public id. Name the observation that would settle it in `settled_by`.
