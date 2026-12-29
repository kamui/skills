# Inspection only

With `execution=none`, run no project code for verification. This overrides instructions to run checks in the main skill and any skill the user names.

Skip tests, probes, builds, linters, acceptance exercises, installs, and setup. Don't import project modules. These restrictions apply throughout the task, including to temporary copies and subagents.

Use Git, trusted review scripts, and existing CI results. Never bypass a Git hook, even if it runs project code.

## Verification

Trace the code. Reuse evidence according to the Supplied checks section of `<review-code root>/references/review-evidence.md`.

In the evidence summary, list each check you would have run as a gap unless usable evidence covers it. Pass `execution=none` and the gaps to every reviewer.

Continue without asking. Follow the [publication gate](../SKILL.md#gate).

## Reporting

In the pull request, describe only the relevant gap. Keep commands, local paths, and the execution setting private. Never claim an unrun check passed.

In every private report, including early stops, state that verification ran no project code. Disclose any hooks that ran project code. Separate missing required evidence from optional gaps.
