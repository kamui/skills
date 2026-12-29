# Addressing protocol

## Reading a finding

Key the ledger by the raw HTML trailer's stable `id`, falling back to the comment id. A finding's bold title and `file:line` evidence describe the concern. Evaluate the proposed **Change** independently.

`review-code-publish` pairs [P0]–[P3] with [must-fix] (`action=must-fix blocking=true`) or [consider] (`action=consider blocking=false`). Either optional marker suffices. Clarify visible/trailer conflicts. Everything else blocks, including unmarked human feedback.

A `P3` under **Minor findings** has no thread. `inventory` lists the ids that still need a disposition.

## Rating a finding

Before choosing a disposition, rate each confirmed finding from code and callers. Include optional and unmarked feedback. Ignore the posted priority, action and wording. Skip false claims and questions.

Apply the rules below to each trigger and its own outcome. The worst proven outcome sets the finding's priority. Rate the finding as blocking if any case blocks on its own.

**Likelihood.** Use the likeliest proven path to each outcome. `normal` covers common mistakes, retries, timeouts and empty input. `rare` means uncommon but realistic. Races, crashes, eviction, expiry and failed calls are `rare`, even together. `contrived` needs hand-edited state or a deliberately odd name or value. Attacker input is never contrived.

**Impact.** What fails for any supported caller when triggered? `P0` is critical, `P1` serious or urgent, `P2` material and `P3` minor. Lost required output is at least material. If likelihood is unclear, impact decides. Rarity alone never lowers priority and affects action only under the follow-up rules below.

A contrived case blocks only for `P0` or `P1` harm from security flaws, data loss or corruption someone could cause or suffer in practice. No exceptions apply, even for named requirements or lost tests.

For `normal` and `rare` cases, `P3` never blocks and every `P0` blocks. These also block above `P3`.

- An unaccepted breach of an explicit requirement from an issue, independent spec, user instruction or existing base-branch rule in normal use or the exact case it names.
- Lost regression protection unless the loss was explicitly accepted.
- Proven correctness or security failures on authoritative paths, including data loss or corruption.
- Silently ignoring a supported setting or override, at least `P2`.

If the pull request doesn't introduce, worsen or expose a defect, rate it optional. The exceptions are `P0` and breaches of explicit requirements above `P3`.

Maintainability, weak new tests, optional consistency and breaks confined to unsupported behavior are optional. First check whether extension rules cover the case without naming it.

**Follow-up reviews.** Apply the usual rules to security, data loss, corruption, requirement breaches and lost regression protection. Otherwise these exceptions apply.

- A new `P2` finding with a `rare` trigger is optional. This exception doesn't apply to existing findings.
- A variant of a settled finding is optional if it occurs less often and has no worse outcome, even if both triggers are `normal`. Only the reviewer's `fixed`, `accepted` or `obsolete` verdict settles a finding. Apply the usual rules to `P0`, `P1` and regressions the fix caused in normal use.

For disposition and thread state, a finding blocks if the addresser's rating or the marker under Reading a finding blocks. Otherwise it's optional.

- Only you rate it blocking. Fix it or leave the thread open. Never decline on scope or preference or resolve without a fix.
- Only you rate it optional. Use the rule for optional findings under Questions to decide whether to fix it or decline. Don't fix it just because the marker blocks. Never decline on scope or preference alone. If you decline, give evidence for the lower rating and leave the thread open for the reviewer or a person to settle.

Compare your priority with the posted priority when present. If priority or blocking effect differs, state the disagreement in every reply on that finding. Give your priority, likelihood and blocking effect and cite the code that decided your rating. Preserve the marker, trailer and reply trailer format.

## Reply comments

Reply once per item. Use a bold disposition and a raw trailer. Answer minor findings only in the addressing summary.

```markdown
**Implemented** in `9f1e0aa` — extracted `assertOrderShape`; both call sites use it. `pnpm test` green at `9f1e0aa`.

<!-- reply to=code/order-ts/duplicated-validation disposition=implemented head=9f1e0aa -->
```

The bold word is the disposition:

| Disposition | Means | The reply carries |
| --- | --- | --- |
| `implemented` | change made | what changed, the check and the head it passed at, the commit. If no applicable check could run or the check lacks usable evidence, give the verification gap in place of a pass. For a shared gap, point to the addressing summary instead. |
| `already-addressed` | the code already satisfied it | where |
| `answered` | a question resolved, no code change | the answer |
| `declined` | correct to leave as-is, or not this change's job | for a blocking finding, a technical case such as evidence for a lower rating. For an optional finding, scope or preference |
| `needs-info` | cannot act without an answer | the focused question |
| `blocked` | warranted, not yet possible | the blocker and the next step |

## Questions

Ask a focused question only after checking code, spec, standards and history. Ask the user in session when present, otherwise reply `needs-info` on the thread. The finding keeps its severity. Only the forge reviewer's open `must-fix` findings hold `Changes Requested`. The addresser's rating can't set or clear it.

Answer a line [Question] with `answered` and resolve its thread. For each whole-change question under `## Open questions`, copy the exact `question id` into the summary entry and its `reply to` trailer. Never add or strip `question/`. The next reviewer drops answered questions and gives any resulting defect a new finding id.

Judge whether each optional finding is worth fixing in this change. Proof alone doesn't decide it, because reviewers prove optional findings too. Weigh who hits the problem, how often and what it costs them against the size of the fix and the new code the next review must cover. Correcting a wrong sentence is usually worth it. Supporting a rare input usually isn't. Implementing all, some or none can be right. Say in each reply what decided it. If you decline a finding that deserves its own issue, say that too.

## Thread state

Pair each action with its confirmed replies and live work, never as a detached sweep of resolutions after the replies. Resolve when work is complete, including withdrawn or irrelevant items. When declining an optional finding, post the reason and resolve the thread. Outdated alone never proves a fix. Leave stale threads from earlier rounds to the reviewer.

