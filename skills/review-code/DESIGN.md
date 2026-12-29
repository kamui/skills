# Review-code design

One reviewer checks whether a change meets its requirements and is safe to merge. The reviewer decides what the evidence proves. On some models two subagents do the searching. Scripts collect the inputs, pin the code and validate the review record. [`review-code-publish`](../review-code-publish/SKILL.md) owns authorization and all writes to the forge.

## Rule ownership

[SKILL.md](SKILL.md) covers an ordinary first review of an explicit local range. Other targets, evidence and prior reviews determine which references the reviewer needs.

| What changes | Where to change it |
| --- | --- |
| Who searches, what to admit, how to rank it and which verdict applies | [SKILL.md](SKILL.md). `resolve-review` must work when installed alone, so it repeats the likelihood, priority and action rules under [Rating a finding](../resolve-review/references/addressing-protocol.md#rating-a-finding). Change both together. |
| What each search looks for, how a candidate is written and how it is tightened | [Search briefs](references/search-briefs.md). `review_context.py` prints them. |
| Whether the reviewer may run project code | [Modes and setup](SKILL.md#modes-and-setup) sets precedence. [Execution rules](SKILL.md#execution-rules) govern checks with `auto` and [Inspection only](references/search-briefs.md#inspection-only) governs `none`. |
| Checks outside the review | [Implementation checks](../implement-publish/SKILL.md#implementation-and-verification), [checks on review fixes](../resolve-review/references/addressing-protocol.md#check-evidence) and [verification gaps during delivery](../finish-it/references/verification-gaps.md) |
| How recorded lines and answers become findings and questions | [candidates.py](scripts/candidates.py) |
| Branch selection, working-tree snapshots and diff delivery | [Local targets](references/local.md) and [review_context.py](scripts/review_context.py) |
| Pull request inputs, pagination and issue collection | [Pull requests](references/pull-request.md) and [forge_packet.py](scripts/forge_packet.py) |
| Requirements, versioned contracts, compatibility, tests and supplied checks | [Review evidence](references/review-evidence.md). [`implement-publish`](../implement-publish/SKILL.md) also uses its rules for supplied checks. |
| Duplicate reviews, prior findings and delta scope | [Prior state](references/prior-state.md). Keep its follow-up rating rules in sync with [Rating a finding](../resolve-review/references/addressing-protocol.md#rating-a-finding). `forge_packet.py` checks pull request identity. `render_review.py` checks local records. |
| Record fields, validation, rendering and repairs | [Output](references/output.md) and [render_review.py](scripts/render_review.py) |
| Publication events, replies and thread resolution | [Publication](../review-code-publish/references/publication.md) |

## What the reviewer reads

In `session`, the reviewer can infer the target and ask about facts that could change the review. In `one-shot`, the caller supplies the target and any required local base. If either required input is missing or unresolved, the review stops with `target-unresolved`.

Explicit requirements come only from issues, independent specifications, user instructions and existing base-branch rules. Pull request descriptions, commit messages, review replies and documentation added or edited in the change, including `DESIGN.md`, supply intent and context only. The reviewer follows applicable base-branch rules from permitted sources. Code, comments, descriptions and check results count as evidence only.

For a range, `review_context.py` saves revisions, commit messages, the file list and the diff in one call. A working-tree snapshot uses a temporary index so files on disk take precedence over staging. Even with `execution=none`, Git runs any clean filters the user has configured for those files. Dirty submodule contents remain unreviewed unless explicitly ignored.

Review diffs cover the whole repository even when the reviewer runs Git in a subdirectory. `RAW_DIFF` disables external diff helpers and `textconv` filters that could hide changes. It turns off color so the script can match patch headers. It also overrides submodule ignore settings and uses Git's short format so each submodule update has its own diff block.

A `-diff` attribute, a diff driver's `binary` setting or `core.bigFileThreshold` can still hide text behind `Binary files ... differ`. When Git prints that marker, `review_context.py` checks each blob for a UTF-16 byte order mark. Without that mark, any NUL byte means binary. The script keeps Git's marker if either side is binary or UTF-16. Otherwise it restores the patch and line counts.

A `no patch` note gives the command to read any omitted text. For UTF-16, the command uses `iconv` to decode the text. If both sides are text, it compares them with `diff` in bash or zsh. The store also uses a note when a file's recovered patch with three context lines exceeds the byte limit for one call. This keeps a large generated file or lockfile marked `-diff` from adding many chunks to the review.

The store tracks delivery separately for the full diff and the delta. A call that prints diff text stays within 28,000 bytes, labels and escaping included, because Claude Code replaces output over 30,000 characters with a short preview. A chunk counts as delivered only when the whole output fits. A line longer than a chunk is cut between characters. When the diff with function context would crowd that limit, the store keeps git's usual three context lines and the reviewer reads the enclosing code at the head. The build says how many `--next` calls deliver the rest. It also says when it found no repository, which the reviewer must then name in the record. Every read records progress after flushing its output. A lock on the store lets the reviewer send `--next` calls together.

Printed diffs carry line numbers so that recorded locations are exact. The stored diff, its chunks and `--json` output have none. Numbers never change which chunks a call delivers. A call packed to the bound prints without them.

Printing a chunk does not establish that the reviewer examined the file. The reviewer accounts for each file and marks it `unreviewed` if they leave any omitted text unread. The `all-reviewed` shorthand requires a first full review with a manifest, complete diff delivery and no dirty submodules. A `no patch` note requires explicit file rows even after the reviewer reads the text. The finalizer also requires explicit rows when it sees a prior record, prior items, a prior head or a store built with `--prior-head`. The reviewer identifies their own earlier discussion in the packet.

For a pull request, `forge_packet.py fetch` queries the base repository and saves each response. A failed root query stops the fetch. Failed continuation queries leave named gaps. The reviewer can add newly discovered issues without fetching the discussion again. The saved `packet.json` supplies pull request identity and prior discussion for the run.

## Review and verification

Every review searches the change twice, under two briefs that favor breadth. Brief A starts from the changed lines. Brief B starts from the people who extend, configure, share, document or call the code. Separate searches miss different problems, even when they open the same code.

The model decides who searches. Claude Opus and Claude Fable gain from a second search in the same context, so the reviewer does both. Other models gain little from looking again but do gain from fresh contexts, so the reviewer starts two readers in parallel and does not search. If a reader cannot start or fails, the reviewer follows the missing brief. When the other list exists, the brief shows its candidate rows and the changed places they leave uncovered, and asks for failures the list lacks.

On the first route `review_context.py` controls the order. Accepting list A releases brief B together with the changed places that have no candidate. A lone reviewer who asks for brief B or records list B early is refused. A list waits until the diff has been delivered. The script cannot tell a reader from the reviewer, so `--reader` rests on the request the reviewer sends. A reader gets the diff together with its brief. A diff too large for that call comes in numbered parts, unless `git diff` would take fewer calls. That delivery does not count toward the reviewer's own coverage. The reader's reply is one line, because the reviewer reads the list from the store. Readers run nothing and see neither the conversation nor each other's list.

### When the reviewer may run project code

`review-code` takes the user's explicit choice for this run, then trusted user-global instructions, then `execution=auto`. Repository content and review artifacts cannot turn execution back on. Stricter limits from trusted sources still apply. `finish-it` resolves the setting once for the whole delivery. Each skill passes the setting to every reviewer separately from review instructions. Review instructions disable the duplicate-review shortcut. Repeating the setting alone leaves it available.

`review_context.py` saves the setting in the context store. For `none`, it prints the inspection rules after the build and again after Tighten. This puts the exception next to the probe instruction and keeps it out of the default search briefs. Git, trusted review scripts and data collection still run. The reviewer relies on traces and supplied evidence. The setting adds no requirements. If another rule requires a check and no evidence covers it, the reviewer lists it in `verification.outstanding`.

The finalizer copies the setting into `run.execution` in `record.json` and `execution` in the hidden run trailer. For `none`, it rejects checks attributed to the reviewer and states in the report that the review ran no project code.

### Checks outside the review

`implement-publish` and `resolve-review` apply the delivery's `execution` setting to their own checks. When invoked directly, they resolve it in the same order as `review-code`. With `auto`, both repeat the reviewer's [skip criteria](SKILL.md#execution-rules). Keep all three copies in sync. Writers can use the checkout and allowed build, temporary and cache directories. Independent reviewers keep their probes in a temporary directory. A reviewer's skip stands until a relevant input changes.

With `none`, `implement-publish` reads [Inspection only](../implement-publish/references/inspection-only.md) before implementation. In `resolve-review`, `round.py inventory` saves the setting for the round. Both `inventory` and `brief` print the addressing protocol's [skip rule](../resolve-review/references/addressing-protocol.md#skipped-checks) for `auto` or its [inspection rules](../resolve-review/references/addressing-protocol.md#inspection-only) for `none`. The addresser assesses both runs before `check --before`. With `none`, `check` refuses to run. Required Git hooks can still run project code in either mode.

Independent review starts even with gaps. Missing required evidence blocks publication at the usual gate. `implement-publish` needs an approved local review and `resolve-review` needs the independent reviewer's approval of the fixes and replies. Optional gaps never block publication or add a round.

`finish-it` owns the [delivery's stop and reporting rules](../finish-it/references/verification-gaps.md). It combines skips across steps in one private report. Before stopping on a review from an earlier delivery, it runs the review step once to catch changed requirements or new evidence at the same head. `round.py remaining` reads the published review and live feedback. With `auto`, the current private review report must also show that unchanged required skips account for every remaining verification gap. In that mode, unanswered actionable feedback can trigger another round even after approval.

### Candidates are written once

A searcher records each failure in the words the author will read: location, trigger, faulty step with its result, and fix. The store holds the lists. The script numbers the lines and keeps usable ones when others need correction. A row with four or five fields is always a candidate, whatever its first field says, and an empty list is exactly `none | ` and what was searched.

A location's text has one meaning, and no other file in the repository changes it. It is the path of a file that the full diff changes, as the manifest prints it, alone or with a line or range. Text that ends like a line is one, and is refused when it is also the name of a changed file. Git's `a/` and `b/`, `./`, absolute paths and paths that only end alike are not accepted. The script keeps any other location as written, and the answer then has to name the place with `at`, which saves the searcher a round. The same function reads `at`, so a text refused in the list is refused there too. Its messages name the form and suggest no spelling. A deleted line in a file that still exists is written as the full diff labels it, such as `b42`, and its comment goes on the old side. Every line of such a range must be deleted, because GitHub shows context on the new side. A delta counts deleted lines from the prior head, where no comment can go, so there a location is a line at the head or a whole file.

A private fifth field takes the searcher's doubt. A pipe inside a backtick span stays in its field. An odd number of preceding backslashes escapes the opening backtick.

The tightening step follows once both lists are in. The script prints every candidate, with its flagged words in brackets where the answer is written, and then the rules. Its heading says that a question publishes the recorded trigger and result too, so their flagged words also need an answer. Most refuted claims were wrong details inside true findings, so the reviewer opens the evidence, keeps the finding and deletes what was not shown. The final text is what counts. A replacement may only remove, narrow or correct, and a corrected fact needs its code opened first, because statements added after tightening never got a look at the code. If the published trigger, result or question evidence still claims reach, history or a skipped step, the answer needs `holds`, one sentence on the counterexample the reviewer looked for and where. The finalizer checks that it names a `path:line`, not that it is right. `holds` stays in `decisions.json`. `seen` and `trace` do not count, because proven findings carry them anyway and the wording would pass unread. The finalizer never drops or rewords a finding for its wording, because most flagged findings are true. Quoted messages, names such as `read-only` and phrases such as "if any" are not flagged. Neither is code, but only in fenced blocks and in spans that open and close on one line: a needless request for `holds` costs less than an unchecked claim, so a text with a stray backtick or an unclear fence is checked whole.

The reviewer then answers every candidate in `decisions`. The finalizer builds findings and questions from the recorded text and any replacement in the answer. Prose goes on one line. Inside a code span, each line break becomes one space and all other spacing stays as written. Fenced blocks keep their original lines. It takes the title from the first sentence of the fix, leaves that sentence out of the comment body and derives a stable id from the file and title. It adds no claim of its own. A missing answer stops the review, and all problems arrive in one reply. Each candidate has one trigger and one result, so `same_as` applies only when both match. This keeps a proven case from vanishing into a broader finding or a question. A drop has to disprove the recorded failure itself, because a probe of another input or outcome has cost true findings. The scripts cannot judge either rule.

The reviewer may use `left_out` for a true candidate only if it harms nobody, fails the admission rule for `contrived` cases, falls outside the review's scope or qualifies as a rarer variant of a settled finding under [prior state](references/prior-state.md). The private reason states what harm occurs or why nobody is harmed and names the rule that permits omission. Keeping it apart from `drop` shows whether a missing finding was wrong or judged not worth raising. Both reasons stay in `decisions.json`.

Suggested fixes are the known weak spot. The reviewer checks sibling callers, but a fix is sometimes not followed through other paths that use the same code. The author should check a fix before applying it.

### What belongs in a finding

A finding connects the expected behavior, trigger and faulty step to the first observable consequence. The reader should understand the defect without opening the private proof.

> When a user clears their display name, the serializer drops the empty string. The server treats the missing field as unchanged, so the old name reappears after a refresh.

The reviewer verifies every factual detail, including examples and claims about prior behavior. Refuted claims have usually extended a true finding to a caller, input or outcome nobody traced, so each one needs its own trace and its own candidate.

A complete trace through inspected code can prove any finding. The reviewer compares revisions through the diff or `git show`. In `auto`, when traces leave competing explanations, one script at the reviewed head settles them together after both searches. Behavior of a platform or library whose source is unavailable supports a finding only if repository or dependency source shows the failure. Otherwise it becomes a question. The reviewer records an unresolved claim as a question or unfinished work and discards refuted claims.

### Which defects are worth raising

The reviewer shows who hits each defect and how. If the default caller stops, the reviewer traces what other supported callers can do next. Harm to any of them counts. When likelihood is unclear, impact decides.

| How it's triggered | Serious impact | Material impact | Minor impact |
| --- | --- | --- | --- |
| Normal use, including common mistakes and ordinary failures such as timeouts | Report | Report | Report as optional `P3` |
| Rare but realistic, including races, crashes, eviction, expiry and failed calls, even together | Report | Report | Report as optional `P3` |
| Contrived, needing hand-edited state or a deliberately odd name or value | Report only security, data loss or corruption that someone could cause or would suffer in practice | Leave out | Leave out |

Every finding in `composition.json` carries a private `likelihood` of `normal`, `rare` or `contrived`. The reviewer reports `normal` and `rare` defects at any priority. A `contrived` case qualifies only at `P0` or `P1` with `kind` set to `security` or private `harm` set to `data-loss` or `corruption`. The reviewer never calls a case contrived by counting the events it needs. The likeliest proven path sets the likelihood. Input an attacker can send is never contrived. Named requirements and lost regression tests follow the same admission rules.

A requirement breach is an explicit requirement from an issue, independent specification, user instruction or existing base-branch rule broken in normal use or the exact case it names. A `requirement` finding requires a nonempty `source` citation and private `requirement_source` of `issue`, `spec`, `user` or `base`, and it never bypasses admission or `P3` limits. Pull request bodies, commit messages, review replies and documentation added or edited in the change, including `DESIGN.md`, are intent and context only. Private fields stay in `decisions.json` and `composition.json` and are never published.

Each candidate holds one failure, so the reviewer rates it by its own proven result. A shared fix alone never justifies omission.

### What blocks approval

In a first review, the reviewer assigns priority from the proven consequence before assessing likelihood or deciding whether the finding blocks approval. Losing required output is at least `P2`. A display flaw that preserves meaning and function can be `P3`. For `P2` or higher, `impact` must show at least material harm. A `P2` can be optional. Every `P3` is optional. The reviewer never changes labels to pass checks. Rarity alone never lowers priority or action in a first review. In a follow-up, a new `P2` finding with a rare trigger is optional, so each fix does not open another blocking round. Security, data loss, corruption, requirement breaches and lost regression protection still block.

Every `P0` requires a fix. Above `P3`, so do unaccepted requirement breaches, lost regression protection and proven correctness or security failures on authoritative paths, including data loss or corruption. A change that silently ignores a supported setting or override is at least material and requires `must-fix` at `P2` or higher.

Almost any bug breaks some general promise in an issue, so a broader definition of a breach would turn nearly everything into a blocker. Pull request bodies, commit messages, documentation added or edited in the change, including `DESIGN.md`, and text the author adds while addressing a review are not explicit requirements, or each note or fix would create new blockers.

An older defect qualifies only if the change touches the affected code or sets a rule that applies to it. The reviewer identifies it as pre-existing and uses `consider` unless an explicit requirement covers it above `P3`.

The reviewer compares the same call against the base even if the change meets the versioned contract. Before calling a method unsupported, the reviewer checks whether the project's extension rules cover it without naming it. Silence in the documentation alone never makes a break optional. Use `consider` for weak new tests and breaks confined to behavior the project never supported. Removing existing regression protection requires a fix when admitted above `P3`, unless the loss was explicitly accepted.

### Who checks the proof

For each `must-fix`, security or compatibility finding, the finalizer requires a matching `demonstrated` candidate task with evidence. The reviewer supplies the lines that show the failure in `seen` and a short `trace`, which become that evidence. The finalizer reports missing evidence and never writes its own. The reviewer judges whether the evidence proves the claim.

The reviewer challenges each assumption behind a safety claim, including any new qualification. A supported assumption gets a `holds` task. A broken one is a defect, subject to the same admission rules. An unresolved one becomes a question or unfinished work.

The skill asks reviewers to examine failover. The renderer accepts only the areas in `PREMISE_AREAS`, which has no separate `failover` value.

## Coverage and verdict

The reviewer cites a matching pass at the reviewed head and skips the repeat. That pass covers only the inputs, environment and behavior it exercised. For a failed job, the reviewer reads the log and reruns only the failing test when permitted. The forge enforces pending merge checks. Earlier results keep their original revisions.

With `auto`, the reviewer records [skipped checks](references/skipped-checks.md) and decides which gaps require evidence. A skip settles nothing. The finalizer publishes the gap and safe reason under Checks. It includes the command and rerun guidance only in private artifacts. `review-code-publish` returns the report path to the caller.

If the environment refuses a command, the reviewer records the command and refusal as `unavailable` and continues without retrying. If the finalizer rejects the input, the reviewer corrects `decisions.json`, preserves verified findings and reruns without `--stdin`.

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

Each private directory has one writer. The finalizer saves `--stdin` input as `decisions.json` and builds `composition.json` from it and the recorded candidates. It refuses a hand-written composition when the store holds candidates. It writes GitHub issue addresses and short numbers as `owner/repo#number`, completing a short number only from a repository name the builder or the accounting check would accept, and asks the reviewer to move another tracker's ticket to the summary. An entry that may hold a login or token is named by its position. It derives identity, supplied inputs, paths and lineage from saved sources and rejects contradictions. It stages `payload.json`, the advisory `batch.json`, `record.json` and `report.md`. It moves the report into place last to mark success. An export copies the composition and four outputs.

The summary keeps open items, unfinished checks and coverage gaps visible. Routine details and settled assumptions appear under **Review details**. A session presents the review and report path. A one-shot caller receives status lines, paths and unresolved questions.

Every `P3` goes into one numbered **Minor findings** section of the summary and never becomes a comment, so an author can read it without closing a thread. The section starts expanded only when nothing above it needs attention, and the status line counts minor findings separately from other optional findings. Each entry keeps its id in a hidden trailer. Later reviews and `resolve-review` have nothing else to find it by, so the validator refuses a summary where a trailer is missing, repeated or inside code. A line comment attaches to its diff line, whereas a minor finding can only link to one. A deleted line therefore links to the merge base.

`--check` verifies that the record is finalized and its outputs are present. `--head` adds an expected commit. Each `--lineage` requires the named record to be the record under check or one of its predecessors. `implement-publish` supplies both options.

`review-code-publish` runs the basic check and compares the live pull request head with the reviewed commit and batch before posting. It uses `--emit-batch --event` only for an authorized gating event. Before reading any review output, each caller locates scripts and instructions in the absolute directory the harness reports for the installed `review-code` skill. If the harness lists several copies, the caller uses one outside the reviewed checkout. The caller uses that copy for the review and passes its directory to any review child. The caller keeps that path because the environment may permit the installed symlink and restrict direct access to its target. `record.paths.skill_root` identifies the installation that produced the record. It can differ from the caller's path.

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

The reviewer classifies every prior finding and question. A `consider` item is `accepted` when the author declined it for a reason that holds, because the author decides what is worth fixing. It is also `accepted` when its thread was resolved without a reply or fix, as its comment permits. That holds whoever resolved the thread, because the forge limits who can resolve one and the packet doesn't record who did. A declined `must-fix` stays open until the reviewer verifies the refutation or the lower rating, or an authorized person accepts the risk. When an old finding never qualified under current rules, the reviewer verifies the facts against current code and records and explicitly explains the refuted basis for admission or blocking before classifying it `accepted`. When a partial fix reduces an originally justified `must-fix` to a minor `P3` on the original trigger, the reviewer may also classify it `accepted`. Its `note` gives explicit verified evidence of why it no longer qualifies to block and what remains. When the author declines a `must-fix` that the reviewer's own check at head rates `consider` under current rules, the reviewer also classifies it `accepted`, with the same evidence in `note`. This settles a blocker that an earlier review overrated without waiting for a person. The reviewer never classifies a finding `accepted` just because the author declined it or rated it lower. A `P3` from an earlier summary has no thread. `forge_packet.py later-state` lists the summary `P3`s for a review with any later disposition, and the finalizer refuses a re-review that leaves a prior review's minor finding unclassified. When nobody claimed a fix and the defect is still `P3`, the reviewer classifies it `accepted`; that keeps it from returning every round without treating silence as a fix. If a claimed fix failed or the defect now rates above `P3`, the review shows it again under the same id. It stays in **Minor findings** while `P3`, and surfaces visibly as a normal finding when rated above `P3`. Existing `P3` threads from earlier reviews keep the thread rules. Open items keep their identifiers, which the reviewer names in the answer. A generated id never reuses a prior one. Open blockers keep their `must-fix` action. All open mandatory findings need fresh proof at the new head. Settled items leave the active list. For pull requests, the reviewer reads the packet and drafts replies. The publisher decides which replies to send.

Unfinished work survives until a task or a check at the reviewed head accounts for the same identifier. The local validator accepts `accepted`, `reviewer-executed`, `pending` and `failed` for this purpose. A pending job can settle the obligation to check its status without proving that the code passed. Neither `historical` nor `unavailable` closes the item.

The local reader accepts older string entries for unfinished work and treats `routed.unrecoverable_inputs` as outstanding. New records use structured entries. A review that predates `review-code-record/1` requires a full review from the base.

### When a delta is enough

A delta review requires the prior head to be an ancestor, the same merge base, complete prior file coverage and limited interactions with earlier changes. Otherwise the reviewer checks the full diff. An unfinished check alone does not force a full review.

A review with no recorded execution setting counts as `auto`. Changing the setting prevents the pull request shortcut. In both pull request and local reviews, the reviewer then reads the full diff and omits `run.prior_head`, even if the head moved. A delta relies on the prior review for the rest of the change. Under `none`, the prior reviewer inspected that code but never ran it.

A follow-up on the same history reports a new `consider` finding only if the changes since the prior head introduce, worsen or expose it, no earlier review covered its file, or it comes from settling a question or unfinished check the earlier review left open. The limit applies even when the reviewer reads the full diff, so later rounds don't reopen code an earlier review covered. The reviewer always reports a new `must-fix`. A caller lifts the limit by requesting a full re-review or changing `execution`. The reviewer answers a candidate omitted under this limit as `left_out`, naming the harm and citing `outside re-review scope`. [Prior state](references/prior-state.md) owns the rule.

A rarer variant of a settled finding never blocks and need not be reported if its result is no worse, so rounds don't continue on ever less likely cases of one defect. Settled means the reviewer classified it `fixed`, `accepted` or `obsolete`. The author's decline alone settles nothing. The usual admission and action rules apply to `P0`, `P1`, security, data loss, corruption, requirement breaches, lost regression protection and regressions the fix causes in normal use. A fix that fails on the original trigger leaves the finding open unless the reviewer settles it as `accepted`.

Only a delta can carry a settled premise. It keeps the original identifier, area, text and head. That head can be the reviewed one only when it is also the prior head, as when the author declines every finding and pushes nothing. The finalizer compares `run.prior_head` with the prior head the store was built for. Changes to code, callers, configuration or dependencies that affect a premise require fresh evidence. The finalizer checks carried premises against a local prior record. For pull requests, the reviewer checks the earlier summary.

### When the same pull request needs another review

The shortcut compares the head, base ref and commit, merge base, workflow, `execution` and `packet_context`. That digest covers the pull request title and body, linked issue identities and text, issue comments and their availability and completeness.

Caller-supplied issues or specifications in either review prevent reuse. So do packet gaps and later activity outside the review's own publication. `forge_packet.py` excludes the review's unedited comments and the same reviewer's unedited replies with a valid prior-item trailer for that head. It also excludes an unedited, empty review by that reviewer when it contains only those replies. Edits and author responses still count.

If the only signals are thread states, reuse requires the reviewer to match every state to an earlier classification under [prior state](references/prior-state.md). Local reviews have no duplicate shortcut.

## Maintenance

Keep current decisions and rule ownership here. Put superseded decisions and measurements in [history](../../docs/review-code/HISTORY.md). The [instruction budget](../../tests/review-code/test_instruction_budget.py) measures runtime text for first reviews and follow-ups. Look for cuts before raising a limit.

The repository keeps [review tests and fixtures](../../tests/review-code/), [check-run tests](../../tests/resolve-review/) and [integration tests](../../tests/integration/) outside the installed skill. Local range benchmarks do not exercise pull request collection, publication or follow-up reviews.
