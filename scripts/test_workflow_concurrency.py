#!/usr/bin/env python3
"""Regression tests for the repository-wide GitHub Actions concurrency policy.

The policy (docs/WORKFLOW_CONCURRENCY.md) exists because two 60-shard benchmark
campaigns once consumed essentially the entire shared runner pool and starved
unrelated CI. These tests parse the REAL workflow files and fail closed:

  * every workflow must carry exactly one explicit ``# concurrency-policy:``
    class marker (a brand-new workflow cannot silently bypass the policy);
  * heavy benchmark workflows share ONE retained queue (``queue: max``) and
    never cancel running or pending runs;
  * every heavy/medium matrix pins ``strategy.max-parallel`` within its budget
    and keeps ``fail-fast: false`` where partial evidence matters;
  * the AGGREGATE concurrent heavy-job count per workflow run is proved from
    the needs graph (max-weight antichain), not assumed per matrix;
  * ``cancel-in-progress: true`` and single-pending (non-``max``) queues are
    rejected wherever benchmark requests must be retained.

Budgets are deliberate and documented: HEAVY_BUDGET = 64 (raised from the
initial 16 by the 2026-12-01 campaign-completion amendment — see
docs/WORKFLOW_CONCURRENCY.md), MEDIUM_BUDGET = 8. Changing them is
a policy change: update docs/WORKFLOW_CONCURRENCY.md and these constants
together, on purpose.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - CI installs pyyaml alongside chess
    print("PyYAML is required for the workflow concurrency policy tests")
    raise


class _NoDuplicateKeyLoader(yaml.SafeLoader):
    """PyYAML silently overwrites duplicate mapping keys; GitHub's workflow
    parser rejects them and fails every run of the workflow with zero jobs
    (observed 2026-12-01: a double `fetch-depth:` in cancel-stale-runs.yml
    broke every cancellation for ~40 minutes). This loader refuses them."""


def _construct_mapping_checking_duplicates(loader, node, deep=False):
    seen = set()
    for key_node, _value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if isinstance(key, list):
            key = tuple(key)
        if key in seen:
            raise yaml.YAMLError(f"duplicate mapping key {key!r} in workflow file")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_NoDuplicateKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping_checking_duplicates,
)

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

HEAVY_BUDGET = 64
MEDIUM_BUDGET = 8
HEAVY_GROUP = "flawlesschess-heavy-benchmark-queue"
MEDIUM_GROUP = "flawlesschess-medium-integration-queue"
VALID_CLASSES = {
    "heavy-benchmark",
    "medium-integration",
    "light-ci",
    "light-utility",
}
BENCHMARK_MATRIX_AXES = {"shard_index", "replicate", "variant"}
BENCHMARK_STEP_RE = re.compile(
    r"(^|[\s/'\"])scripts/(match|relative_benchmark|reduce_for_offline)\.py[\s'\"]"
)
MARKER_RE = re.compile(r"^#\s*concurrency-policy:\s*([a-z-]+)\s*$", re.MULTILINE)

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


class Workflow:
    def __init__(self, path: pathlib.Path):
        self.path = path
        self.rel = str(path.relative_to(ROOT))
        # utf-8 explicitly: the workflow text carries em-dashes (e.g. the
        # screen-cleanup "not available — left alone" message) and a locale
        # default read (cp1252 on windows-latest) mojibakes them, which fails
        # the substring checks only on Windows (seen 2026-12-01).
        self.text = path.read_text(encoding="utf-8")
        self.data = yaml.safe_load(self.text) or {}
        markers = MARKER_RE.findall(self.text)
        self.markers = markers
        self.policy = markers[0] if len(markers) == 1 else None
        self.name = self.data.get("name", path.stem)

    # ---- structural accessors -------------------------------------------------
    def jobs(self) -> dict:
        return self.data.get("jobs") or {}

    def workflow_concurrency(self) -> dict | None:
        c = self.data.get("concurrency")
        return c if isinstance(c, dict) else None

    def all_concurrency_blocks(self) -> list[tuple[str, dict]]:
        blocks = []
        w = self.workflow_concurrency()
        if w is not None:
            blocks.append(("(workflow)", w))
        for jn, j in self.jobs().items():
            if isinstance(j, dict) and isinstance(j.get("concurrency"), dict):
                blocks.append((jn, j["concurrency"]))
        return blocks

    def matrix_jobs(self) -> list[tuple[str, dict, dict]]:
        out = []
        for jn, j in self.jobs().items():
            strat = (j or {}).get("strategy") or {}
            if isinstance(strat.get("matrix"), dict):
                out.append((jn, j, strat))
        return out

    def needs(self, job_name: str) -> list[str]:
        n = self.jobs()[job_name].get("needs") or []
        return [n] if isinstance(n, str) else list(n)

    def reaches(self, a: str, b: str) -> bool:
        """True if job b is reachable from a through `needs` (a runs before b)."""
        seen, stack = set(), [a]
        while stack:
            cur = stack.pop()
            for nxt in self.needs(cur):
                if nxt == b:
                    return True
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return False

    def job_weight(self, job_name: str) -> int:
        """Concurrent-job weight: max-parallel for matrices, 1 for singletons."""
        j = self.jobs()[job_name]
        strat = j.get("strategy") or {}
        if isinstance(strat.get("matrix"), dict):
            mp = strat.get("max-parallel")
            return int(mp) if isinstance(mp, int) and not isinstance(mp, bool) else 0
        return 1

    def peak_concurrent_jobs(self) -> int:
        """Max-weight antichain: jobs that can execute simultaneously (no
        needs-ordering between any pair) with the sum of their weights."""
        names = list(self.jobs())
        worst = 0
        for mask in range(1 << len(names)):
            subset = [names[i] for i in range(len(names)) if mask & (1 << i)]
            ordered = any(
                self.reaches(a, b) or self.reaches(b, a)
                for i, a in enumerate(subset)
                for b in subset[i + 1 :]
            )
            if not ordered:
                worst = max(worst, sum(self.job_weight(n) for n in subset))
        return worst

    def has_benchmark_shape(self) -> bool:
        for _, _j, strat in self.matrix_jobs():
            axes = set(strat.get("matrix") or {})
            if axes & BENCHMARK_MATRIX_AXES:
                return True
        for _jn, j in self.jobs().items():
            for step in (j or {}).get("steps") or []:
                run = step.get("run") if isinstance(step, dict) else None
                if isinstance(run, str) and BENCHMARK_STEP_RE.search(run):
                    return True
        return False

    def has_long_running_matrix_job(self) -> bool:
        for _jn, _j, _strat in self.matrix_jobs():
            t = _j.get("timeout-minutes")
            if isinstance(t, int) and t >= 60:
                return True
        return False


def load_workflows() -> list[Workflow]:
    return [Workflow(p) for p in sorted(WORKFLOWS.glob("*.yml"))]


# ---------------------------------------------------------------------------
# 1. Classification: a new workflow cannot bypass the policy.
# ---------------------------------------------------------------------------
def test_workflow_files_have_no_duplicate_mapping_keys() -> None:
    # GitHub's parser rejects duplicate keys (PyYAML does not), so a duplicate
    # silently breaks the workflow in CI while every local check stays green.
    for path in sorted(WORKFLOWS.glob("*.yml")):
        try:
            yaml.compose(str(path), Loader=_NoDuplicateKeyLoader)
            ok = True
            err = ""
        except yaml.YAMLError as exc:
            ok, err = False, str(exc)
        check(
            ok,
            f"{path.relative_to(ROOT)}: {err or 'unexpected compose success'}",
        )


def test_every_workflow_has_exactly_one_policy_class() -> None:
    for wf in load_workflows():
        check(
            wf.policy in VALID_CLASSES,
            f"{wf.rel}: needs exactly one '# concurrency-policy: <class>' marker "
            f"with class in {sorted(VALID_CLASSES)}; found markers={wf.markers}",
        )


# ---------------------------------------------------------------------------
# 2. Heavy workflows share the retained benchmark queue.
# ---------------------------------------------------------------------------
def test_heavy_workflows_share_the_retained_benchmark_queue() -> None:
    for wf in load_workflows():
        if wf.policy != "heavy-benchmark":
            continue
        c = wf.workflow_concurrency()
        if not check(
            c is not None,
            f"{wf.rel}: heavy-benchmark workflow is missing the shared concurrency group",
        ):
            continue
        check(
            c.get("group") == HEAVY_GROUP,
            f"{wf.rel}: heavy group must be '{HEAVY_GROUP}', got {c.get('group')!r}",
        )
        check(
            c.get("queue") == "max",
            f"{wf.rel}: heavy queue must be 'max' so pending runs are retained, "
            f"got {c.get('queue')!r}",
        )
        check(
            c.get("cancel-in-progress") is not True,
            f"{wf.rel}: heavy queue must never set cancel-in-progress: true",
        )


# ---------------------------------------------------------------------------
# 3. No benchmark-family workflow cancels running work.
# ---------------------------------------------------------------------------
def test_no_cancel_in_progress_in_benchmark_families() -> None:
    for wf in load_workflows():
        if wf.policy not in ("heavy-benchmark", "medium-integration"):
            continue
        for where, block in wf.all_concurrency_blocks():
            check(
                block.get("cancel-in-progress") is not True,
                f"{wf.rel} ({where}): cancel-in-progress: true is forbidden in the "
                "benchmark families — it discards running work",
            )


# ---------------------------------------------------------------------------
# 4. Heavy matrices are explicitly capped within the budget.
# ---------------------------------------------------------------------------
def test_heavy_matrices_have_explicit_budgeted_max_parallel() -> None:
    for wf in load_workflows():
        if wf.policy != "heavy-benchmark":
            continue
        for jn, _j, strat in wf.matrix_jobs():
            mp = strat.get("max-parallel")
            check(
                isinstance(mp, int) and not isinstance(mp, bool) and 1 <= mp <= HEAVY_BUDGET,
                f"{wf.rel}:{jn}: heavy matrix must set strategy.max-parallel to an "
                f"integer in 1..{HEAVY_BUDGET}, got {mp!r}",
            )
            check(
                strat.get("fail-fast") is False,
                f"{wf.rel}:{jn}: heavy matrix must set fail-fast: false so partial "
                "evidence and recovery survive",
            )


# ---------------------------------------------------------------------------
# 5. AGGREGATE heavy concurrency is enforced, not assumed per matrix.
# ---------------------------------------------------------------------------
def test_heavy_aggregate_concurrency_within_budget() -> None:
    for wf in load_workflows():
        if wf.policy != "heavy-benchmark":
            continue
        peak = wf.peak_concurrent_jobs()
        check(
            peak <= HEAVY_BUDGET,
            f"{wf.rel}: needs-graph peak concurrent heavy jobs is {peak} "
            f"(> {HEAVY_BUDGET}); independent matrices must be sequenced or "
            "capped so their combined execution fits the budget",
        )


# ---------------------------------------------------------------------------
# 6. Medium matrices are capped too.
# ---------------------------------------------------------------------------
def test_medium_matrices_capped() -> None:
    for wf in load_workflows():
        if wf.policy != "medium-integration":
            continue
        for jn, _j, strat in wf.matrix_jobs():
            mp = strat.get("max-parallel")
            check(
                isinstance(mp, int) and not isinstance(mp, bool) and 1 <= mp <= MEDIUM_BUDGET,
                f"{wf.rel}:{jn}: medium matrix must set strategy.max-parallel to an "
                f"integer in 1..{MEDIUM_BUDGET}, got {mp!r}",
            )
            check(
                strat.get("fail-fast") is False,
                f"{wf.rel}:{jn}: medium matrix must set fail-fast: false",
            )
        peak = wf.peak_concurrent_jobs()
        check(
            peak <= MEDIUM_BUDGET,
            f"{wf.rel}: needs-graph peak concurrent medium jobs is {peak} "
            f"(> {MEDIUM_BUDGET})",
        )


# ---------------------------------------------------------------------------
# 7. Light work stays out of the benchmark queues.
# ---------------------------------------------------------------------------
def test_light_workflows_stay_out_of_benchmark_queues() -> None:
    groups_in_use: dict[str, str] = {}
    for wf in load_workflows():
        for where, block in wf.all_concurrency_blocks():
            g = block.get("group")
            if not isinstance(g, str):
                continue
            check(
                g not in (HEAVY_GROUP, MEDIUM_GROUP) or wf.policy in ("heavy-benchmark", "medium-integration"),
                f"{wf.rel} ({where}): group {g!r} is reserved for the benchmark "
                "families; light workflows must not join it",
            )
            if wf.policy in ("light-ci", "light-utility"):
                check(
                    not g.startswith("flawlesschess-heavy") and not g.startswith("flawlesschess-medium"),
                    f"{wf.rel} ({where}): light workflow uses benchmark-family group {g!r}",
                )
            if wf.policy == "light-ci":
                check(
                    g is None or g.startswith("flawlesschess-light-"),
                    f"{wf.rel} ({where}): light-ci must be ungrouped or use a "
                    f"'flawlesschess-light-*' group, got {g!r}",
                )
            if wf.policy == "light-utility":
                check(
                    isinstance(g, str) and g.startswith("flawlesschess-light-"),
                    f"{wf.rel} ({where}): light-utility workflows need a private "
                    f"'flawlesschess-light-*' group, got {g!r}",
                )
            # group-name uniqueness outside the two shared families
            if g in (HEAVY_GROUP, MEDIUM_GROUP):
                expected = "heavy-benchmark" if g == HEAVY_GROUP else "medium-integration"
                check(
                    wf.policy == expected,
                    f"{wf.rel} ({where}): group {g!r} only belongs to {expected} workflows",
                )
            else:
                prev = groups_in_use.get(g)
                if prev is not None and prev != wf.rel:
                    check(
                        False,
                        f"{wf.rel} and {prev} share group {g!r}; light groups must be "
                        "private per workflow or they serialize against each other",
                    )
                groups_in_use[g] = wf.rel


# ---------------------------------------------------------------------------
# 8. Queue configuration must never silently replace pending runs.
# ---------------------------------------------------------------------------
def test_queue_is_never_single_where_runs_must_be_retained() -> None:
    for wf in load_workflows():
        if wf.policy not in ("heavy-benchmark", "medium-integration", "light-utility"):
            continue
        for where, block in wf.all_concurrency_blocks():
            check(
                block.get("queue") == "max",
                f"{wf.rel} ({where}): queue must be 'max' (retain pending runs); "
                f"got {block.get('queue')!r} — the default single-pending queue "
                "silently replaces older pending runs",
            )


# ---------------------------------------------------------------------------
# 9. Benchmark-shaped work cannot be downgraded to light.
# ---------------------------------------------------------------------------
def test_benchmark_shaped_workflows_cannot_claim_light() -> None:
    for wf in load_workflows():
        if wf.policy in ("heavy-benchmark", "medium-integration"):
            continue
        check(
            not wf.has_benchmark_shape(),
            f"{wf.rel}: runs benchmark-shaped work (shard/replicate/variant matrix "
            "or scripts/match.py / scripts/relative_benchmark.py execution) but is "
            f"classified {wf.policy!r} — it must join the heavy benchmark family",
        )
        if wf.has_long_running_matrix_job():
            check(
                False,
                f"{wf.rel}: a matrix job with timeout-minutes >= 60 must be "
                "classified heavy-benchmark or medium-integration, not "
                f"{wf.policy!r}",
            )


# ---------------------------------------------------------------------------
# 10. The smoke canary can never become a campaign path.
# ---------------------------------------------------------------------------
def test_smoke_workflow_cannot_dispatch_benchmarks() -> None:
    smoke = WORKFLOWS / "concurrency-smoke.yml"
    if not smoke.exists():  # pragma: no cover - canary is optional
        return
    wf = Workflow(smoke)
    check(
        not wf.has_benchmark_shape() and not wf.has_long_running_matrix_job(),
        f"{wf.rel}: the concurrency canary must stay trivial — no benchmark "
        "machinery may be added to it",
    )
    text = wf.text
    for forbidden in ("benches/dispatch.json", "make_batch_dispatch.py", "rating-run"):
        check(
            forbidden not in text,
            f"{wf.rel}: must not reference {forbidden!r}",
        )


# ---------------------------------------------------------------------------
# 11. The stale-run cancellation marker is valid BEFORE a run needs it.
# ---------------------------------------------------------------------------
def test_cancel_stale_marker_is_valid() -> None:
    """Pin the shape of the stale-run cancellation marker before it is used.

    Run 46684482445 failed with "head_sha drifted" because the marker recorded a
    TRUNCATED commit sha for run 46680222812; the value could never equal the
    API's head_sha, so a marker typo surfaced as a drift alarm on a run nobody
    had touched. Validating every field up front turns that class of mistake
    into a marker error that names the offending field.
    """
    marker = ROOT / "benches" / "cancel-stale-runs.json"
    if not marker.exists():  # pragma: no cover - optional operational tool
        return
    data = json.loads(marker.read_text(encoding="utf-8"))
    check(data.get("schema") == 1, "cancel-stale marker: schema must be 1")
    runs = data.get("runs")
    check(isinstance(runs, list) and bool(runs), "cancel-stale marker: runs must be a non-empty list")
    seen = set()
    for entry in runs:
        rid = entry.get("run_id")
        sha = entry.get("head_sha")
        check(isinstance(rid, int) and rid > 0,
              f"cancel-stale marker: run_id {rid!r} must be a positive integer")
        check(rid not in seen, f"cancel-stale marker: run_id {rid} listed twice (idempotence)")
        seen.add(rid)
        check(isinstance(sha, str) and len(sha) == 40 and all(c in "0123456789abcdef" for c in sha),
              f"cancel-stale marker: run {rid} head_sha {sha!r} is not a full 40-character "
              f"lowercase commit sha (length {len(sha) if isinstance(sha, str) else 'n/a'}) — "
              f"a truncated value can never match the API and surfaces as a misleading "
              f"'head_sha drifted' failure at cancel time")
        check(bool(entry.get("label")), f"cancel-stale marker: run {rid} needs a label")
    path = WORKFLOWS / "cancel-stale-runs.yml"
    check(path.exists(), "cancel-stale-runs.yml exists")
    wf = Workflow(path)
    check("--name-only" in wf.text and "benches/cancel-stale-runs.json" in wf.text,
          "cancel-stale-runs.yml keeps the deliberate top-commit gate")
    check("in_progress" in wf.text,
          "cancel-stale-runs.yml refuses to touch an in_progress run")
    # A run held by the retained heavy queue reports `pending`, not `queued`
    # (verified live on 46636999827 / 46636069617: status "pending", 0 jobs).
    # Treating only `queued` as cancellable made the tool report success while
    # cancelling nothing, so the campaign stayed wedged.
    check('status == "pending"' in wf.text,
          "cancel-stale-runs.yml acts on runs the retained queue holds as 'pending'")
    check("still {after} after a successful cancel request" in wf.text
          or "still \" , after" in wf.text or "after a successful cancel request" in wf.text,
          "cancel-stale-runs.yml verifies the cancellation instead of trusting the request")
    check("failures.append" in wf.text and "sys.exit(1)" in wf.text,
          "cancel-stale-runs.yml fails closed when a requested cancellation did not take effect")
    # ...but a run that legitimately started must not abort the whole drain.
    # The marker is a queue snapshot, so a running run is a race, not an error;
    # failing on it would cancel nothing instead of everything else.
    code = "\n".join(ln for ln in wf.text.splitlines() if not ln.lstrip().startswith("#"))
    in_progress = code.split('if status == "in_progress":', 1)
    check(len(in_progress) == 2,
          "cancel-stale-runs.yml still explicitly handles an in_progress run")
    branch = in_progress[1].split("if status == \"pending\":", 1)[0]
    check("fail(" not in branch,
          "a run that started is left alone rather than aborting the drain "
          "(fail-closed must apply to unverified cancellations, not to races)")
    check("continue" in branch,
          "the in_progress branch continues to the remaining runs")
    # Superseded SCREEN cleanup must be proved, never blind: it keeps the newest
    # pending screen, verifies the cancellation, and leaves unverifiable commits
    # alone. Without this, a screen is queued per push and each holds the heavy
    # group ahead of the campaign (2026-12-01: 12 superseded screens pending).
    check("Cancel superseded screen runs" in wf.text,
          "cancel-stale-runs.yml cleans up superseded screen runs")
    check("pending[:-1]" in wf.text,
          "screen cleanup always keeps the newest pending screen (the current tree)")
    check("screen-cleanup verify" in wf.text,
          "screen cleanup verifies each cancellation instead of trusting it")
    check("not available — left alone" in wf.text,
          "screen cleanup leaves runs with unavailable commits alone")
    # ...which is only a safety net, not the normal path: it must actually have
    # the PR history to compare, or it would look like a no-op forever.
    check("fetch-depth: 0" in wf.text,
          "cancel-stale-runs checks out full history so the per-run commit diff is possible")


# ---------------------------------------------------------------------------
# 12. The deliberate-dispatch gates must key on the checked-out top commit.
# ---------------------------------------------------------------------------
def _git(repo: pathlib.Path, *args: str) -> str:
    """Run git in a scratch repo and return stdout (raises on failure)."""
    import subprocess

    env = {
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
        "PATH": os.environ.get("PATH", ""),
    }
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True,
                          text=True, env=env)
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr[:400]}")
    return done.stdout


def test_cancel_stale_gate_fails_closed_and_is_not_a_range() -> None:
    """The stale-run gate must prove its own diff, and stop when it cannot.

    This is the one instrument that can remove runs from the retained heavy
    queue, and it was silently inert: it ranged over `HEAD~1..HEAD`, so in a
    detached or shallow checkout the range is empty, empty output was read as
    "top commit does not touch the marker", and the job exited 0 having
    cancelled nothing. The marker grew to 72 entries with every pass reported
    as done.

    Both failure directions are pinned here. Statically: the gate resolves an
    explicit commit, refuses a bare range, and has no code path that returns
    success on an unreadable diff. Dynamically: the same commands are replayed
    against a real scratch repository, so the empty-range signature is
    demonstrated rather than asserted.
    """
    import subprocess

    wf = Workflow(WORKFLOWS / "cancel-stale-runs.yml")
    text = wf.text
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    check('"HEAD~1", "HEAD"' not in code and "HEAD~1 HEAD" not in code,
          "cancel-stale gate no longer ranges over a bare HEAD~1..HEAD")
    check('"rev-parse", "HEAD"' in code,
          "cancel-stale gate resolves the checked-out commit explicitly")
    check('f"{head}~1"' in code,
          "cancel-stale gate resolves the checked-out commit's parent explicitly")
    # Fail closed: a parent that cannot be resolved must stop the job, not
    # skip it. The message has to say so or the next reader debugs the queue.
    check("cannot resolve the parent" in code and "refusing to decide" in code,
          "cancel-stale gate fails closed when the parent is unresolvable")
    # The no-op exit must be reachable ONLY after a successful, non-empty-read
    # diff — i.e. it must not be the fallback for an empty stdout.
    check(len(code.split("def fail(msg)", 1)) == 2,
          "cancel-stale gate still has its fail-closed helper")
    body = code.split("def fail(msg)", 1)[1].split("marker = json.load", 1)[0]
    check("sys.exit(0)" in body,
          "cancel-stale gate has exactly one no-op exit")
    check(body.count("sys.exit(0)") == 1,
          "cancel-stale gate has exactly one no-op exit")
    check(body.index("if diff.returncode != 0") < body.index("sys.exit(0)"),
          "cancel-stale gate refuses a failed diff before any no-op exit")
    check(body.rindex("if not diff.stdout.strip()") < body.index("sys.exit(0)"),
          "cancel-stale no-op exit is guarded by a read that succeeded")

    # --- dynamic replay against a scratch repository ---------------------
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        repo = pathlib.Path(tmp)
        _git(repo, "init", "-q")
        (repo / "benches").mkdir()
        (repo / "benches" / "cancel-stale-runs.json").write_text("{}\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        (repo / "benches" / "cancel-stale-runs.json").write_text('{"schema": 1}\n')
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "marker")
        head = _git(repo, "rev-parse", "HEAD").strip()

        # The gate as fixed: resolve, then diff the resolved pair.
        parent = _git(repo, "rev-parse", f"{head}~1").strip()
        explicit = subprocess.run(
            ["git", "diff", "--name-only", parent, head, "--",
             "benches/cancel-stale-runs.json"],
            cwd=repo, capture_output=True, text=True)
        check(explicit.returncode == 0 and explicit.stdout.strip() != "",
              "fixed gate sees a marker change on a normal checkout")

        # The defect: with no history the range is empty and reads as a no-op,
        # which the old code could not tell apart from "marker untouched".
        shallow = pathlib.Path(tmp) / "shallow"
        _git(repo, "clone", "-q", "--depth", "1", "file://" + str(repo), str(shallow))
        broken = subprocess.run(
            ["git", "diff", "--name-only", "HEAD~1", "HEAD", "--",
             "benches/cancel-stale-runs.json"],
            cwd=shallow, capture_output=True, text=True)
        check(broken.stdout.strip() == "",
              "empty-range signature reproduced: a shallow clone's HEAD~1..HEAD "
              "diff is empty, which is what turned every cancellation into a no-op")
        check(broken.returncode != 0 or not broken.stdout.strip(),
              "empty range is indistinguishable from 'marker untouched' — the "
              "fixed gate must fail closed on unresolvable parents instead")
        missing_parent = subprocess.run(
            ["git", "rev-parse", f"{head}~1"],
            cwd=shallow, capture_output=True, text=True)
        check(missing_parent.returncode != 0,
              "a shallow clone cannot resolve HEAD~1, which is exactly the "
              "condition the fixed gate must not swallow")

    # The cleanup must be re-armed by the pushes that FEED the queue. While
    # the trigger was path-filtered to the marker file, ordinary pushes (docs,
    # evidence, dispatch revisions, other sessions) each added a screen that
    # holds the retained heavy queue, and nothing drained it unless a human
    # edited the marker: 58 unfinished runs by 23:50Z on 2026-12-01.
    # The drainer must not become load. An every-push trigger was tried on
    # 2026-12-02 and reverted within the hour: the top-commit gate only acts
    # when the TOP commit touches the marker, so every ordinary push produced a
    # no-op run and 32 `cancel-stale-runs` runs were pending by 00:10Z. A
    # drainer that adds 32 runs to drain the queue is the amplification this
    # workflow exists to remove.
    triggers = wf.data.get("on", wf.data.get(True)) or {}
    push = triggers.get("push")
    check("push" in triggers, "cancel-stale cleanup is armed by push")
    check(isinstance(push, dict) and isinstance(push.get("paths"), list) and push["paths"],
          "cancel-stale cleanup is path-filtered to the files that change what it "
          "does, so ordinary pushes do not each add a no-op run")
    check("benches/cancel-stale-runs.json" in json.dumps(push or {}),
          "cancel-stale cleanup still fires on the marker file")
    check("workflow_dispatch" in triggers,
          "cancel-stale cleanup remains manually dispatchable, so re-arming it "
          "never depends on editing the marker")

    # It is a drainer: it must never be serialized behind the queue it drains,
    # and `queue: max` retains every pending arrival. Grouping it accumulated 32
    # pending instances, each waiting on the one ahead of it, while the group
    # they were meant to drain sat untouched. Being group-free is safe because
    # the job is idempotent and fail-closed: exact run ids, head_sha still
    # matches, never touches an in_progress run, re-reads every cancellation.
    check(wf.workflow_concurrency() is None,
          "cancel-stale cleanup carries NO concurrency group: a drainer must not "
          "queue behind the queue it drains")
    check(wf.policy == "light-ci",
          f"cancel-stale cleanup is classified light-ci (got {wf.policy!r})")


def test_dispatch_gate_refuses_a_recovery_that_cannot_complete_the_set() -> None:
    """A recovery dispatch must cover every shard still short of games.

    Dispatch revision 77 dispatched shard 5 of A/topple-0.2.1 alone, on the
    stated belief that shard 9 had already been collected by run 46686639799.
    At that moment no `run-46686639799` directory existed in the tree or its
    history (the evidence-bridge collection was still queued), so those four
    games were uncounted, canonical held 58 of 60 shards, and a four-game
    recovery could not have completed the set. Nothing stopped it: the gate
    recomputed missing slots for the shards the dispatch NAMED and never asked
    whether the set could still be finished. (The bridge collection later
    landed at c73cc0a; the world moved on, which is why the final check below
    recomputes `missing` from committed evidence instead of pinning it.)

    The rule now lives in one testable function and the gate calls it. Both
    directions are pinned here — plus a replay of the exact revision-77 shape,
    so the shipped record shows what the gate now refuses.
    """
    import json as _json
    import sys as _sys

    _sys.path.insert(0, str(ROOT / "scripts"))
    from make_batch_dispatch import uncovered_recovery_shards

    missing = {5: [20, 21, 22, 23], 9: [36, 37, 38, 39]}
    check(uncovered_recovery_shards([5, 9], missing) == {},
          "coverage rule: a dispatch naming every short shard is accepted")
    check(uncovered_recovery_shards([5], missing) == {9: [36, 37, 38, 39]},
          "coverage rule: the revision-77 shape (shard 5 alone) is refused, "
          "naming the shard it would leave short")
    check(uncovered_recovery_shards([], missing) == missing,
          "coverage rule: a dispatch naming nothing is refused")
    check(uncovered_recovery_shards([5, 9], {}) == {},
          "coverage rule: a complete set is never blocked")

    rating = Workflow(WORKFLOWS / "rating-run.yml")
    code = "\n".join(ln for ln in rating.text.splitlines()
                     if not ln.lstrip().startswith("#"))
    check("uncovered_recovery_shards" in code,
          "rating-run gate calls the shared coverage rule")
    check('fail(f"recovery dispatch leaves' in code,
          "rating-run gate fails closed when a recovery leaves a shard short")

    # The shipped record is live state, not a snapshot: `missing` must be
    # recomputed from the committed per-run evidence every time. It was frozen
    # as {5, 9} while run-46686639799 existed only as an uncollected artifact
    # (dispatch revision 78's premise); the evidence-bridge then landed that
    # run at c73cc0a, slots 36-39 became counted evidence, and the still-short
    # set became shard 5 alone (dispatch revision 79). A hardcoded snapshot
    # would silently pin the campaign to a world that no longer exists.
    from make_batch_dispatch import (DESIGNS, load_anchor_sha, read_committed_runs,
                                     read_suite)
    dispatch = _json.loads((ROOT / "benches" / "dispatch.json").read_text(encoding="utf-8"))
    indices = dispatch.get("shard_indices") or []
    # The live block is anchor-generic: the coverage invariant is "a recovery
    # dispatch covers every still-missing shard of ITS OWN target set", and the
    # campaign can have more than one short set at a time (2026-12-02: A/topple
    # shard 5 replaying while B/akimbo shard 29 awaited re-dispatch). A hardcoded
    # anchor would pin the test to one world exactly like the hardcoded `missing`
    # snapshot this block exists to prevent; the dispatch's own batch/anchor is
    # the authoritative target, matching the rating-run gate (which recomputes
    # `read_committed_runs` from `batch{batch}/{anchor}` of the dispatch itself).
    design = DESIGNS["rating-240-v1"]
    suite_path, suite_sha = design["suites"][dispatch["batch"]]
    opening_names = read_suite(suite_path, suite_sha, design["clusters"])
    anchor_sha = load_anchor_sha(str(ROOT / "benches" / "anchor-pool.json"), dispatch["anchor_id"])
    live_missing = read_committed_runs(
        str(ROOT / "benches" / "evidence" / "confirmatory" / f"batch{dispatch['batch']}" / dispatch["anchor_id"]),
        batch=dispatch["batch"], anchor=dispatch["anchor_id"], engine_sha=dispatch["engine_sha256"],
        anchor_sha=anchor_sha, suite_sha=suite_sha, opening_names=opening_names,
        clusters=design["clusters"], repetitions=design["repetitions"])
    recomputed = uncovered_recovery_shards(indices, live_missing)
    check(recomputed == {},
          f"committed dispatch.json (revision {dispatch.get('revision')}) covers every "
          f"still-missing shard of {dispatch['batch']}/{dispatch['anchor_id']} — it now dispatches "
          f"{indices}, leaving {sorted(recomputed)} short")
    # The pure rule still refuses the revision-77/78 shapes against the live
    # world: a dispatch that omits any still-short shard is refused with names.
    check(uncovered_recovery_shards([i for i in range(60) if i not in (5, 9)], missing)
          == missing, "coverage rule still names both shards for a dispatch that omits them")


def test_cancel_marker_builder_preserves_the_live_dispatch() -> None:
    """The drainer marker must be derived, not typed, and must keep the request.

    When the retained heavy queue is full (100 pending) GitHub rejects new
    arrivals and the run fails with zero jobs -- "Queue is full for concurrency
    group 'flawlesschess-heavy-benchmark-queue'". That is what stopped the
    campaign at 2026-12-02 00:06Z with 86 pending heavy runs, essentially none
    of them able to measure anything. Draining it by hand (72 entries typed one
    at a time) is how the marker drifted out of date in the first place, so the
    list is now derived from the live queue by one stated rule.

    The dangerous direction is cancelling the live request, so it is pinned
    with fixtures rather than trusted: a synthetic queue must keep exactly the
    newest dispatch-shaped rating-run, keep every in_progress run, and refuse
    to classify a run whose head commit is not available locally.
    """
    import sys as _sys

    _sys.path.insert(0, str(ROOT / "scripts"))
    import build_cancel_marker as bcm

    # Classify against real commits in this repository: a dispatch push, a
    # docs-only push, and an unresolvable sha.
    log = subprocess.run(["git", "log", "--format=%H %s", "-n", "400"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    dispatch_sha = docs_sha = None
    for line in log.splitlines():
        sha, _, subject = line.partition(" ")
        files = bcm.top_files(sha)
        if not files:
            continue
        if bcm.DISPATCH_MARKER in files and dispatch_sha is None:
            dispatch_sha = sha
        if all(not f.startswith(("src/", "Cargo", "tests/")) for f in files) and docs_sha is None \
                and bcm.DISPATCH_MARKER not in files:
            docs_sha = sha
        if dispatch_sha and docs_sha:
            break
    check(dispatch_sha is not None, "found a real dispatch-shaped commit to test against")
    check(docs_sha is not None, "found a real non-dispatch commit to test against")
    check(bcm.is_dispatch(dispatch_sha) is True, "a dispatch.json push is classified as a dispatch")
    check(bcm.is_dispatch(docs_sha) is False, "a non-dispatch push is not classified as a dispatch")
    # A second dispatch-shaped commit carrying a DIFFERENT dispatch record —
    # two real requests exist in this history (2026-12-02: the A/topple shard-5
    # recovery and the B/akimbo shard-29 recovery).
    record1 = bcm.dispatch_record(dispatch_sha)
    dispatch_sha2 = None
    for line in log.splitlines():
        sha, _, _ = line.partition(" ")
        if sha == dispatch_sha:
            continue
        try:
            if bcm.is_dispatch(sha) and bcm.dispatch_record(sha) != record1:
                dispatch_sha2 = sha
                break
        except SystemExit:
            continue
    check(dispatch_sha2 is not None,
          "found two dispatch-shaped commits with distinct dispatch records")

    # An unresolvable commit is an ERROR, never a silent sweep-up.
    raised = False
    try:
        bcm.is_dispatch("0" * 40)
    except SystemExit:
        raised = True
    check(raised, "an unresolvable head commit is an error, not a silent cancellation")

    def fake(rid, name, status, sha, when):
        return {"id": rid, "name": name, "status": status, "head_sha": sha, "created_at": when}

    queue = [
        fake(1, "Relative strength benchmark", "pending", docs_sha, "2026-12-01T10:00:00Z"),
        fake(2, "rating-run", "pending", dispatch_sha, "2026-12-01T11:00:00Z"),
        fake(3, "rating-run", "pending", dispatch_sha, "2026-12-01T12:00:00Z"),
        fake(4, "rating-run", "in_progress", dispatch_sha, "2026-12-01T09:00:00Z"),
    ]
    cancel, keep = bcm.plan(queue)
    kept_ids = {r["id"] for r in keep}
    cancel_ids = {r["id"] for r in cancel}
    # The queue is FIFO, so the OLDEST dispatch run is the one that runs next.
    # Keeping the newest was wrong in practice: every push after a dispatch adds
    # another rating-run carrying the same dispatch record, so revision 81
    # accumulated ten pending copies and "newest" kept a duplicate while the run
    # actually next in line was cancelled.
    check(2 in kept_ids, "the OLDEST dispatch-shaped rating-run is kept — it is next in line")
    check(2 not in cancel_ids, "the run that will execute is never in the cancel list")
    check(cancel_ids == {1, 3},
          "the builder cancels the screen and the DUPLICATE dispatch run, and nothing else "
          f"(cancel={sorted(cancel_ids)})")
    check(3 in cancel_ids, "a later copy of the same dispatch record is a duplicate, not a request")
    check(4 in kept_ids, "an in_progress run is never a cancellation candidate")
    check(4 not in cancel_ids, "a running campaign is never cancelled")
    # Reversing the order must not change the answer: the rule is "oldest
    # dispatch per record", not "last row".
    cancel_rev, keep_rev = bcm.plan(list(reversed(queue)))
    check({r["id"] for r in keep_rev} == kept_ids,
          "the keep-set is independent of the order the queue is listed in")

    # Two DISTINCT dispatch records are two separate requests: the oldest copy
    # of EACH survives (a kept copy is the fail-closed backup for its record —
    # the resolve gate re-verifies the schedule, so it can never double-count),
    # and only later copies of the same record are duplicates. Before
    # 2026-12-02 the builder kept ONE dispatch-shaped run overall and cancelled
    # the second request outright (the B/akimbo shard-29 recovery was swept up
    # as "not a dispatch push" while a duplicate of the in-flight shard-5
    # record was kept).
    queue2 = [
        fake(11, "rating-run", "pending", dispatch_sha2, "2026-12-02T10:00:00Z"),
        fake(12, "rating-run", "pending", dispatch_sha, "2026-12-02T11:00:00Z"),
        fake(13, "rating-run", "pending", dispatch_sha, "2026-12-02T12:00:00Z"),
        fake(14, "rating-run", "in_progress", dispatch_sha, "2026-12-02T09:00:00Z"),
        fake(15, "Relative strength benchmark", "pending", docs_sha, "2026-12-02T13:00:00Z"),
    ]
    cancel2, keep2 = bcm.plan(queue2)
    kept2 = {r["id"] for r in keep2}
    cancel2_ids = {r["id"] for r in cancel2}
    check(11 in kept2, "a DISTINCT dispatch record is a separate request and always survives")
    check(12 in kept2, "the oldest copy of the other record survives as its fail-closed backup")
    check(14 in kept2, "an in_progress run is never a cancellation candidate")
    check(13 in cancel2_ids, "a later copy of an already-queued record is a duplicate")
    check(cancel2_ids == {13, 15},
          "only later same-record copies and screens are cancelled "
          f"(cancel={sorted(cancel2_ids)})")


def test_shard_job_timeout_covers_the_measured_worst_case() -> None:
    """The shard job timeout must exceed the measured worst-case shard.

    This number has been raised twice for the same reason and then had to be
    re-argued: 4 sequential 40/15 games on a shared hosted runner measured up to
    ~5h for the slowest opening clusters, so the original 350-minute job timeout
    killed a complete-but-unfinished 4-game set TWICE (dispatch revision 74 at
    22:29Z 2026-12-01, and earlier), and the slots were never counted. A job
    timeout is scheduling mechanics -- it changes no seed, slot, suite, engine
    or game byte -- but when it is too small it silently destroys hours of
    measurement, which is why it is pinned here rather than left to drift.

    Measured from rev 75's own 60 shards (2026-12-02), which is the only real
    distribution available: 59 succeeded with a median of 3.82h and a slowest of
    5.65h, and shard 29 was KILLED at 5.84h by the 600-minute limit after
    running longer than every shard that did finish. A timed-out shard is
    discarded entirely (its artifact is excluded fail-closed), so the tail is
    the whole risk: one slow cluster costs a full re-dispatch. The limit is now
    720 minutes, which is above the one shard that was lost.
    """
    wf = Workflow(WORKFLOWS / "rating-run.yml")
    shard = wf.jobs().get("shard") or {}
    limit = shard.get("timeout-minutes")
    check(isinstance(limit, int) and limit >= 660,
          f"rating-run shard job timeout is {limit!r} minutes; the slowest successful shard "
          f"measured 5.65h and the 600-minute limit killed a shard at 5.84h, so the limit "
          f"must clear the observed tail (720 = 12h) rather than sit inside it")
    check((shard.get("strategy") or {}).get("fail-fast") is False,
          "rating-run shard matrix keeps fail-fast: false so one slow shard cannot cancel the rest")


def test_top_commit_gates_key_on_the_checked_out_commit() -> None:
    """Every campaign/dispatch gate must examine the commit that was checked out.

    A gate that reads `HEAD~1..HEAD` is only correct while HEAD is the tip; if
    the checkout is detached, shallow or advanced, the range degrades to an
    empty diff and every run is classified as a non-dispatch while still
    occupying the retained heavy queue. Both gates now read the event's head
    sha explicitly, and the screen's skip list names the evidence and
    scheduling paths instead of relying on broad `benches/*` patterns.
    """
    rating = Workflow(WORKFLOWS / "rating-run.yml")
    check("f\"{head}~1\"" in rating.text or 'f"{head}~1"' in rating.text,
          "rating-run gate diffs the checked-out head sha, not bare HEAD")
    check('"HEAD~1", "HEAD"' not in rating.text and "HEAD~1 HEAD" not in rating.text,
          "rating-run gate no longer ranges over a bare HEAD~1..HEAD")
    relative = Workflow(WORKFLOWS / "relative-benchmark.yml")
    check("github.event.pull_request.head.sha || github.sha" in relative.text,
          "relative-benchmark gate reads the checked-out head sha")
    # The classification itself moved out of the workflow: one shared
    # definition (scripts/screen_gate.py) serves both the gate that SKIPS a
    # screen and the cleanup that CANCELS a superseded one. Pinning the inline
    # list here would re-pin the drift that caused the 2026-12-01 queue (18
    # armed screens, none able to measure anything). The path list itself is
    # pinned in scripts/test_screen_gate.py.
    check("scripts/screen_gate.py" in relative.text,
          "relative-benchmark delegates the screen decision to screen_gate.py")
    check("--github-output" in relative.text,
          "relative-benchmark writes the shared decision to $GITHUB_OUTPUT")
    check("needs.request.outputs.run == 'true'" in relative.text,
          "the quick job is conditioned on the shared decision")
    check("run: ${{ steps.gate.outputs.run }}" in relative.text,
          "the request job exports the shared decision")
    cancel = Workflow(WORKFLOWS / "cancel-stale-runs.yml")
    check("import screen_gate" in cancel.text,
          "cancel-stale cleanup reuses the same decision, not a second copy")


# ---------------------------------------------------------------------------
# 13. Workflow YAML must not carry duplicate mapping keys.
# ---------------------------------------------------------------------------
class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys.

    Plain yaml.safe_load silently keeps the LAST duplicate, but GitHub Actions
    rejects the workflow outright ("This run likely failed because of a workflow
    file issue", zero jobs created). A duplicated `fetch-depth` introduced on
    2026-12-01 (commit d24fbe9) failed every cancel-stale-runs run that way
    until it was caught by hand; this loader makes the class of defect a test
    failure instead.
    """

    def construct_mapping(self, node, deep=False):  # type: ignore[override]
        keys: set = set()
        for key_node, _value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in keys:
                raise yaml.constructor.ConstructorError(
                    None, None,
                    f"duplicate key {key!r} at line {key_node.start_mark.line + 1}",
                    key_node.start_mark,
                )
            keys.add(key)
        return super().construct_mapping(node, deep=deep)


