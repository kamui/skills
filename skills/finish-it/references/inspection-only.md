# Inspection only

With `execution=none`, neither you nor your subagents may run project code for verification. Never bypass Git hooks, even if they run project code. Never switch to `auto` or ask on the pull request for permission to run a check.

Follow [Verification gaps](verification-gaps.md). In each private report, state that you used `execution=none` and ran no project code for verification. Note any Git hook that ran project code.