Keep `needs-info` and `blocked` items open. Keep unfixed blockers open even if only you rate them blocking. A declined blocker stays open until the reviewer or a person settles it. Reopen the original thread if a fix regressed, was undone or a reply overstated it.

Resolve only when every item on the thread allows it. If any item must stay open, use `reopen` when `isResolved` is true and `none` when the thread is already open. Explain any reopening in the reply.

## Verdicts and the round cap

The original reviewer checks code. `fixed` (satisfied), `accepted` (decline or unanswered `P3` accepted) and `obsolete` (code gone) resolve. `not-fixed` stays open. After a decline and `not-fixed`, the reviewer lists the finding under `## Disputed` without reposting. Cap each finding at two rounds. Unsettled disputes need a human decision and retain severity.

## Addressing summary

Match title and description to final diff and spec. Preserve links and valid context. Mention only edits made this round. Describe resulting behavior. Post one general comment per round, updating the same-head summary on reruns.

```markdown
**Addressed** at `5844a3c` — 2 implemented, 1 answered, 3 declined.

- `implemented` — [verdict vocabulary](url), [dismissal authority](url)
- `answered` — `retry-order` — retries preserve request order
- `declined` — [optional helper](url): out of scope
- `declined` — [axis tag rename](url): breaks existing callers, open for your verdict
- Minor: `declined` — `queue/label` matches the CLI

`pnpm test` green at `5844a3c`.

<!-- reply to=retry-order disposition=answered head=5844a3c -->
<!-- reply to=queue/label disposition=declined head=5844a3c -->
<!-- addressed head=5844a3c1c954730a374572ff2d9a9903c7da422b -->
```

Include the addressed full SHA in the final trailer, commits, counts, linked thread index, check evidence and open items with who owes what. List every declined item with a short reason. Group minor findings, with one `reply to` trailer on its own line for each id. `drafts` and `publish` refuse a summary that misses one. If you rate a minor finding blocking, fix it or list it separately as open. Say "open for your verdict" only for those left open, including blockers declined on a lower rating. Never state thread status, that the round is finished or that nothing is outstanding: feedback can still arrive during publication, and `publish` reports it above the summary. Keep further details in threads except minor findings and whole-change answers, each with its own trailer. Link named coordinates outside thread links as code-formatted text pointing to `https://<host>/<owner>/<repo>/blob/<full sha>/<path>?plain=1#L<line>` (range `#L<start>-L<end>`, whole file omits query and fragment).

`publish` routes re-review: apps are left to the orchestrator and never requested or mentioned, users are requested. When the reviewer is the PR author, or the forge has no requests, put `Re-requesting review from @<login>.` in the summary.

## Check evidence

**Selecting.** Follow caller and repository policy. Choose documented checks for changed behavior and dependencies through callers, fixtures and configuration. Test docs only where covered. Run shared checks once after related edits.

Run commands as `check [--before PATH ...] DIR COMMAND [ARG ...]`, which records the command, directory, head, Git cleanliness and exit. Each `--before PATH` names a source file the fix changed, relative to the repository root even when you run `check` from a subdirectory. Once the check passes it runs again with those files as they were at the inventoried head, must fail there, and restores them. Exit 1 means the check failed, or also passed without the fix. On exit 2 report the error and stop the step.

**Invalidating.** After changes list invalidated evidence and rerun checks covering affected inputs and behavior. Rerun the broader affected suite for shared dependencies, config, cross-module effects or uncertain reach. Unaffected results stand only for their original head and inputs. Neither reviewer nor future CI substitutes for pre-publication verification.

**Reporting.** In replies and summary give each check's result, head and input state, deciding failures and gaps.

### Skipped checks

With `auto`, apply this rule before setup, implementation checks, checks after each fix and reviewer probes. Skip a check if it or its setup would:

- Use real credentials or live services.
- Destroy data or write outside permitted locations.
- Run changed code you can't inspect.

Disposable local servers and generated test keys are allowed. These rules apply regardless of the change's origin. Only the user can relax them. Run other checks as usual.

The addresser can write to the checkout, build outputs, temporary directories and tool caches already allowed for the task. The independent reviewer keeps probes and scratch files in its temporary directory. Never bypass hooks or harness refusals.

Never run a check on a reviewer's behalf after they skipped it, including a skip published on the forge. Reassess only when a relevant input changes, such as source, fixtures, setup, generated files, dependencies, configuration or environment. A new commit alone doesn't qualify.

Before `check --before`, assess both runs and their setup. The first uses the fixed tree. The second restores only the named paths from the head `inventory` recorded. Assess the files it restores at those repository-relative paths. If either run is unsafe, skip the pair. A useful, safe check on the fixed commit can run separately with plain `check`. Claim a verified regression only if the fixed version passes and the comparison fails for the expected reason.

Only a check the safety rule stopped counts as a skip. If a check couldn't run for another reason, leave it off the skip list and report any missing required evidence.

A skip never counts as a pass. Matching user-supplied results can settle a gap under Reused and CI evidence. A check is required only if the user, the caller, an issue or spec, or an existing base-branch rule calls for it. Optional gaps never block publication.

- As addresser, start independent review once safe checks finish, even with gaps. Give fresh, resumed and replacement reviewers the requirements, gaps and evidence.
- As reviewer, block publication over a gap only if a required check lacks usable evidence. Name each such check.
- As addresser, finish all other work first. If only required evidence is missing, stop before pushing, replying or resolving threads. Don't repeat the review for the same missing evidence.

Report your skips and your reviewers' skips privately, even on an early stop. Separate required gaps, optional gaps and checks later satisfied. For each skip give the check, full commit SHA, command, unverified behavior, reason and rerun guidance. Mark unpushed commits. Redact sensitive values even in private. If the code looks malicious, write "Do not run" in `rerun`.

In `round.json`, replies, the summary and pull request text, state only the gap and a safe reason, once. If the gap concerns a single finding with a thread, put it in that reply. Otherwise put it in the addressing summary. Omit commands, private paths and rerun guidance.

### Inspection only

