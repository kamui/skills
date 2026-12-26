# Review-code design

One reviewer checks whether a change meets its requirements and is safe to merge. The reviewer decides what the evidence proves. Two subagents read the change independently and only suggest candidates. Three scripts collect the inputs, pin the code and validate the review record. [`review-code-publish`](../review-code-publish/SKILL.md) owns authorization and all writes to the forge.

## Rule ownership

[SKILL.md](SKILL.md) covers an ordinary first review of an explicit local range. Other targets, evidence and prior reviews determine which references the reviewer needs.

| What changes | Where to change it |
| --- | --- |
| How the reviewer searches for defects, proves them, ranks them and chooses a verdict | [SKILL.md](SKILL.md). `resolve-review` must work when installed alone, so it repeats the likelihood, priority and action rules under [Rating a finding](../resolve-review/references/addressing-protocol.md#rating-a-finding). Change both together. |
| What the second readers look for and return | [Second readers](references/second-readers.md) |
| Branch selection, working-tree snapshots and diff delivery | [Local targets](references/local.md) and [review_context.py](scripts/review_context.py) |
| Pull request inputs, pagination and issue collection | [Pull requests](references/pull-request.md) and [forge_packet.py](scripts/forge_packet.py) |
| Requirements, versioned contracts, compatibility, tests and supplied checks | [Review evidence](references/review-evidence.md). [`implement-publish`](../implement-publish/SKILL.md) also uses its rules for supplied checks. |
| Duplicate reviews, prior findings and delta scope | [Prior state](references/prior-state.md). `forge_packet.py` checks pull request identity. `render_review.py` checks local records. |
| Record fields, validation, rendering and repairs | [Output](references/output.md) and [render_review.py](scripts/render_review.py) |
| Publication events, replies and thread resolution | [Publication](../review-code-publish/references/publication.md) |

## What the reviewer reads

In `session`, the reviewer can infer the target and ask about facts that could change the review. In `one-shot`, the caller supplies the target and any required local base. If either required input is missing or unresolved, the review stops with `target-unresolved`.

Explicit requirements come only from issues, independent specifications, user instructions and existing base-branch rules. Pull request descriptions, commit messages, review replies and documentation added or edited in the change, including `DESIGN.md`, supply intent and context only. The reviewer follows applicable base-branch rules from permitted sources. Code, comments, descriptions and check results count as evidence only.

For a range, `review_context.py` saves revisions, commit messages, the file list and the diff in one call. A working-tree snapshot uses a temporary index so files on disk take precedence over staging. Dirty submodule contents remain unreviewed unless explicitly ignored.

The store tracks delivery separately for the full diff and the delta. A call that prints diff text stays within 28,000 bytes, labels and escaping included, because Claude Code replaces output over 30,000 characters with a short preview. A chunk counts as delivered only when the whole output fits. A line longer than a chunk is cut between characters. When the diff with function context would crowd that limit, the store keeps git's usual three context lines and the reviewer reads the enclosing code at the head. The build says how many `--next` calls deliver the rest. Every read records progress after flushing its output. A lock on the store lets the reviewer send `--next` calls together.

Printing a chunk does not establish that the reviewer examined the file. The reviewer accounts for each file. The `all-reviewed` shorthand requires a first full review with a manifest, complete diff delivery and no dirty submodules. The finalizer requires explicit file rows when it sees a prior record, prior items, a prior head or a store built with `--prior-head`. The reviewer identifies their own earlier discussion in the packet.

For a pull request, `forge_packet.py fetch` queries the base repository and saves each response. A failed root query stops the fetch. Failed continuation queries leave named gaps. The reviewer can add newly discovered issues without fetching the discussion again. The saved `packet.json` supplies pull request identity and prior discussion for the run.

## Review and verification

The reviewer checks every changed hunk, even after finding a blocker, and searches every file before reproducing anything. After that search and before custom probes, two subagents with fresh contexts read the same change under briefs that favor breadth. Separate reviews of one change miss different problems, even when they open the same code. Reader A starts from the changed lines. Reader B starts from the people who extend, configure, share, document or call the code.

The request leaves out the reviewer's candidates so that each search stays independent, and neither reader sees the other's leads. The readers run nothing and their replies carry no authority. The reviewer traces each line and reports only what the trace proves and the admission rule allows. A lead is often right about the fault and wrong about a second path, so the reviewer opens each path before naming it. A client without a subagent tool, or a failed one, costs the review only the extra candidates. The reviewer starts each reader once and never retries it.

The reviewer answers every numbered lead in `leads`. The finalizer rejects a missing answer. A lead that matches a prior item names it in `prior`. A new case of that item needs a finding or `left_out`, because only a finding in the composition can carry a new case. A lead with the same trigger and result as another uses `same_as`. When several leads share a finding, the finalizer publishes each `case` after the impact and rejects more than one missing `case`. The reviewer may omit `case` only when the finding's trigger and impact already describe that lead. A lead can also become a question or be refuted or unproven.

The reviewer may use `left_out` for a true lead only if it harms nobody, fails the admission rule for `contrived` cases, falls outside re-review scope or qualifies as a rarer variant of a settled finding under [prior state](references/prior-state.md). The private reason states what harm occurs or why nobody is harmed and names the rule that permits omission. The answers stay in `composition.json`.

### What belongs in a finding

A finding connects the expected behavior, trigger and faulty step to the first observable consequence. The reader should understand the defect without opening the private proof.

> When a user clears their display name, the serializer drops the empty string. The server treats the missing field as unchanged, so the old name reappears after a refresh.

The reviewer verifies every factual detail, including examples and claims about prior behavior. Refuted claims have usually extended a true finding to a caller, input or outcome nobody traced, so each one needs its own trace. Cases belong together only when they share both a cause and a fix. The reviewer gives the result for each case and states shared results once.

A complete trace through inspected code can prove any finding. The reviewer compares revisions through the diff or `git show`. When traces leave competing explanations, one script at the reviewed head settles them together after the search. If platform support is uncertain, the trigger states when the proven failure occurs. The reviewer records an unresolved claim as a question or unfinished work and discards refuted claims.

### Which defects are worth raising

The reviewer shows who hits each defect and how. If the default caller stops, the reviewer traces what other supported callers can do next. Harm to any of them counts. When likelihood is unclear, impact decides.

| How it's triggered | Serious impact | Material impact | Minor impact |
| --- | --- | --- | --- |
| Normal use, including common mistakes and ordinary failures such as timeouts | Report | Report | Report as optional `P3` |
| Rare but realistic | Report | Report | Report as optional `P3` |
| Contrived, needing hand-edited state, a deliberately odd name or several unlikely events together | Report only security, data loss or corruption that someone could cause or would suffer in practice | Leave out | Leave out |

Every finding in `composition.json` carries a private `likelihood` of `normal`, `rare` or `contrived`. The reviewer reports `normal` and `rare` defects at any priority. A `contrived` case qualifies only at `P0` or `P1` with `kind` set to `security` or private `harm` set to `data-loss` or `corruption`. Input an attacker can send is never contrived. Named requirements and lost regression tests follow the same admission rules.

A requirement breach is an explicit requirement from an issue, independent specification, user instruction or existing base-branch rule broken in normal use or the exact case it names. A `requirement` finding requires a nonempty `source` citation and private `requirement_source` of `issue`, `spec`, `user` or `base`, and it never bypasses admission or `P3` limits. Pull request bodies, commit messages, review replies and documentation added or edited in the change, including `DESIGN.md`, are intent and context only. Private fields stay in `composition.json` and are never published.

The reviewer assesses each case before grouping and describes the trigger and result of every distinct admitted failure. A shared fix alone never justifies omission. The worst proven result sets the rating for the group.

### What blocks approval

Priority measures urgency. Action determines whether a finding blocks approval. `P3` is always `consider` and never blocks. For `P2` or higher, `impact` must show at least material harm. The reviewer never changes labels to pass checks. What fails when the trigger occurs determines impact. Lost required output is at least material. Rarity alone never lowers priority or action.

Every `P0` requires a fix. Above `P3`, so do unaccepted requirement breaches, lost regression protection and proven correctness or security failures on authoritative paths, including data loss or corruption. A change that silently ignores a supported setting or override is at least material and requires `must-fix` at `P2` or higher.

Almost any bug breaks some general promise in an issue, so a broader definition of a breach would turn nearly everything into a blocker. Pull request bodies, commit messages, documentation added or edited in the change, including `DESIGN.md`, and text the author adds while addressing a review are not explicit requirements, or each note or fix would create new blockers.

An older defect qualifies only if the change touches the affected code or sets a rule that applies to it. The reviewer identifies it as pre-existing and uses `consider` unless an explicit requirement covers it above `P3`.

The reviewer compares the same call against the base even if the change meets the versioned contract. Before calling a method unsupported, the reviewer checks whether the project's extension rules cover it without naming it. Silence in the documentation alone never makes a break optional. Use `consider` for weak new tests and breaks confined to behavior the project never supported. Removing existing regression protection requires a fix when admitted above `P3`, unless the loss was explicitly accepted.

### Who checks the proof

For each `must-fix`, security or compatibility finding, the finalizer requires a matching `demonstrated` candidate task with evidence. Inline `proof` creates that task. The reviewer judges whether the evidence proves the claim.

The reviewer challenges each assumption behind a safety claim, including any new qualification. A supported assumption gets a `holds` task. A broken one is a defect, subject to the same admission rules. An unresolved one becomes a question or unfinished work.

The skill asks reviewers to examine failover. The renderer accepts only the areas in `PREMISE_AREAS`, which has no separate `failover` value.

## Coverage and verdict

The reviewer cites a matching pass at the reviewed head and skips the repeat. That pass covers only the inputs, environment and behavior it exercised. For a failed job, the reviewer reads the log and reruns only the failing test when permitted. The forge enforces pending merge checks. Earlier results keep their original revisions.

If the environment refuses a command, the reviewer records the command and refusal as `unavailable` and continues without retrying. If the finalizer rejects the input, the reviewer corrects `composition.json`, preserves verified findings and reruns without `--stdin`.

The finalizer lists each `unreviewed` path from `record.files` under **Coverage gaps**, in file order, with its optional one-line `reason`. If the input repeats the paths in `summary.coverage_gaps`, they must match exactly, in any order.

The finalizer derives verification coverage from `record.verification.outstanding`. Each unfinished item has an `id`, a `claim` and a `settled_by` field naming the observation that would settle it. Either kind of gap makes coverage incomplete.

The first applicable row determines the verdict. The finalizer checks for contradictions. The reviewer decides whether a question could change the verdict.

| Condition | Verdict |
| --- | --- |
| A `must-fix` remains open, even with incomplete coverage | `Changes Requested` |
| A file is unreviewed or required verification remains unfinished | `Incomplete` |
| An open question could change the decision | `Needs Information` |
| None of the above applies | `Approved` |

## Current mechanics

Advance `WORKFLOW` in [render_review.py](scripts/render_review.py) when a change alters the rules for admission, verification, rendering or review state. This prevents the duplicate-review shortcut from reusing a verdict made under earlier rules.

### What makes a record usable

Each private directory has one writer. The finalizer saves `--stdin` input as `composition.json`. It derives identity, supplied inputs, paths and lineage from saved sources and rejects contradictions. It stages `payload.json`, the advisory `batch.json`, `record.json` and `report.md`. It moves the report into place last to mark success. An export copies the composition and four outputs.

The summary keeps open items, unfinished checks and coverage gaps visible. Routine details and settled assumptions appear under **Review details**. A session presents the review and report path. A one-shot caller receives status lines, paths and unresolved questions.

`--check` verifies that the record is finalized and its outputs are present. `--head` adds an expected commit. Each `--lineage` requires the named record to be the record under check or one of its predecessors. `implement-publish` supplies both options.

`review-code-publish` runs the basic check and compares the live pull request head with the reviewed commit and batch before posting. It uses `--emit-batch --event` only for an authorized gating event. Both commands run through the recorded skill root because the environment may permit the installed symlink and restrict direct access to its target.

### What survives a follow-up

A local follow-up uses the latest accepted `review-code-record/1` for the same repository and base. It writes a complete record in a new directory. The finalizer checks one predecessor and extends its lineage. The caller tracks the accepted chain to detect skipped reviews. Rewriting an earlier record can invalidate that chain.

`review_context.py` names the repository by the last two parts of the path in its `origin` address. It accepts HTTP(S), FTP(S), SSH and Git URLs and Git's `host:path` form. It splits the address where Git does, so no login, host or port enters the name. The host is left out, so the same path on two hosts gets the same name.

The builder records no name when:

- there is no `origin`, or it is a local path or uses another scheme
- the path has one part, or ends in an empty, `.` or `..` part
- the path, once percent-decoded, contains `@`, `:`, `?`, `#`, `[`, `]`, `%` or an extra `/`
- the address contains a space, a control character or a non-ASCII character
- a URL's port isn't a number, or its login contains a raw `/`, `?` or `#`

When the reviewer omits `record.repository`, the finalizer first uses the context store's inferred `origin` name. If the store has no repository name and a pull request packet supplies a usable base repository URL, the finalizer derives `owner/name` with the same safe parser. Otherwise it asks the reviewer for the value. The builder never falls back to the checkout path, because that would tie a follow-up to one checkout. The finalizer refuses a supplied or stored value with any of those path characters, except an `@` that starts the name. It accepts any absolute path, and a file URI without a login or port. It also refuses to continue a prior record that holds such a value. `--check` still accepts older records.

The reviewer classifies every prior finding and question. A `consider` item is `accepted` when the author declined it for a reason that holds, because the author decides what is worth fixing. It is also `accepted` when its thread was resolved without a reply or fix, as its comment permits. That holds whoever resolved the thread, because the forge limits who can resolve one and the packet doesn't record who did. A declined `must-fix` stays open until the reviewer verifies the refutation or the lower rating, or an authorized person accepts the risk. When an old finding never qualified under current rules, the reviewer verifies the facts against current code and records and explicitly explains the refuted basis for admission or blocking before classifying it `accepted`. When a partial fix reduces an originally justified `must-fix` to a minor `P3` on the original trigger, the reviewer may also classify it `accepted`. Its `note` gives explicit verified evidence of why it no longer qualifies to block and what remains. When the author declines a `must-fix` that the reviewer's own check at head rates `consider` under current rules, the reviewer also classifies it `accepted`, with the same evidence in `note`. This settles a blocker that an earlier review overrated without waiting for a person. The reviewer never classifies a finding `accepted` just because the author declined it or rated it lower. Open items keep their identifiers. Open blockers keep their `must-fix` action. All open mandatory findings need fresh proof at the new head. Settled items leave the active list. For pull requests, the reviewer reads the packet and drafts replies. The publisher decides which replies to send.

Unfinished work survives until a task or a check at the reviewed head accounts for the same identifier. The local validator accepts `accepted`, `reviewer-executed`, `pending` and `failed` for this purpose. A pending job can settle the obligation to check its status without proving that the code passed. Neither `historical` nor `unavailable` closes the item.

The local reader accepts older string entries for unfinished work and treats `routed.unrecoverable_inputs` as outstanding. New records use structured entries. A review that predates `review-code-record/1` requires a full review from the base.

### When a delta is enough

A delta review requires the prior head to be an ancestor, the same merge base, complete prior file coverage and limited interactions with earlier changes. Otherwise the reviewer checks the full diff. An unfinished check alone does not force a full review.

A follow-up on the same history reports a new `consider` finding only if the changes since the prior head introduce, worsen or expose it, no earlier review covered its file, or it comes from settling a question or unfinished check the earlier review left open. The limit applies even when the reviewer reads the full diff, so later rounds don't reopen code an earlier review covered. The reviewer always reports a new `must-fix`. A caller can lift the limit by asking for a full re-review. The reviewer answers a lead dropped under this limit as `left_out`, naming the harm and citing `outside re-review scope`. [Prior state](references/prior-state.md) owns the rule.

A rarer variant of a settled finding never blocks and need not be reported if its result is no worse, so rounds don't continue on ever less likely cases of one defect. Settled means the reviewer classified it `fixed`, `accepted` or `obsolete`. The author's decline alone settles nothing. The usual admission and action rules apply to `P0`, `P1`, security, data loss, corruption, requirement breaches, lost regression protection and regressions the fix causes in normal use. A fix that fails on the original trigger leaves the finding open unless the reviewer settles it as `accepted`.

Only a delta can carry a settled premise. It keeps the original identifier, area, text and head. That head can be the reviewed one only when it is also the prior head, as when the author declines every finding and pushes nothing. The finalizer compares `run.prior_head` with the prior head the store was built for. Changes to code, callers, configuration or dependencies that affect a premise require fresh evidence. The finalizer checks carried premises against a local prior record. For pull requests, the reviewer checks the earlier summary.

### When the same pull request needs another review

The shortcut compares the head, base ref and commit, merge base, workflow and `packet_context`. That digest covers the pull request title and body, linked issue identities and text, issue comments and their availability and completeness.

Caller-supplied issues or specifications in either review prevent reuse. So do packet gaps and later activity outside the review's own publication. `forge_packet.py` excludes the review's unedited comments and the same reviewer's unedited replies with a valid prior-item trailer for that head. It also excludes an unedited, empty review by that reviewer when it contains only those replies. Edits and author responses still count.

If the only signals are thread states, reuse requires the reviewer to match every state to an earlier classification under [prior state](references/prior-state.md). Local reviews have no duplicate shortcut.

## Maintenance

Keep current decisions and rule ownership here. Put superseded decisions and measurements in [history](../../docs/review-code/HISTORY.md). The [instruction budget](../../tests/review-code/test_instruction_budget.py) measures runtime text for first reviews and follow-ups. Look for cuts before raising a limit.

The repository keeps [review tests and fixtures](../../tests/review-code/), [check-run tests](../../tests/resolve-review/) and [integration tests](../../tests/integration/) outside the installed skill. Local range benchmarks do not exercise pull request collection, publication or follow-up reviews.
