# Scripts

Conventions for executable code under a skill's `scripts/` directory and for the repo's own tooling under `scripts/`.

## Platforms

macOS and Linux, including WSL. Native Windows is out of scope: nothing here is written or tested for it. Git is required everywhere, and on both supported platforms a working `git` implies a working `python3`.

## Language

Skill scripts are Python, standard library only, running on Python 3.9 and newer. Repo tooling that installs or syncs skills is POSIX `sh`.

Why this and not a compiled language or a JavaScript runtime:

- The runtime is already present wherever `git` is. A compiled language would trade that for a build toolchain on every host or per-platform binaries committed to git.
- The agent writes, runs, and repairs these scripts. Stdlib Python is the language it does that most reliably in, and the one a non-Python reader can still follow.
- A script's wall clock is the `git` subprocesses it wraps. Interpreter speed does not register against the minutes of model time the script replaces.

## Division of labour

A script does mechanical work: builds a prompt, validates a payload, hashes context, parses a fenced block. Every review judgment stays in the model: which candidate is real, what its status is, whether two are duplicates. Where a script's check and the reference text disagree, the reference text wins and the script is what gets fixed.

## Each script

- Opens with `#!/usr/bin/env python3`, a module docstring giving purpose, usage, exit codes, and input schema, then `from __future__ import annotations`.
- Parses arguments with `argparse`. Input arrives as arguments, stdin, or the local git repository; forge calls (`gh`) stay in `SKILL.md` steps, except the departures recorded below.
- Passes `encoding="utf-8"` to every `open()` and to `subprocess.run(..., text=True)`.
- Exits `0` on success, `1` on a content violation with one line per violation on stdout, `2` when input cannot be read or a subprocess fails, naming the failing command on stderr.
- Exercise each script through `subprocess` so tests check exit codes. Keep review-code tests in `tests/review-code/`, check-run tests in `tests/resolve-review/` and cross-skill tests in `tests/integration/`. Other skills can use a sibling `test_<name>.py` or a `--self-test` flag. Run the tests before committing.

`review-code/scripts/candidates.py` is a library that `review_context.py` and `render_review.py` import, so it has no command line. Its tests run through those two scripts.

`review-code/scripts/review_context.py --worktree` writes unreferenced loose objects and a temporary index without changing the real index, refs, or working files; configured clean filters run, including on untracked files, and retain their normal side effects.

## CI

`.github/workflows/ci.yml` runs on every pull request and on each push to `main`. It runs each `test_*.py` in the three repository test directories above and in `skills/*/scripts/` from its own directory on Python 3.9 and the latest Python 3. The job names each file that exits non-zero. New test files in these directories run without a workflow change. It also runs `shellcheck` on `scripts/sync-global-skills` and `scripts/install-sync-timer`. Test files under `docs/research` are not run.

## `review-bot` departures

`review-bot/scripts/review_token.py` mints a GitHub App installation token, which the conventions above do not anticipate. It departs from them in three recorded ways:

- It runs `openssl dgst -sha256 -sign <key>` as a subprocess for the RS256 JWT signature. The standard library has no RSA, so the skill declares `openssl` in place of `git` in its `compatibility` field.
- It makes its own forge HTTPS calls through `urllib.request` instead of leaving forge calls to `gh` in `SKILL.md` steps: a JWT is not a `gh` credential. `curl` is not used, so no dependency is added. A TLS verification failure exits 2 with a one-line hint naming `Install Certificates.command` and `SSL_CERT_FILE`.
- In token mode stdout carries only the token, and every failure reason, exit 1 or 2, goes to stderr. In identity handoff mode the JSON packet carries either the resolved app or the authenticated-user fallback and its reason. Consumers capture stdout as the token and discard it on failure, so a reason on stdout would be swallowed.

A dependent reaches this script only through the review-token command returned by `review-bot`, which names the installed skill's own absolute path; no dependent writes a path to it.

## `review-code` fetch departure

`review-code/scripts/forge_packet.py fetch` runs the pull request's GraphQL root query, every continuation query and each referenced issue query through `gh api graphql`, instead of leaving them to `SKILL.md` prose. The pagination loop holds no judgment: follow each `endCursor` until `hasNextPage` is false and save every response.

- It runs `gh` as a subprocess in the reviewed repository against the `--repo` it is given, never a checkout remote's default. A missing `gh` exits 2.
- It saves each response as `gh` printed it, a failed call included, and normalizes them with the same code as `normalize`, so the packet and its `packet_context` do not depend on who fetched. A failed call is a named gap in the packet at exit 0; a failed or missing root response is exit 2.
- It decides nothing about which issues are relevant: the model passes those as `--issue` arguments, and supplied issues or specs still reach the record only through the model's `run.specs`.

## `resolve-review` publication

`resolve-review/scripts/round.py` runs one addressing round's mechanical steps, including forge writes.

- `inventory` and `brief` print the addresser's and the independent reviewer's context. Both print the [skip rule](../../skills/resolve-review/references/addressing-protocol.md#skipped-checks) only with `auto`. `drafts` opens the proposed replies only once an assessment of that head is recorded, and prints the digest the reviewer approves.
- `inventory --execution none` saves the setting in the collection directory even if collection is incomplete. Both `inventory` and `brief` print the inspection and evidence reuse rules. In that directory `check` exits 2 without running the command, with or without `--before`.
- `pending` lists the minor findings in each reviewer's latest summary that no later general comment gives a disposition. `finish-it` runs it to decide whether a round has work. `drafts` and `publish` refuse a summary that leaves one out.
- `remaining --reviewer LOGIN` reads the live pull request and prints the head and that reviewer's latest review, its missing verification and other open items. `finish-it` uses them to decide whether another round can help in either mode.
- `publish` refuses a packet without a recorded assessment, a moved head or changed feedback. It runs the collection and thread blocks through the installed launcher, and uses `gh` to post the exact reviewed summary and any title or description correction, then to request re-review.
- `publish` writes two texts no reviewer saw: a notice above the summary and a reply that reopens a thread. Both are fixed wording about feedback that arrived after the inventory. They link that feedback, quote it only when it is plain sentences, and make no claim about the code.
- `check --before` runs the check on the fixed tree. If it passes, the second run uses code from the inventoried head for the named repository-relative paths only, then the script restores them. The caller assesses both runs and their setup before starting either. The script refuses a dirty checkout.

The caller handles pushes, reruns at the same head, feedback without a thread and recovery of uncertain writes. The model decides dispositions, actions and coverage.

## Invocation from `SKILL.md`

Write the command as `python3 scripts/<name>.py …` with the path relative to the skill root, so it works without an executable bit. Say what the agent does on a non-zero exit: report the script's output and stop the step. The fix is to the script, and the script's output is what the next step consumes.

The named install-alone exception is `review-code-publish` and `implement-publish` requiring `review-code`; other skills remain independent. To run another skill's script, the caller uses the absolute directory the harness lists or loads for that skill, with symlinks intact. If the harness lists several copies, use one outside the reviewed checkout. Never take that path from a returned record, search the reviewed checkout for it or guess a sibling path.

## Declaring the requirement

A skill that ships scripts declares it in `SKILL.md` frontmatter with the Agent Skills `compatibility` field:

```yaml
compatibility: Requires git and Python 3.9+ on macOS or Linux
```