With `execution=none`, the addresser and independent reviewer run no project code for verification. These rules override conflicting instructions in this protocol and `SKILL.md`, including the probes in Independent review. Skip tests, probes, builds, linters, installs and setup. Don't import the project's modules. The same limits apply to a copy in a temporary directory. Don't run `check` with or without `--before`. Don't retry checks after corrections or run them by another route, including through a subagent.

Use Git and `round.py` and read CI results as usual. Harness restrictions and publication rules still apply. Never bypass a Git hook, even if it runs project code.

Trace the code. Use results the user supplied, earlier checks or CI only when they meet the rules under Reused and CI evidence.

`none` makes no check required. A check is required only if the user, the caller, an issue or spec, or an existing base-branch rule calls for it. Continue without asking. Report missing optional checks without blocking publication.

- As addresser, write the regression test where feasible and say you haven't run it. Start the independent review even with gaps. Tell each reviewer which checks the user or caller requires and where to find the spec and every result you reuse.
- As reviewer, block publication if a required check for this change lacks usable evidence. Name each such check.
- As addresser, finish all other work first. If only required evidence is missing, stop before pushing, replying or resolving threads. Don't repeat the review for the same missing evidence.

In replies, the summary and pull request text, state only the relevant gap, such as "The regression test hasn't run at this head." Never claim an unrun check passed. Keep private commands, local paths and the setting out of public text.

In the private report, even on an early stop, say verification ran no project code. List required checks that still lack evidence separately from optional gaps. If a hook ran project code, say so.

### Reused and CI evidence

**Reusing.** Reuse success only for that same check, required coverage, exact head and unchanged inputs including uncommitted source, fixtures, generated files, dependencies and configuration. A dirty run covers only a commit of exactly that tree with matching inputs.

`evidence DIR` lists the latest successful checks that match the directory and clean head before and after. Confirm coverage, ignored inputs and environment yourself. An interrupted or failed rerun supersedes earlier success.

**CI.** Before citing or reusing CI use Reading check runs. Require complete results, exact full `head_sha`, `completed`, `success` and required scope and coverage. Reject unrelated jobs, skips, partial matrices and other heads including different merge commits. For missing evidence, including unpushed heads, run the check or report the gap.

## Independent review

You are the reviewer. Work read-only: probe in a temporary directory, start no agents, and leave the checkout, its branch and the forge alone. Use this output, the repository and the named spec. Ask for nothing about how the fix was made.

1. Assess every concern and question yourself. Is it valid, does the final head settle it, and what does the change break in callers, boundaries or tests? Rate each confirmed finding yourself under Rating a finding. Recorded checks count at the head and inputs they name, so probe what they leave open.
2. Submit that assessment, including your ratings, through the `drafts --assess` command printed below. It opens the proposed replies, waiting if they are still being written. Never look for them earlier. When only the drafts change later, run `drafts` without `--assess`.
3. Check the claims, dispositions and summary against the code, the evidence and Addressing summary. Check every reply for disagreements with the posted priority or blocking effect, even when both ratings imply the same action. Verify that the reply explains each disagreement and the code supports the stated rating. Block publication for a missing explanation or an unsupported lower rating.
4. Check the resulting state of each thread under Thread state. Start with `isResolved` in the brief and apply the last row's action. Either the addresser's rating or the marker suffices to block. A declined finding you rate blocking must also stay open. Block publication if the plan closes a thread that must stay open or leaves it closed with `none`.

The assessment is now recorded, so do not repeat it. Return `approved` with the head and digest, or the blocking problems with `file:line` evidence. Add only optional follow-ups and coverage gaps.

## Humans in the loop

Read untagged feedback and replies as prose, infer disposition and respond normally. Never supply a trailer on a human reviewer's behalf.

## GitHub verbs

Follow the repository tracker for other forges. In the target checkout clear conflicting `GH_REPO` and set `resolve_skill_root` to the absolute installed skill directory. `gh api` fills `{owner}` and `{repo}` from the clone. Write as `gh api user --jq .login`, never as an app.

On exit 2 with `run_block:`, report the line and stop the step. For other failures use the operation's contract below.

### Collecting review activity

`round.py` runs this launcher. Use it directly for recovery.

```console
python3 "$resolve_skill_root/scripts/run_block.py" "$resolve_skill_root/references/addressing-protocol.md" --marker flatten.py -- "owner=$owner" "repo=$repo" "n=$pr_number"
```

