#!/bin/bash
# The probe-output replay step of engine-probe.yml, extracted so it can be tested. It is kept
# byte-identical to the workflow block: scripts/test_engine_probe_pick.sh checks that.
# Inputs: COMMIT_SHA (the probe commit), GITHUB_REF_NAME (the branch). Exit 0 = pushed or
# idempotent no-op; exit 1 = the output is not on the branch (never a silent success).
set -u
if git cherry-pick -x "$COMMIT_SHA" >/dev/null 2>&1; then
  git push origin "HEAD:$GITHUB_REF_NAME" || { echo "::error::probe push failed"; exit 1; }
elif [ -f .git/CHERRY_PICK_HEAD ] && git diff --cached --quiet && git diff --quiet; then
  echo "cherry-pick produced no new commit (identical output already on tip)"
  git cherry-pick --abort
else
  echo "::error::cherry-pick of the probe output failed (conflict or error); the output is not on the branch"
  if [ -f .git/CHERRY_PICK_HEAD ]; then git cherry-pick --abort; fi
  exit 1
fi