def test_workflows_have_no_duplicate_yaml_keys() -> None:
    """Every workflow must parse under a duplicate-key-rejecting YAML loader."""
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        try:
            yaml.load(text, Loader=_UniqueKeyLoader)
        except yaml.YAMLError as exc:
            check(False, f"{path.name} has duplicate/invalid YAML keys: {exc}")
        else:
            check(True, f"{path.name} unique keys")


def main() -> int:
    test_workflow_files_have_no_duplicate_mapping_keys()
    test_every_workflow_has_exactly_one_policy_class()
    test_heavy_workflows_share_the_retained_benchmark_queue()
    test_no_cancel_in_progress_in_benchmark_families()
    test_heavy_matrices_have_explicit_budgeted_max_parallel()
    test_heavy_aggregate_concurrency_within_budget()
    test_medium_matrices_capped()
    test_light_workflows_stay_out_of_benchmark_queues()
    test_queue_is_never_single_where_runs_must_be_retained()
    test_benchmark_shaped_workflows_cannot_claim_light()
    test_smoke_workflow_cannot_dispatch_benchmarks()
    test_cancel_stale_marker_is_valid()
    test_cancel_stale_gate_fails_closed_and_is_not_a_range()
    test_dispatch_gate_refuses_a_recovery_that_cannot_complete_the_set()
    test_cancel_marker_builder_preserves_the_live_dispatch()
    test_shard_job_timeout_covers_the_measured_worst_case()
    test_top_commit_gates_key_on_the_checked_out_commit()
    test_workflows_have_no_duplicate_yaml_keys()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