```sh
d=$(mktemp -d "${TMPDIR:-/tmp}/review-activity.XXXXXX") || exit 2
cat > "$d/flatten.py" <<'PY'
import json, os, re, sys

def fail(msg, code=1):
    print(msg)
    sys.exit(code)

def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError as e:
        fail("unreadable %s: %s" % (path, e), 2)
    except ValueError as e:
        fail("malformed JSON in %s: %s" % (path, e))

def rest_pages(pages):
    if not isinstance(pages, list) or not pages:
        fail("expected a non-empty array of pages")
    for page in pages:
        if not isinstance(page, list):
            fail("page is not an array")
        for rec in page:
            if not isinstance(rec, dict) or type(rec.get("id")) is not int:
                fail("record without an integer id")
            yield rec["id"], rec

def thread_node(node):
    if not isinstance(node, dict) or not isinstance(node.get("id"), str):
        fail("thread without a node id")
    first = ((node.get("comments") or {}).get("nodes") or [None])[0]
    if not isinstance(first, dict):
        fail("thread %s without a first comment" % node["id"])
    raw = first.get("fullDatabaseId")
    if raw is None:
        raw = first.get("databaseId")
    try:
        cid = int(raw)
    except (TypeError, ValueError):
        fail("thread %s without a first comment id" % node["id"])
    return node["id"], dict(node, firstCommentId=cid)

def thread_pages(pages):
    if not isinstance(pages, list) or not pages:
        fail("expected a non-empty array of pages")
    for i, page in enumerate(pages):
        if not isinstance(page, dict) or page.get("errors"):
            fail("GraphQL errors or a non-object page")
        try:
            conn = page["data"]["repository"]["pullRequest"]["reviewThreads"]
            nodes, info = conn["nodes"], conn["pageInfo"]
            more, cursor = info["hasNextPage"], info["endCursor"]
        except (KeyError, TypeError):
            fail("partial data or missing pageInfo")
        last = i == len(pages) - 1
        if not isinstance(nodes, list) or more is not (not last) or (more and not isinstance(cursor, str)):
            fail("incomplete pagination metadata on page %d" % (i + 1))
        for node in nodes:
            yield thread_node(node)

def fresh_record(kind, path):
    doc = load(path)
    if kind == "threads":
        if not isinstance(doc, dict) or doc.get("errors") or not isinstance((doc.get("data") or {}).get("node"), dict):
            fail("fresh copy %s is an error or partial data" % path)
        return thread_node(doc["data"]["node"])
    if not isinstance(doc, dict) or type(doc.get("id")) is not int:
        fail("fresh copy %s without an integer id" % path)
    return doc["id"], doc

def write(out, value):
    with open(out + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(out + ".tmp", out)

kind, src, out, fresh_paths = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
if kind == "pr":
    doc = load(src)
    if not isinstance(doc, dict) or type(doc.get("number")) is not int \
            or not re.fullmatch(r"[0-9a-f]{40}", str(doc.get("headRefOid"))):
        fail("pull request metadata without an integer number and a full headRefOid")
    write(out, doc)
    print("pull request %d at %s" % (doc["number"], doc["headRefOid"]))
    sys.exit(0)
records = thread_pages(load(src)) if kind == "threads" else rest_pages(load(src))
seen, order, conflicts = {}, [], []
for key, rec in records:
    if key not in seen:
        seen[key] = rec
        order.append(key)
    elif json.dumps(seen[key], sort_keys=True) != json.dumps(rec, sort_keys=True) and key not in conflicts:
        conflicts.append(key)
fresh = dict(fresh_record(kind, p) for p in fresh_paths)
missing = [k for k in conflicts if k not in fresh]
if missing:
    for k in missing:
        print("conflict %s" % k)
    sys.exit(3)
flat = [fresh.get(k, seen[k]) for k in order]
write(out, flat)
print("%d records" % len(flat))
PY
owner=<owner> repo=<repo> pr=<n> incomplete=0
threads_query='query($owner:String!,$repo:String!,$pr:Int!,$endCursor:String){
  repository(owner:$owner,name:$repo){ pullRequest(number:$pr){
    reviewThreads(first:100, after:$endCursor){
      pageInfo{ hasNextPage endCursor }
      nodes{ id isResolved isOutdated path line
        comments(first:1){ nodes{ fullDatabaseId databaseId } } } } } } }'
thread_node_query='query($id:ID!){ node(id:$id){ ... on PullRequestReviewThread{
  id isResolved isOutdated path line
  comments(first:1){ nodes{ fullDatabaseId databaseId } } } } }'
collect() { # <name> <kind> <single-item path, or "thread"> <gh api arguments...>
  name=$1 kind=$2 one=$3; shift 3
  gh api --paginate --slurp "$@" > "$d/$name.pages.json" 2> "$d/$name.stderr"
  gh_rc=$?; echo "$gh_rc" > "$d/$name.status"
  if [ "$gh_rc" -ne 0 ]; then
    echo "incomplete $name: gh exited $gh_rc, see $d/$name.stderr"; incomplete=1; return
  fi
  python3 "$d/flatten.py" "$kind" "$d/$name.pages.json" "$d/$name.json" > "$d/$name.result"; rc=$?
  if [ "$rc" -eq 3 ]; then
    set --
    for id in $(sed -n 's/^conflict //p' "$d/$name.result"); do
      if [ "$one" = thread ]; then
        gh api graphql -f query="$thread_node_query" -f id="$id" > "$d/$name.fresh.$id.json" 2>> "$d/$name.stderr"
      else
        gh api "$one/$id" > "$d/$name.fresh.$id.json" 2>> "$d/$name.stderr"
      fi || { echo "incomplete $name: re-reading conflicting $id failed, see $d/$name.stderr"; incomplete=1; return; }
      set -- "$@" "$d/$name.fresh.$id.json"
    done
    python3 "$d/flatten.py" "$kind" "$d/$name.pages.json" "$d/$name.json" "$@" > "$d/$name.result"; rc=$?
  fi
  if [ "$rc" -ne 0 ]; then
    echo "incomplete $name: $(tr '\n' ' ' < "$d/$name.result")"; incomplete=1; rm -f "$d/$name.json"
  fi
}
gh pr view "$pr" --repo "$owner/$repo" --json number,url,title,author,headRefName,baseRefName,headRefOid,state,body \
  > "$d/pr.raw.json" 2> "$d/pr.stderr"
gh_rc=$?; echo "$gh_rc" > "$d/pr.status"
if [ "$gh_rc" -ne 0 ]; then
  echo "incomplete pr: gh exited $gh_rc, see $d/pr.stderr"; incomplete=1
elif ! python3 "$d/flatten.py" pr "$d/pr.raw.json" "$d/pr.json" > "$d/pr.result"; then
  echo "incomplete pr: $(tr '\n' ' ' < "$d/pr.result")"; incomplete=1; rm -f "$d/pr.json"
fi
collect reviews rest "repos/$owner/$repo/pulls/$pr/reviews" \
  --method GET "repos/$owner/$repo/pulls/$pr/reviews" -f per_page=100 &
collect inline-comments rest "repos/$owner/$repo/pulls/comments" \
  --method GET "repos/$owner/$repo/pulls/$pr/comments" -f per_page=100 &
collect general-comments rest "repos/$owner/$repo/issues/comments" \
  --method GET "repos/$owner/$repo/issues/$pr/comments" -f per_page=100 &
collect threads threads thread \
  graphql -f query="$threads_query" -f owner="$owner" -f repo="$repo" -F pr="$pr" &
wait
for name in reviews inline-comments general-comments threads; do
  [ -f "$d/$name.json" ] || incomplete=1
done
if [ "$incomplete" -eq 0 ]; then echo "complete $d"; else echo "incomplete $d"; exit 1; fi
```

