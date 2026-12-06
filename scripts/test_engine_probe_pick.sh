#!/bin/bash
# Behavioural test of the engine-probe replay step (scripts/engine_probe_pick.sh).
# A scratch bare remote is built per run; no network and no real branch are touched.
# Checks: a clean replay pushes; an empty replay is the idempotent no-op; a conflicting replay
# FAILS (exit non-zero, nothing pushed). The last one is the regression: the earlier block exited 0.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$HERE/engine_probe_pick.sh"
PASS=0; FAIL=0
check() { if [ "$2" = "0" ]; then PASS=$((PASS+1)); echo "ok   $1"; else FAIL=$((FAIL+1)); echo "FAIL $1"; fi; }

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
R="$T/remote.git"
git init -q --bare "$R"
git init -q -b main "$T/seed"
git -C "$T/seed" config user.email t@t; git -C "$T/seed" config user.name t
echo base > "$T/seed/f.txt"; git -C "$T/seed" add f.txt; git -C "$T/seed" commit -qm base
BASE=$(git -C "$T/seed" rev-parse HEAD)
git -C "$T/seed" push -q "$R" HEAD:refs/heads/main
# Fail loudly if the base is missing: a harness that silently has no base proves nothing.
git -C "$R" rev-parse --verify -q refs/heads/main >/dev/null || { echo "harness: no base on main"; exit 2; }
# The tip moves on: f.txt diverges from the probe's base, so a probe that edits f.txt conflicts.
# The tip is a child of BASE that edits f.txt. Clone the base first, so the tip really follows it.
git clone -q "$R" "$T/tipper" 2>/dev/null
git -C "$T/tipper" config user.email t@t; git -C "$T/tipper" config user.name t
git -C "$T/tipper" checkout -q --detach "$BASE"
echo tip-content > "$T/tipper/f.txt"; git -C "$T/tipper" commit -qam tip; git -C "$T/tipper" push -q origin HEAD:refs/heads/main
TIP=$(git -C "$R" rev-parse refs/heads/main)
[ "$TIP" != "$BASE" ] || { echo "harness: tip did not move past base"; exit 2; }

run_case() {  # $1 = clean | empty | conflict ; prints "rc moved" on stdout's last line
  local c="$1" W="$T/w_$1"
  git clone -q "$R" "$W" 2>/dev/null
  git -C "$W" config user.email t@t; git -C "$W" config user.name t
  git -C "$W" checkout -q --detach "$BASE"
  case "$c" in
    clean)    echo probe-output > "$W/probe.txt"; git -C "$W" add -A; git -C "$W" commit -qm probe ;;
    conflict) echo probe-output > "$W/f.txt"; git -C "$W" commit -qam probe ;;
    empty)    git -C "$W" commit -q --allow-empty -m probe ;;
  esac
  local sha before after rc
  sha=$(git -C "$W" rev-parse HEAD)
  git -C "$W" fetch -q origin main
  git -C "$W" checkout -q -B probe-commit origin/main
  before=$(git -C "$R" rev-parse main)
  ( cd "$W" && COMMIT_SHA="$sha" GITHUB_REF_NAME=main bash "$SCRIPT" >"$T/out_$c.log" 2>&1 ); rc=$?
  after=$(git -C "$R" rev-parse main)
  local moved=no; [ "$before" != "$after" ] && moved=yes
  echo "$rc $moved"
}

read -r rc moved <<<"$(run_case clean)"
check "clean replay: exit 0 and the output is pushed" "$([ "$rc" = 0 ] && [ "$moved" = yes ] && echo 0 || echo 1)"

read -r rc moved <<<"$(run_case empty)"
check "empty replay: exit 0, nothing new to push (idempotent)" "$([ "$rc" = 0 ] && echo 0 || echo 1)"

read -r rc moved <<<"$(run_case conflict)"
check "conflicting replay: exit non-zero and nothing pushed" "$([ "$rc" != 0 ] && [ "$moved" = no ] && echo 0 || echo 1)"
check "conflicting replay: the error names the failure (not 'no new commit')" \
  "$(grep -q 'cherry-pick of the probe output failed' "$T/out_conflict.log" && ! grep -q 'identical output' "$T/out_conflict.log" && echo 0 || echo 1)"

# The workflow must run exactly this script's logic. Keep the copy byte-identical.
WF="$HERE/../.github/workflows/engine-probe.yml"
check "workflow block matches scripts/engine_probe_pick.sh (no drift)" "$(
  /home/user/.venv/bin/python - "$WF" "$SCRIPT" <<'PY' 2>/dev/null
import sys
wf, sc = open(sys.argv[1]).read(), open(sys.argv[2]).read()
start = wf.index('            if git cherry-pick -x "$COMMIT_SHA"')
end = wf.index('            fi\n', wf.index('              if [ -f .git/CHERRY_PICK_HEAD ]', start)) + len('            fi\n')
block = '\n'.join(l[12:] if l.startswith('            ') else l for l in wf[start:end].splitlines()) + '\n'
body = sc[sc.index('if git cherry-pick'):]
print(0 if block.strip() == body.strip() else 1)
PY
)"

echo "$PASS checks passed, $FAIL failed"
[ "$FAIL" = 0 ]
