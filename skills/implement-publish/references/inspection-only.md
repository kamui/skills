# Inspection only

With `execution=none`, run no project code for verification. This overrides instructions to run checks in `SKILL.md` and any skill the user names. Skip tests, probes, builds, linters, acceptance exercises, installs and setup, both before review and after fixes. Don't import the project's modules. The same limits apply to a copy in a temporary directory. Never run checks by another route or through a subagent.

Use Git and trusted review scripts and read CI results as usual. Harness restrictions and publication rules still apply. Never bypass a Git hook, even if it runs project code.

Trace the code. Reuse results only under Supplied checks in `review-code`'s `references/review-evidence.md`. Read the output and match the scope, inputs, environment and head.

In the evidence summary, list each check you would have run as a gap unless usable evidence covers it. Mark each required check and name what requires it. Only the user, the caller, an issue or spec, or an existing base-branch rule can require a check. Pass `execution=none` and the gaps to every local review.

Continue without asking. Missing optional checks never block publication. Fix everything else first. When only required evidence is missing, `review-code` returns `Incomplete`. Stop at the gate and name the missing evidence. Don't push, create or update a pull request, or repeat the review for the same missing evidence.

In the pull request, state only the relevant gap, such as "The regression test hasn't run at this head." Never claim an unrun check passed. Keep private commands, local paths and the setting out of public text.

In the private result, even on an early stop, say verification ran no project code. List required checks that still lack evidence separately from optional gaps. If a hook ran project code, say so.