Exit 0 prints `complete <dir>`. Exit 1 lists each failed read then `incomplete <dir>`. Preserve this directory and use only fetched records. Exit 2 stops the step.

The files are `pr.json`, `reviews.json`, `inline-comments.json` (join replies by `in_reply_to_id`, use `original_line` when `line` is null), `general-comments.json` and `threads.json` (GraphQL `id`, `isResolved`, `isOutdated` and the REST `firstCommentId`).

Collections retain all REST fields. Failed pages, malformed data, GraphQL errors or broken pagination invalidate the affected collection. This snapshot can change during collection. Confirm individual items via `gh api repos/{owner}/{repo}/` plus `pulls/<n>/reviews/<id>`, `pulls/comments/<id>` or `issues/comments/<id>`.

**New since inventory** needs two complete reads. Pass only confirmed new general comment ids to `--created`. Reconciliation excludes confirmed inline replies by id, target and exact digest plus empty wrappers. Require `reconciled` and compare heads.

### Reading check runs

Use the collection directory and full 40-hex candidate SHA.

```console
python3 "$resolve_skill_root/scripts/run_block.py" "$resolve_skill_root/references/addressing-protocol.md" --marker check-runs -- "private-dir=$collection_dir" "sha=$head_sha"
```

```sh
d=<private-dir> sha=<sha>
case $sha in *[!0123456789abcdef]*) len=0 ;; *) len=${#sha} ;; esac
if [ "$len" -ne 40 ]; then echo "check runs need a full 40-hex head SHA, got '$sha'"; exit 2; fi
out="$d/check-runs.$sha"
rm -f "$out.json"
cat > "$d/check_runs.py" <<'PY'
import json, os, re, sys

pages_path, sha, out = sys.argv[1:4]

def fail(msg):
    print("incomplete check-runs %s: %s" % (sha, msg))
    sys.exit(1)

try:
    with open(pages_path, encoding="utf-8") as f:
        pages = json.load(f)
except OSError as e:
    print("unreadable %s: %s" % (pages_path, e))
    sys.exit(2)
except ValueError as e:
    fail("malformed JSON: %s" % e)
if not isinstance(pages, list) or not pages:
    fail("expected a non-empty array of pages")
totals, seen, order = set(), {}, []
for page in pages:
    if not isinstance(page, dict) or type(page.get("total_count")) is not int \
            or not isinstance(page.get("check_runs"), list):
        fail("page without total_count and check_runs")
    totals.add(page["total_count"])
    for run in page["check_runs"]:
        if not isinstance(run, dict) or type(run.get("id")) is not int:
            fail("check run without an integer id")
        if run["id"] not in seen:
            seen[run["id"]] = run
            order.append(run["id"])
        elif json.dumps(seen[run["id"]], sort_keys=True) != json.dumps(run, sort_keys=True):
            fail("check run %d changed during the read" % run["id"])
if len(totals) != 1:
    fail("total_count changed during the read")
total = totals.pop()
if len(order) != total:
    fail("%d of %d check runs read" % (len(order), total))

def text(value):
    return value if isinstance(value, str) else None

records = []
for run in (seen[i] for i in order):
    app, suite = run.get("app") or {}, run.get("check_suite") or {}
    link = text(run.get("details_url")) or text(run.get("html_url")) or ""
    workflow = re.search(r"/actions/runs/(\d+)", link)
    records.append(dict(
        id=run["id"], name=text(run.get("name")), head_sha=text(run.get("head_sha")),
        at_requested_head=run.get("head_sha") == sha,
        app=text(app.get("slug")) if isinstance(app, dict) else None,
        check_suite_id=suite.get("id") if isinstance(suite, dict) else None,
        workflow_run_id=int(workflow.group(1)) if workflow else None,
        status=text(run.get("status")), conclusion=text(run.get("conclusion")),
        url=text(run.get("html_url")) or text(run.get("details_url"))))
with open(out + ".tmp", "w", encoding="utf-8") as f:
    json.dump(dict(requested_sha=sha, total_count=total, check_runs=records), f)
os.replace(out + ".tmp", out)
for r in records:
    print("%s%s %s id=%d app=%s workflow_run=%s %s" % (
        "" if r["at_requested_head"] else "other-head ", r["conclusion"] or r["status"],
        json.dumps(r["name"]), r["id"], r["app"], r["workflow_run_id"], r["url"]))
print("complete %s" % out)
PY
gh api --paginate --slurp --method GET "repos/{owner}/{repo}/commits/$sha/check-runs" \
  -f per_page=100 -f filter=latest > "$out.pages.json" 2> "$out.stderr"
gh_rc=$?; echo "$gh_rc" > "$out.status"
if [ "$gh_rc" -ne 0 ]; then echo "incomplete check-runs $sha: gh exited $gh_rc, see $out.stderr"; exit 1; fi
python3 "$d/check_runs.py" "$out.pages.json" "$sha" "$out.json"
```

Exit 0 lists runs (flagging `other-head`) then `complete <file>`. Use `check-runs.<sha>.json`. Compare each run’s `head_sha` with `requested_sha`. Only latest runs count. External commit statuses are unavailable. Exit 1 (incomplete) or 2 (invalid SHA or unreadable pages) supplies no evidence.

### Writing review activity

`round.json` in the collection directory holds the exact replies and summary:

```json
{"head":"<full SHA>","review_ids":[42],"replies":[{"id":"<key>","comment_id":123,"body":"<exact reply>","action":"resolve"}],"summary":"<exact summary including answers and trailer>"}
```

`review_ids` names the addressed reviews. `comment_id` is the thread's first comment. `action` is `resolve`, `reopen`, or `none` under Thread state. When items share a thread, only its last row acts. Add `title` or `body` only to correct the PR's own, which `publish` then replaces. Write the file to a temporary name and rename it into place.

### Manual steps

