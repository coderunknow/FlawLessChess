#!/usr/bin/env python3
"""Validation provenance for parallel play (review P1, 2026-12-02).

The previous shard job read `analysis.json` from the frozen-target checkout, so the
code under test could decide whether its own games were played in parallel. The
decision now comes from scripts/parallel_policy.py, evaluated by the resolve job
from the workflow checkout, against a pinned SHA-256. Four regressions:

  R1. A frozen target without the validation artifact runs serial and does not crash.
  R2. Confirmatory evidence stays serial, even with a valid positive record.
  R3. A tampered record cannot enable parallel play: a hash mismatch, malformed
      JSON, a missing verdict or a negative verdict all stay serial.
  R4. A legitimately validated, pinned record follows the policy for non-confirmatory
      purposes, capped by the runner's vCPU count.

Plus wiring: the shard job no longer reads the validation record itself.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import parallel_policy as pp  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, msg: str) -> bool:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {msg}")
    return cond


def write(path: Path, data: bytes) -> str:
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


tmp = Path(tempfile.mkdtemp(prefix="parallel-policy-"))
positive = json.dumps({"verdict_accept_parallel": True, "gates": {}}).encode()
negative = json.dumps({"verdict_accept_parallel": False, "gates": {}}).encode()

# ---------------------------------------------------------------------------
# Pinned digest and the committed record.
# ---------------------------------------------------------------------------
committed = ROOT / pp.VALIDATION_RECORD
check(committed.is_file(), "the committed validation record exists in the workspace")
check(hashlib.sha256(committed.read_bytes()).hexdigest() == pp.VALIDATION_RECORD_SHA256,
      "pinned digest equals the committed record (edit the pin with the record, never silently)")
live = pp.decide("pilot", record_path=str(committed))
check(live["allowed"] is False, "the committed record (verdict false) does not enable parallel play")

# ---------------------------------------------------------------------------
# R1. Frozen target without the artifact: serial, no crash.
# ---------------------------------------------------------------------------
absent = pp.decide("pilot", record_path=str(tmp / "missing" / "analysis.json"))
check(absent["allowed"] is False and "absent" in absent["reason"],
      "R1: an absent validation record is serial by default")
check(pp.games_for_runner(absent, 8) == 1, "R1: an absent record gives one game at a time on any runner")

# ---------------------------------------------------------------------------
# R2. Confirmatory stays serial even with a valid positive record.
# ---------------------------------------------------------------------------
good = tmp / "good.json"
good_sha = write(good, positive)
conf = pp.decide("confirmatory", record_path=str(good), expected_sha256=good_sha)
check(conf["allowed"] is False, "R2: confirmatory is never allowed parallel play")
check(pp.games_for_runner(conf, 8) == 1, "R2: confirmatory plays one game at a time on any runner")

# ---------------------------------------------------------------------------
# R3. A tampered record cannot enable parallel play.
# ---------------------------------------------------------------------------
tampered = tmp / "tampered.json"
write(tampered, positive)  # content is positive, but the pinned digest is for a different file
tam = pp.decide("pilot", record_path=str(tampered), expected_sha256=good_sha.replace("a", "b", 1))
check(tam["allowed"] is False and "SHA-256" in tam["reason"],
      "R3: a positive record whose digest is not pinned is ignored")
check(pp.decide("pilot", record_path=str(tampered), expected_sha256=pp.VALIDATION_RECORD_SHA256)["allowed"] is False,
      "R3: a positive record cannot pass against the shipped digest")
bad_json = tmp / "bad.json"
bad_sha = write(bad_json, b"{not json")
check(pp.decide("pilot", record_path=str(bad_json), expected_sha256=bad_sha)["allowed"] is False,
      "R3: a pinned but malformed record stays serial")
no_verdict = tmp / "nv.json"
nv_sha = write(no_verdict, json.dumps({"gates": {}}).encode())
check(pp.decide("pilot", record_path=str(no_verdict), expected_sha256=nv_sha)["allowed"] is False,
      "R3: a pinned record without a verdict stays serial")
truthy = tmp / "truthy.json"
tr_sha = write(truthy, json.dumps({"verdict_accept_parallel": "true"}).encode())
check(pp.decide("pilot", record_path=str(truthy), expected_sha256=tr_sha)["allowed"] is False,
      "R3: a non-boolean verdict is not accepted")
neg = tmp / "neg.json"
neg_sha = write(neg, negative)
check(pp.decide("pilot", record_path=str(neg), expected_sha256=neg_sha)["allowed"] is False,
      "R3: a pinned negative verdict stays serial")
check(pp.games_for_runner({"allowed": True, "max_games": 4}, 1) == 1,
      "R3: a single-vCPU runner is serial even when allowed")

# ---------------------------------------------------------------------------
# R4. A legitimately validated, pinned record follows the policy.
# ---------------------------------------------------------------------------
ok = pp.decide("pilot", record_path=str(good), expected_sha256=good_sha)
check(ok["allowed"] is True and ok["max_games"] == pp.MAX_PARALLEL_GAMES,
      "R4: a pinned positive record allows parallel play for non-confirmatory purposes")
check(pp.games_for_runner(ok, 2) == 2, "R4: two vCPUs give two concurrent games")
check(pp.games_for_runner(ok, 8) == pp.MAX_PARALLEL_GAMES, "R4: the game count is capped at the policy maximum")
check(pp.games_for_runner(ok, 1) == 1, "R4: one vCPU stays serial")
check(pp.decide("control", record_path=str(good), expected_sha256=good_sha)["allowed"] is True,
      "R4: control evidence follows the same policy")

# ---------------------------------------------------------------------------
# Wiring: decided in resolve from the workflow checkout; the shard never reads the record.
# ---------------------------------------------------------------------------
wf = (ROOT / ".github" / "workflows" / "rating-run.yml").read_text(encoding="utf-8")
run_start = wf.index("      - name: Run tournament shard (match.py)")
run_end = wf.index("      - name: Record post-shard cgroup usage")
run_step = wf[run_start:run_end]
check("analysis.json" not in run_step, "the shard step no longer reads the validation record")
check("parallel_decide(purpose)" in wf, "resolve decides parallel play from the workflow checkout")
check('cfg["parallel_policy"]' in wf, "the decision is published in the dispatch configuration")
check("parallel_policy" in run_step and "policy.get(\"allowed\") is True" in run_step,
      "the shard applies the published decision and defaults to serial")

# ---------------------------------------------------------------------------
# Line-ending protection of the pinned record (Windows hosted failure, run 46867429869).
# A Windows checkout with core.autocrlf rewrites LF to CRLF, which changes the digest.
# The record must carry `-text` in .gitattributes so git never converts it.
# ---------------------------------------------------------------------------
import subprocess  # noqa: E402

_attr = subprocess.run(
    ["git", "-C", str(ROOT), "check-attr", "text", "--", pp.VALIDATION_RECORD],
    capture_output=True, text=True, check=False,
)
check(_attr.returncode == 0 and _attr.stdout.strip().endswith(": text: unset"),
      "the pinned validation record is protected from line-ending conversion (-text)")

print(f"\n{PASS} checks passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
