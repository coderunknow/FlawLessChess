#!/usr/bin/env python3
"""Fail-closed cancellation of superseded PENDING dispatch runs.

Operational recovery tool for the heavy-benchmark queue (see
.github/workflows/cancel-stale-runs.yml and docs/WORKFLOW_CONCURRENCY.md).
It acts ONLY on the exact run ids listed in the marker file and only while
each run's head_sha still matches the recorded value.

State policy (fail closed — anything unexpected is a hard error, never a
silent skip):

* ``pending`` / ``queued`` — scheduled but not started: cancel.  (2026-12-01
  hardening: the Actions API reports ``pending`` for runs waiting on a
  concurrency-group slot and ``queued`` for runs waiting on a runner; the
  first inline version cancelled only ``queued`` and silently skipped
  ``pending`` runs with exit 0, so a stale run that had not yet been admitted
  to the runner queue would never be cancelled and the recovery would fail
  without any signal.  Both unstarted states are now cancelled.)
* ``in_progress`` — NEVER touched; encountering one is a hard error (the
  running campaign must not be cancelled).
* ``completed`` — skipped only when the marker's premise holds: the run is
  ``cancelled`` (idempotent re-runs of the marker) or a resolve-only no-op
  placeholder that never played games.  A completed run that did real work
  (shard/aggregation jobs) contradicts the marker's ``superseded pending, no
  evidence`` claim and is a hard error.  The run stays visible in the run
  history and nothing is deleted or rewritten.
* ``requested`` / ``waiting`` / anything else — hard error: an ambiguous
  pre-start state needs a human decision, not a guess.

Post-cancel audit: a run can start between the status read and the cancel
call (a small race), and a cancel request can return success without the run
actually moving.  After every cancellation the tool re-reads the run: if any
job has started (cancel/start race) or the run is still ``pending``/
``queued``/``in_progress`` after a short settle window (no-op cancel), the
tool fails loudly so the incident is never silent.

Usage:
    python3 scripts/cancel_stale_runs.py --marker benches/cancel-stale-runs.json
    python3 scripts/cancel_stale_runs.py --marker ... --dry-run
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

UNSTARTED_STATES = {"pending", "queued"}
SKIP_STATES = {"completed"}
AMBIGUOUS_STATES = {"requested", "waiting"}


class CancelPolicyError(Exception):
    """A fail-closed refusal: the run state is unsafe or unexpected."""


def plan_action(status: str, conclusion: str | None) -> str:
    """Decide what to do with one marker entry from its API run state.

    Returns ``"cancel"`` (scheduled, not started), ``"skip"`` (already
    finished — idempotent) and raises :class:`CancelPolicyError` for every
    state that must not be guessed at (``in_progress``, ``requested``,
    ``waiting``, unknown/empty).  A ``completed`` run is only a legitimate
    skip once :func:`completed_skip_is_premised` has accepted it.
    """
    if status in UNSTARTED_STATES:
        return "cancel"
    if status in SKIP_STATES:
        return "skip"
    if status == "in_progress":
        raise CancelPolicyError(
            "run is in_progress — refusing to touch a running campaign"
        )
    if status in AMBIGUOUS_STATES:
        raise CancelPolicyError(
            f"run is {status} (ambiguous pre-start state) — refusing to guess; "
            "a human must decide"
        )
    raise CancelPolicyError(f"unexpected run status {status!r} — refusing to act")


def completed_skip_is_premised(conclusion: str | None, job_names: list[str]) -> bool:
    """Is a completed run a legitimate idempotent skip?

    The marker's premise is that a listed run was a superseded *pending*
    dispatch that never played games (a cancelled run, or a no-op placeholder
    that only ran its resolve job).  A run that completed with real work
    (shard jobs, aggregation) contradicts that premise — silently skipping it
    would let the recovery continue on a false claim.  Fail closed instead.

    * ``conclusion == "cancelled"`` — cancelled as planned: idempotent skip.
    * otherwise — only a resolve-only run (the deliberate-dispatch gate
      exiting ``run=false``) may be skipped; anything else is a hard error.
    """
    if conclusion == "cancelled":
        return True
    return all(name == "resolve" for name in job_names)


def validate_marker(data: object) -> list[dict]:
    """Validate the marker document fail-closed; return its run entries."""
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise CancelPolicyError("marker schema must be 1")
    runs = data.get("runs")
    if not isinstance(runs, list) or not runs:
        raise CancelPolicyError("marker runs list is empty")
    for entry in runs:
        if not isinstance(entry, dict):
            raise CancelPolicyError(f"invalid entry: {entry!r}")
        rid = entry.get("run_id")
        if not isinstance(rid, int) or rid <= 0:
            raise CancelPolicyError(f"invalid entry: {entry!r}")
        sha = entry.get("head_sha")
        # A git commit SHA is 40 (or 64 for SHA-256 repos) hex characters.
        # A truncated value can never equal the API's head_sha, so it would
        # surface as a misleading "head_sha drifted" at cancel time (the
        # 2026-12-01 run 46684482445 failure). Refuse the marker up front.
        if not isinstance(sha, str) or len(sha) not in (40, 64) \
                or any(c not in "0123456789abcdef" for c in sha):
            raise CancelPolicyError(
                f"entry {rid}: head_sha {sha!r} is not a full 40-character "
                f"commit sha (length {len(sha) if isinstance(sha, str) else 'n/a'})"
            )
        if not entry.get("label"):
            raise CancelPolicyError(f"entry {rid}: label is required")
    seen = set()
    for entry in runs:
        if entry["run_id"] in seen:
            raise CancelPolicyError(f"entry {entry['run_id']}: run_id listed twice")
        seen.add(entry["run_id"])
    return runs


class GhClient:
    """Thin wrapper over `gh api` so tests can inject a fake."""

    def __init__(self, repo: str) -> None:
        self.repo = repo

    def _gh(self, *args: str) -> dict:
        out = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
        if out.returncode != 0:
            raise CancelPolicyError(f"API call failed: {out.stderr[:300]}")
        try:
            return json.loads(out.stdout)
        except ValueError as exc:
            raise CancelPolicyError(f"API returned non-JSON: {exc}") from exc

    def get_run(self, run_id: int) -> dict:
        return self._gh(f"/repos/{self.repo}/actions/runs/{run_id}")

    def get_jobs(self, run_id: int) -> list[dict]:
        data = self._gh(f"/repos/{self.repo}/actions/runs/{run_id}/jobs")
        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            raise CancelPolicyError(f"run {run_id}: jobs payload is not a list")
        return jobs

    def cancel_run(self, run_id: int) -> None:
        self._gh("-X", "POST", f"/repos/{self.repo}/actions/runs/{run_id}/cancel")


def process_marker(entries: list[dict], client, *, dry_run: bool = False,
                   log=print, sleep=None) -> int:
    """Apply the state policy to every marker entry. Returns 0 on success."""
    import time
    if sleep is None:
        sleep = time.sleep
    cancelled: list[int] = []
    skipped: list[int] = []
    for entry in entries:
        rid, want = entry["run_id"], entry["head_sha"]
        label = entry.get("label", "")
        run = client.get_run(rid)
        got = run.get("head_sha")
        if got != want:
            raise CancelPolicyError(f"run {rid}: head_sha drifted: {got} != {want}")
        status = run.get("status") or ""
        conclusion = run.get("conclusion")
        action = plan_action(status, conclusion)
        if action == "skip":
            job_names = [j.get("name") or "" for j in client.get_jobs(rid)]
            if not completed_skip_is_premised(conclusion, job_names):
                raise CancelPolicyError(
                    f"run {rid}: completed/{conclusion} with work jobs "
                    f"{job_names} — the marker's 'superseded pending, no "
                    "evidence' premise is false; correct the marker before "
                    "re-running"
                )
            log(f"run {rid}: status={status} conclusion={conclusion} — skip")
            skipped.append(rid)
            continue
        if dry_run:
            log(f"run {rid}: status={status} — would cancel ({label})")
            continue
        client.cancel_run(rid)
        # Verify the effect instead of trusting the request: a cancel request
        # can return success while the run stays pending/queued (observed on
        # the retained heavy queue), so poll until the run leaves the
        # unstarted/running states — or fail closed.
        reread: dict = run
        for _ in range(5):
            reread = client.get_run(rid)
            after = reread.get("status") or ""
            if after not in UNSTARTED_STATES and after != "in_progress":
                break
            sleep(2)
        else:
            raise CancelPolicyError(
                f"run {rid}: still {after} after a successful cancel request — "
                "the cancellation did not take effect; do not trust the queue"
            )
        # Post-cancel audit (fail closed): if the run started between the
        # status read and the cancel call, the campaign run was just cancelled
        # and that must never pass silently.
        jobs = client.get_jobs(rid)
        started = [j.get("id") for j in jobs if j.get("started_at")]
        if started:
            raise CancelPolicyError(
                f"run {rid}: INCIDENT — cancelled but job(s) {started} had "
                "already started; the cancel raced a start. Investigate the "
                "run before trusting the queue."
            )
        log(f"run {rid}: cancelled (was {status}; now "
            f"{after}/{reread.get('conclusion')}) ({label})")
        cancelled.append(rid)
    log(f"cancelled={cancelled} skipped={skipped}")
    log("done")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--marker", required=True, help="path to the marker JSON")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--dry-run", action="store_true",
                    help="report planned actions without cancelling")
    args = ap.parse_args()
    try:
        with open(args.marker, encoding="utf-8") as fh:
            data = json.load(fh)
        entries = validate_marker(data)
        client = GhClient(args.repo)
        return process_marker(entries, client, dry_run=args.dry_run)
    except CancelPolicyError as exc:
        print(f"::error::cancel-stale-runs: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        print(f"::error::cancel-stale-runs: marker unreadable: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