`publish` exits 1 for incomplete collection and 2 for anything else. Before recovering by hand, inspect `write-results.jsonl`, `late/` and `publication.jsonl` in the collection directory. It cannot update an existing same-head summary or answer a finding above `P3` without a thread. For those the reviewer opens the exact drafts only after returning its assessment.

- General replies and summary use `gh pr comment <n> --body-file -` with a heredoc. Search complete `general-comments.json` for the same `addressed head=` trailer first. If incomplete, recollect once. Still incomplete means withhold summary and report the gap.
- Edit via `gh api --method PATCH repos/{owner}/{repo}/issues/comments/<id> -f body='...'` (inline edits use `pulls/comments/<id>`).
- Request re-review via `gh pr edit <n> --add-reviewer <login>`, regardless of who addressed the feedback. On an unexpected 422 edit the mention into the summary without retrying or describing the refusal. Requesting again leaves `REQUEST_CHANGES` in force until re-review or dismissal.
- Put minor findings and whole-change answers in the summary, and other review-body replies in general comments. Use the loop for thread writes. `pending OWNER REPO NUMBER` must then list no minor finding.

### Thread write loop

Use the host file writer to put one JSON object per fetched thread item in `writes.jsonl` in the initial collection directory. Keep this file and the results across retries.

- `id`: the ledger key, the finding id or the comment id.
- `comment_id`: the thread's `firstCommentId`; `thread_id`: its node `id` from `threads.json`.
- `body`: the drafted reply exactly as drafted, or null when this identity's reply on that item is already confirmed. A null body never excuses a missing reply.
- `action`: `resolve` for `implemented`, `already-addressed`, and `answered` items, for declined optional findings, and for outdated or irrelevant threads whose work is complete. Outdated is never a disposition. If the thread must stay open under Thread state, use `reopen` if resolved and `none` if open.
- `is_resolved` (optional): the thread's `isResolved` from `threads.json`, so an already-satisfied state is skipped rather than written again.

When ledger items share one thread, only the thread's last row carries its `action`, and the earlier rows carry `none`; the action then waits until every reply on the thread is confirmed. Thread state decides that action. Each item keeps its own reply row.

```console
unset GH_REPO
python3 "$resolve_skill_root/scripts/run_block.py" "$resolve_skill_root/references/addressing-protocol.md" --marker write-loop.sh -- "private-dir=$collection_dir" "pr=$pr_number"
```

```sh
d=<private-dir> pr=<pr>
cat > "$d/writes.py" <<'PY'
import hashlib, json, os, re, sys

d, cmd, args = sys.argv[1], sys.argv[2], sys.argv[3:]
WRITES, RESULTS = os.path.join(d, "writes.jsonl"), os.path.join(d, "write-results.jsonl")
RAW = os.path.join(d, "write-responses")
FIELDS = ("id", "comment_id", "thread_id", "body", "action")
MUTATION = {"resolve": "resolveReviewThread", "reopen": "unresolveReviewThread"}
READ = ("query($id:ID!){ viewer{ login } node(id:$id){ ... on PullRequestReviewThread{ isResolved "
        "comments(last:100){ pageInfo{ hasPreviousPage } nodes{ fullDatabaseId databaseId url body "
        "author{ login } replyTo{ fullDatabaseId databaseId } } } } } }")

def jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f.read().split("\n") if line]

def get(obj, *path):
    for key in path:
        obj = obj.get(key) if isinstance(obj, dict) else None
    return obj

def bare(login):  # REST reports an app as `name[bot]`, GraphQL as `name`
    return login[:-5] if isinstance(login, str) and login.endswith("[bot]") else login

def number(comment):
    raw = get(comment, "fullDatabaseId")
    try:
        return int(get(comment, "databaseId") if raw is None else raw)
    except (TypeError, ValueError):
        return None

def op(row, step):  # (target, body digest) of a required write, or None
    if step == "reply":
        body = row["body"]
        return None if body is None else (row["comment_id"], hashlib.sha256(body.encode("utf-8")).hexdigest())
    if step == "none" or row.get("is_resolved") is (step == "resolve"):
        return None
    return (row["thread_id"], None)

def confirmed(results, row, step, key):
    return any(r["item"] == row["id"] and r["step"] == step and r["outcome"] == "confirmed"
               and [r["target"], r["body_sha256"]] == list(key) for r in results)

def append(row, i, step, kind, key, outcome, reason=None, **extra):
    rec = dict(item=row["id"], index=i, step=step, kind=kind, target=key[0] if key else None,
               body_sha256=key[1] if key else None, outcome=outcome, reason=reason, **extra)
    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def validate():
    try:
        with open(WRITES, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print("unreadable writes.jsonl: %s" % e)
        sys.exit(2)
    problems, ids, threads, replies, count = [], set(), {}, set(), 0
    try:
        jsonl(RESULTS)
    except (OSError, ValueError) as e:
        problems.append("write-results.jsonl is unreadable or malformed: %s" % e)
    for n, line in enumerate(text.split("\n"), 1):
        if not line:
            continue
        count += 1
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            problems.append("line %d: not a JSON object" % n)
            continue
        bad = ["missing %s" % k for k in FIELDS if k not in row]
        bad += ["unknown field %s" % k for k in sorted(set(row) - set(FIELDS) - {"is_resolved"})]
        if not bad:
            item, cid, tid, body, action = (row[k] for k in FIELDS)
            if not isinstance(item, str) or not item:
                bad.append("id is not a non-empty string")
            if cid is not None and (type(cid) is not int or cid <= 0):
                bad.append("comment_id is not a positive integer or null")
            if tid is not None and (not isinstance(tid, str) or not tid):
                bad.append("thread_id is not a non-empty string or null")
            if body is not None and (not isinstance(body, str) or not body):
                bad.append("body is not a non-empty string or null")
            if action not in ("resolve", "reopen", "none"):
                bad.append("action is not resolve, reopen, or none")
            if row.get("is_resolved") is not None and type(row["is_resolved"]) is not bool:
                bad.append("is_resolved is not a boolean or null")
        if not bad:
            if body is not None and (cid is None or tid is None):
                bad.append("a reply needs comment_id and thread_id")
            if action != "none" and tid is None:
                bad.append("%s needs thread_id" % action)
            if item in ids:
                bad.append("duplicate id %s" % item)
            if action != "none" and tid in threads:
                bad.append("second thread action on %s" % tid)
            elif tid in threads:
                bad.append("row on thread %s follows that thread's action on line %d" % (tid, threads[tid]))
            if body is not None and (cid, body) in replies:
                bad.append("duplicate reply to comment %s" % cid)
            ids.add(item)
            if action != "none" and tid not in threads:
                threads[tid] = n
            if body is not None:
                replies.add((cid, body))
        problems += ["line %d: %s" % (n, b) for b in bad]
    if problems:
        print("\n".join(problems))
        sys.exit(1)
    print(count)

def next_step(i, part, no_read):
    rows, results = jsonl(WRITES), jsonl(RESULTS)
    row = rows[i]
    step = "reply" if part == "reply" else row["action"]
    key = op(row, step)

    def skip(outcome, reason):
        append(row, i, step, "skip", key, outcome, reason)
        print("skip")
        sys.exit(0)
    if key is None:
        skip("skipped", {"reply": "no reply required", "none": "no thread action"}.get(step, "thread already in that state"))
    if step != "reply" and any(r["thread_id"] == row["thread_id"] and r["body"] is not None
                               and not confirmed(results, r, "reply", op(r, "reply")) for r in rows):
        skip("blocked", "reply not confirmed")
    if confirmed(results, row, step, key):
        skip("skipped", "already confirmed")
    mine = [r for r in results if r["item"] == row["id"] and r["step"] == step and r["kind"] != "skip"]
    same = [r for r in mine if [r["target"], r["body_sha256"]] == list(key)]
    attempts = lambda kind: len({r["attempt"] for r in mine if r["kind"] == kind})
    writes, last = attempts("write"), same[-1]["outcome"] if same else None
    if last == "failed":
        skip("blocked", "refused earlier; not retried")
    if last == "ambiguous" and no_read:
        skip("blocked", "reconciliation unsettled; not retried")
    if last == "ambiguous":
        tag = "%s-read%d" % (step, attempts("read") + 1)
        request = {"query": READ, "variables": {"id": row["thread_id"]}}
    elif writes >= 2:
        skip("blocked", "retry budget spent")
    elif step == "reply":
        tag, request = "reply-write%d" % (writes + 1), {"body": row["body"]}
    else:
        tag = "%s-write%d" % (step, writes + 1)
        request = {"query": "mutation($id:ID!){ %s(input:{threadId:$id}){ thread{ isResolved } } }" % MUTATION[step],
                   "variables": {"id": row["thread_id"]}}
    kind, attempt = tag.split("-")[1].rstrip("0123456789"), tag.split("-")[1]
    append(row, i, step, kind, key, "ambiguous", "attempt started; no result recorded", attempt=attempt)
    with open(os.path.join(RAW, "%d.%s.request.json" % (i, tag)), "w", encoding="utf-8") as f:
        json.dump(request, f, ensure_ascii=False)
    print(("reply %s %d" % (tag, row["comment_id"])) if tag.startswith("reply-write") else "graphql " + tag)

def refusal(rc, doc, err):
    code = re.search(r"HTTP (\d{3})", err)
    if get(doc, "errors") or (code and code.group(1)[0] == "4" and code.group(1) not in ("408", "429")):
        return "failed", "refused: " + (code.group(0) if code else "GraphQL errors")
    return "ambiguous", "exit %d without a conclusive refusal" % rc

def record(i, tag, rc):
    row = jsonl(WRITES)[i]
    step, attempt = tag.split("-")
    kind, key, want = ("read" if attempt.startswith("read") else "write"), op(row, step), step == "resolve"
    base = os.path.join(RAW, "%d.%s" % (i, tag))
    extra = dict(attempt=attempt, exit=rc, response=base + ".response.json", stderr=base + ".stderr")
    texts = []
    for path in (extra["response"], extra["stderr"]):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                texts.append(f.read())
        except OSError:
            texts.append("")
    try:
        doc = json.loads(texts[0])
    except ValueError:
        doc = None
    if kind == "read":
        node, viewer = get(doc, "data", "node"), get(doc, "data", "viewer", "login")
        nodes, earlier = get(node, "comments", "nodes"), get(node, "comments", "pageInfo", "hasPreviousPage")
        state = get(node, "isResolved")
        if rc != 0 or get(doc, "errors") or not isinstance(node, dict) or not viewer:
            outcome, reason = "ambiguous", "reconciliation read failed"
        elif step != "reply":
            outcome, reason = (("confirmed", "thread already in that state") if state is want else
                               ("absent", "thread state unchanged") if type(state) is bool else
                               ("ambiguous", "reconciliation read without isResolved"))
            extra["is_resolved"] = state
        elif not isinstance(nodes, list) or type(earlier) is not bool:
            outcome, reason = "ambiguous", "reconciliation read without comments or pageInfo"
        else:
            match = [c for c in nodes if bare(get(c, "author", "login")) == bare(viewer)
                     and number(get(c, "replyTo")) == row["comment_id"] and get(c, "body") == row["body"]]
            if match:
                outcome, reason = "confirmed", "matching reply already posted"
                extra.update(url=match[-1].get("url"), created_id=number(match[-1]))
            elif not earlier:
                outcome, reason = "absent", "no matching reply on the thread"
            else:
                outcome, reason = "ambiguous", "thread has comments before the 100 read"
    elif step == "reply":
        if rc == 0 and type(get(doc, "id")) is int and isinstance(get(doc, "html_url"), str) \
                and get(doc, "in_reply_to_id") == row["comment_id"]:
            outcome = "confirmed"
            reason = None if doc.get("body") == row["body"] else "returned body differs from the request"
            extra.update(url=doc["html_url"], created_id=doc["id"])
        elif rc == 0:
            outcome, reason = "ambiguous", "exit 0 without id, html_url, and in_reply_to_id"
        else:
            outcome, reason = refusal(rc, doc, texts[1])
    else:
        state = get(doc, "data", MUTATION[step], "thread", "isResolved")
        extra["is_resolved"] = state
        if rc == 0 and state is want:
            outcome, reason = "confirmed", None
        elif rc == 0 and type(state) is bool:
            outcome, reason = "failed", "returned isResolved %s" % json.dumps(state)
        elif rc == 0:
            outcome, reason = "ambiguous", "exit 0 without isResolved"
        else:
            outcome, reason = refusal(rc, doc, texts[1])
    append(row, i, step, kind, key, outcome, reason, **extra)
    print("%s %s %s: %s%s%s" % (row["id"], step, kind, outcome, "" if reason is None else " (%s)" % reason,
                                " " + extra["url"] if extra.get("url") else ""))

def summary():
    results, done, idle, unresolved = jsonl(RESULTS), 0, 0, []
    for row in jsonl(WRITES):
        for step in ("reply", row["action"]):
            key = op(row, step)
            if key is None:
                idle += 1
            elif confirmed(results, row, step, key):
                done += 1
            else:
                last = ([r for r in results if r["item"] == row["id"] and r["step"] == step] or [{}])[-1]
                unresolved.append("unresolved %s %s: %s%s%s" % (
                    row["id"], step, last.get("outcome", "not attempted"),
                    " (%s)" % last["reason"] if last.get("reason") else "",
                    ", see %s" % last["stderr"] if last.get("stderr") else ""))
    print("writes: %d confirmed, %d not required, %d unresolved" % (done, idle, len(unresolved)))
    for line in unresolved:
        print(line)
    sys.exit(1 if unresolved else 0)

if cmd == "validate":
    validate()
elif cmd == "next":
    next_step(int(args[0]), args[1], args[2:] == ["--no-read"])
elif cmd == "record":
    record(int(args[0]), args[1], int(args[2]))
else:
    summary()
PY
cat > "$d/write-loop.sh" <<'SH'
d=$1 pr=$2
w() { python3 "$d/writes.py" "$d" "$@"; }
mkdir -p "$d/write-responses" || exit 2
n=$(w validate); rc=$?
if [ "$rc" -eq 1 ]; then echo "$n"; echo "writes.jsonl refused; nothing was written"; exit 3; fi
if [ "$rc" -ne 0 ]; then echo "$n"; exit 2; fi
i=0
while [ "$i" -lt "$n" ]; do
  for part in reply action; do
    after=
    while :; do
      next=$(w next "$i" "$part" $after) || exit 2
      set -- $next
      [ "$1" = skip ] && break
      base="$d/write-responses/$i.$2"
      if [ "$1" = reply ]; then
        gh api --method POST "repos/{owner}/{repo}/pulls/$pr/comments/$3/replies" --input "$base.request.json" \
          > "$base.response.json" 2> "$base.stderr"
      else
        gh api graphql --input "$base.request.json" > "$base.response.json" 2> "$base.stderr"
      fi
      w record "$i" "$2" "$?" || exit 2
      case $2 in *-read*) after=--no-read ;; *) break ;; esac
    done
  done
  i=$((i + 1))
done
w summary
SH
sh "$d/write-loop.sh" "$d" "$pr"
```

The loop validates the whole file before its first write. A row that is not a JSON object, lacks or adds a field, has a mistyped value, lacks an id its operation needs (a reply needs `comment_id` and `thread_id`, a thread action needs `thread_id`), repeats an id, a reply body to one comment, or an action on one thread, or puts any row after its thread's action row refuses the file. The loop then prints one line per violation and `writes.jsonl refused; nothing was written`, and exits 3. Otherwise it takes items in file order, one write at a time. It posts the reply when `body` is non-null and performs the thread action only after every reply on that thread is confirmed. Bodies travel as JSON files through `--input`, never as shell code, so every character arrives unchanged. A failed item does not stop the items after it.

Each attempt keeps its request, raw response, and stderr under `write-responses/`. Before its `gh` call it appends a started row to `write-results.jsonl`, and after the call a compact result row: item, step, kind (`write`, `read`, or `skip`), target, body digest, exit, outcome, reason, returned URL, created comment id or `isResolved`, and the file paths. A reply is `confirmed` only when the response carries an integer `id`, an `html_url`, and an `in_reply_to_id` equal to the target comment. A thread action is `confirmed` only when it returns the requested `isResolved`, and a returned opposite state is `failed`. An exit 0 without those fields is `ambiguous`. A non-zero exit is `failed` for GraphQL errors or an HTTP 4xx refusal other than 408 or 429, and `ambiguous` otherwise. A thread action while any reply on its thread is not confirmed is recorded `blocked` and checked again on a rerun, and an action already in the requested state or `none` is `skipped`. The loop prints one line per attempt, then `writes: <n> confirmed, <n> not required, <n> unresolved` with one `unresolved` line per required operation that is not confirmed. It exits 0 only when none is unresolved and 1 otherwise. Exit 2 means the loop could not run.

After reading the results, reconcile by running the same block again. It re-validates and skips every confirmed operation, matching item, target, and exact body digest. An attempt with a started row and no result row counts as `ambiguous`. For an operation whose last attempt was `ambiguous`, it first reads that thread's `isResolved`, the posting identity (`viewer`), and the thread's last 100 comments. A reply from that identity to the target comment with the exact body, stable trailer included, or the requested thread state confirms the operation without writing; that identity match ignores a trailing `[bot]`. A read showing neither permits the single retry of that operation alone. A failed read, or a thread with comments before the window, stays `ambiguous` with nothing retried. Each operation has at most two write attempts across every run against one results file, and a `failed` refusal is not retried. A reply confirmed before a failed action is never posted again, and a reply confirmed on a rerun is followed by its still-required action in the same run. Report every `unresolved` line as a reply or thread that failed to publish; never claim it closed.
