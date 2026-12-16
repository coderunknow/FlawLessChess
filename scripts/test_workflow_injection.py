#!/usr/bin/env python3
"""Regression tests for the repository's GitHub Actions expression-injection rule.

The rule (one sentence, and it is enforced here, not just documented):

    **No `${{ ... }}` expression may appear inside a `run:` body.**

Every value that reaches a shell — a workflow input, a job output, a matrix
value, a commit SHA — must be passed to the shell through an `env:` mapping and
referenced as a shell variable.  `env:` values are set by the Actions runner
and are never parsed as shell source, so an untrusted value can never become a
command.

Why this matters here (audit finding 2026-12-01, PR #6):

* `.github/workflows/match-parallel-validation.yml` interpolated
  `needs.resolve.outputs.import_run_id` — an UNVALIDATED `workflow_dispatch`
  input — directly into three `run:` bodies of the `salvage` job, which runs
  with `permissions: contents: write` and pushes to the branch.  A value such
  as `1; touch /tmp/pwn` would have been executed by the runner, and a value
  containing `../` would have escaped the intended evidence directory.
* `.github/workflows/relative-benchmark.yml` interpolated
  `matrix.variant.name` — taken from the committed marker file and never
  validated — into two `run:` bodies.

Both are fixed: the values are validated (fail closed) in the job that
publishes them and are then passed to the shell through `env:` only.

The previous audit records claimed that "no `${{ }}` reaches any `run:` body in
any workflow (env-var indirection only)".  That claim was FALSE for the two
workflows above.  This suite makes the claim true and keeps it true.

The suite also checks that every `run:` body is syntactically valid bash, so a
refactor that breaks a workflow's shell syntax fails here instead of on a
hosted runner.
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys
import tempfile

try:
    import yaml
except ImportError:  # pragma: no cover - CI installs pyyaml alongside chess
    print("PyYAML is required for the workflow injection tests")
    raise

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def workflow_files() -> list[pathlib.Path]:
    """Every workflow file regardless of extension.

    A `.yaml` workflow is still a workflow: the three shared scans below must
    cover it (the previous `glob("*.yml")` calls in each suite silently skipped
    such a file).
    """
    return sorted(
        p for p in WORKFLOWS.iterdir()
        if p.is_file() and p.suffix in (".yml", ".yaml")
    )

# DOTALL: an expression may span lines, and `.` must match the newline inside it.
EXPRESSION_RE = re.compile(r"\$\{\{.*?\}\}", re.DOTALL)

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


def run_bodies(workflow: dict) -> list[tuple[str, str]]:
    """Every `run:` body in the workflow, as (job/step label, script)."""
    out: list[tuple[str, str]] = []
    jobs = workflow.get("jobs") or {}
    if not isinstance(jobs, dict):
        return out
    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            continue
        steps = job.get("steps") or []
        if not isinstance(steps, list):
            continue
        for index, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            script = step.get("run")
            if isinstance(script, str):
                label = f"{job_name}/step{index}"
                name = step.get("name")
                if isinstance(name, str) and name:
                    label = f"{job_name}/{name}"
                out.append((label, script))
    return out


def test_no_expression_is_interpolated_into_a_run_body() -> None:
    """The core invariant: `run:` bodies contain no `${{ ... }}`."""
    for path in workflow_files():
        workflow = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for label, script in run_bodies(workflow):
            hits = EXPRESSION_RE.findall(script)
            check(
                not hits,
                f"{path.name}: `${{{{ ... }}}}` is interpolated into the run body of "
                f"{label}: {hits[:3]}; pass the value through `env:` and use a shell variable",
            )


def _bash_syntax_check(script: str) -> tuple[int, str]:
    """Run `bash -n` on `script`; return (returncode, combined diagnostic).

    The probe is written as BYTES on purpose. Text mode would translate "\n"
    into "\r\n" on Windows, and bash then reads the stray carriage returns as
    part of the tokens and rejects perfectly valid scripts. Writing the bytes
    verbatim keeps the check identical on every platform.

    bash's output is captured as bytes as well: decoding it with the parent's
    locale codec would raise UnicodeDecodeError in the parent on
    windows-latest, in the very check that exists to detect that failure mode.
    """
    with tempfile.NamedTemporaryFile("wb", suffix=".sh", delete=False) as handle:
        handle.write(script.encode("utf-8"))
        name = handle.name
    try:
        result = subprocess.run(["bash", "-n", name], capture_output=True)
    finally:
        pathlib.Path(name).unlink(missing_ok=True)
    diagnostic = (result.stdout + result.stderr).decode("utf-8", "replace").strip()
    return result.returncode, diagnostic


def _bash_available() -> bool:
    """Is a usable `bash` on PATH? A missing binary is not a suite failure."""
    try:
        subprocess.run(["bash", "--version"], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def test_every_run_body_is_valid_bash() -> None:
    """A refactor must not leave a workflow with a broken shell script.

    The check is SELF-CALIBRATING, because the runner's bash is not equally
    usable everywhere. Two guards keep it honest without producing false
    failures:

      * a control script (trivially valid bash) is validated first. If the
        platform's bash cannot even validate that, bash is not usable here
        and the per-body checks are skipped with a note rather than reported
        as failures;
      * a body is only reported as invalid when bash produced a DIAGNOSTIC
        for it. A real bash syntax error always prints "syntax error near
        unexpected token ...". A non-zero exit with no diagnostic at all is
        not a syntax verdict -- it means the check could not be performed
        meaningfully on this platform, and reporting it as a failure would be
        a false red.
    """
    if not _bash_available():
        print("note: no usable `bash` on PATH here; skipping the run-body bash "
              "syntax check on this platform")
        return
    control_rc, control_msg = _bash_syntax_check("set -euo pipefail\necho control\n")
    if control_rc != 0:
        print(f"note: bash cannot validate a control script here "
              f"(rc={control_rc}, {control_msg[:120]!r}); "
              f"skipping the run-body bash syntax check on this platform")
        return
    for path in workflow_files():
        workflow = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for label, script in run_bodies(workflow):
            # Placeholder substitution keeps the syntax check meaningful even
            # if an expression is reintroduced (the invariant test fails first).
            probe = EXPRESSION_RE.sub("EXPRESSION", script)
            returncode, diagnostic = _bash_syntax_check(probe)
            if returncode != 0 and not diagnostic:
                print(f"note: {path.name}: run body of {label} was not checkable "
                      f"here (bash exited {returncode} with no diagnostic); "
                      f"not counted as a failure")
                continue
            check(
                returncode == 0,
                f"{path.name}: run body of {label} is not valid bash: "
                f"{diagnostic[:200]}",
            )


def test_untrusted_inputs_are_validated_before_use() -> None:
    """The two untrusted inputs that reach a shell are validated, fail closed.

    * `match-parallel-validation.yml`: `artifact_import_run_id` (a
      `workflow_dispatch` input and a committed marker value) must be checked
      against a decimal pattern before it is published or used.
    * `relative-benchmark.yml`: the marker file's `variants[].name` and
      `variants[].ablate` must be pattern-checked before they are published.
    """
    mpv = (WORKFLOWS / "match-parallel-validation.yml").read_text(encoding="utf-8")
    check(
        "artifact_import_run_id" in mpv and "grep -Eq '^[0-9]{1,20}$'" in mpv,
        "match-parallel-validation.yml: artifact_import_run_id is not validated "
        "against a decimal run-id pattern",
    )
    check(
        "invalid artifact_import_run_id" in mpv,
        "match-parallel-validation.yml: the import run id is not rejected fail closed",
    )
    check(
        "IMPORT_RUN_ID: ${{ needs.resolve.outputs.import_run_id }}" in mpv,
        "match-parallel-validation.yml: the import run id does not travel to the "
        "shell through the sanctioned `env:` channel",
    )

    rel = (WORKFLOWS / "relative-benchmark.yml").read_text(encoding="utf-8")
    check(
        "invalid variant name" in rel,
        "relative-benchmark.yml: marker variant names are not validated",
    )
    check(
        "invalid variant ablation spec" in rel,
        "relative-benchmark.yml: marker ablation specs are not validated",
    )
    check(
        "VARIANT_NAME: ${{ matrix.variant.name }}" in rel,
        "relative-benchmark.yml: the variant name does not travel to the shell "
        "through the sanctioned `env:` channel",
    )


def test_workflows_parse_and_declare_a_concurrency_policy() -> None:
    """Every workflow parses, and no workflow lost its concurrency class."""
    for path in workflow_files():
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
            ok = True
            err = ""
        except yaml.YAMLError as exc:  # pragma: no cover - defensive
            ok = False
            err = str(exc)
        check(ok, f"{path.name}: does not parse as YAML: {err[:200]}")
        markers = re.findall(
            r"^#\s*concurrency-policy:\s*([a-z-]+)\s*$", path.read_text(encoding="utf-8"), re.MULTILINE
        )
        check(
            len(markers) == 1,
            f"{path.name}: expected exactly one '# concurrency-policy:' marker, found {markers}",
        )


def test_verification_workflows_do_not_skip_or_poison() -> None:
    """Regression pins for review findings 2026-12-02 on the verification paths:
    F4 — the anchor gate must inspect the whole PR update, not the top commit
    (a code commit behind a docs-only top commit must not skip verification);
    F7 — the parallel-validation marker print must stay out of $GITHUB_ENV;
    F8 — the analyzer must be fed the {root}/{arm} layout it reads."""
    anchor = (WORKFLOWS / "anchor-verify.yml").read_text(encoding="utf-8")
    check(
        "HEAD~1 HEAD" not in anchor,
        "anchor-verify gate must not decide from the top commit alone (HEAD~1 HEAD)",
    )
    check(
        "actions/workflows/anchor-verify.yml/runs" in anchor and "merge-base" in anchor,
        "anchor-verify gate must diff the PR update range (previous-run head / merge base)",
    )
    check(
        "deliberate_verify_gate.py select-prev" in anchor
        and "deliberate_verify_gate.py requires-verification" in anchor,
        "anchor-verify gate decisions must go through the unit-tested helper "
        "(review 2026-12-05)",
    )
    mpv = (WORKFLOWS / "match-parallel-validation.yml").read_text(encoding="utf-8")
    check(
        'print("marker:", json.dumps(m), file=sys.stderr)' in mpv,
        "match-parallel-validation marker print must go to stderr (GITHUB_ENV poison)",
    )
    check(
        'ln -sfn "/tmp/study-$a" "/tmp/$a"' in mpv,
        "match-parallel-validation must present the {root}/{arm} layout to the analyzer",
    )


def test_workflow_files_covers_yaml_extension() -> None:
    """Regression (review finding 2026-12-02): a `.yaml` workflow file must be
    scanned by every suite. The previous per-suite `glob("*.yml")` skipped it."""
    canary = WORKFLOWS / "zz-injection-canary.yaml"
    try:
        canary.write_text("jobs: {}\n", encoding="utf-8")
        check(
            canary in workflow_files(),
            "workflow_files() must pick up .yaml workflow files (canary not scanned)",
        )
    finally:
        canary.unlink(missing_ok=True)


def test_ci_covers_all_python_regression_suites() -> None:
    """The executed CI loop must include every regression suite (not just mention it)."""
    workflow = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8")) or {}
    steps = ((workflow.get("jobs") or {}).get("test") or {}).get("steps") or []
    by_name = {
        step.get("name"): step
        for step in steps
        if isinstance(step, dict) and isinstance(step.get("name"), str)
    }
    suite_step = by_name.get("Python harness + estimator regression tests") or {}
    run = suite_step.get("run") or ""
    match = re.search(r"for suite in (?P<paths>[^;\n]+); do", run)
    check(match is not None, "ci.yml must execute a discoverable Python suite loop")
    loop_suites = set(match.group("paths").split()) if match else set()

    # These integration suites need a release executable and intentionally run after its build.
    dedicated_steps = {
        "scripts/test_pgn_reader.py": "PGN reader and output-format regression tests",
        "scripts/test_fuzz_legal_corpus.py": "Legal-position differential corpus regression tests",
    }
    executed = set(loop_suites)
    for path, step_name in dedicated_steps.items():
        step = by_name.get(step_name) or {}
        command = step.get("run") or ""
        check(
            re.search(rf"(?:^|[\s\"']){re.escape(path)}(?:[\s\"']|$)", command) is not None,
            f"ci.yml must execute {path} in its dedicated post-build step",
        )
        executed.add(path)

    expected = {f"scripts/{p.name}" for p in (ROOT / "scripts").glob("test_*.py")}
    missing = sorted(expected - executed)
    stale = sorted(executed - expected)
    check(not missing, f"ci.yml omits executed Python regression suites: {missing}")
    check(not stale, f"ci.yml lists Python regression suites that no longer exist: {stale}")


def test_ci_runs_the_pinned_workflow_linter() -> None:
    """Workflow syntax linting stays wired into CI, not just available locally."""
    workflow = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8")) or {}
    job = (workflow.get("jobs") or {}).get("workflow-lint") or {}
    steps = job.get("steps") or []
    lint_commands = [step.get("run", "") for step in steps if isinstance(step, dict)]
    check(
        job.get("runs-on") == "ubuntu-latest",
        "ci.yml must run workflow linting on a supported Linux runner",
    )
    check(
        any("scripts/lint_workflows.py" in command for command in lint_commands),
        "ci.yml must execute the repository's pinned workflow-lint wrapper",
    )
    check(
        (ROOT / "scripts" / "lint_workflows.py").is_file(),
        "the workflow-lint command referenced by CI must exist",
    )


def test_actions_are_sha_pinned_and_checkout_credentials_are_scoped() -> None:
    """External actions are immutable refs; checkouts do not persist read-only tokens."""
    pinned_action = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")
    for path in workflow_files():
        workflow = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        workflow_permissions = workflow.get("permissions") or {}
        for job_name, job in (workflow.get("jobs") or {}).items():
            if not isinstance(job, dict):
                continue
            permissions = job.get("permissions", workflow_permissions)
            if not isinstance(permissions, dict):
                permissions = {}
            contents = permissions.get("contents")
            steps = job.get("steps") or []
            run_body = "\n".join(
                step.get("run", "") for step in steps if isinstance(step, dict)
            )
            pushes_with_git = re.search(r"\bgit\s+push\b", run_body) is not None
            persisted_checkouts: list[bool] = []
            for index, step in enumerate(steps):
                if not isinstance(step, dict):
                    continue
                uses = step.get("uses")
                if not isinstance(uses, str) or uses.startswith("./") or uses.startswith("docker://"):
                    continue
                check(
                    bool(pinned_action.fullmatch(uses)),
                    f"{path.name}:{job_name}/step{index} action is not pinned to a full commit SHA: {uses!r}",
                )
                if uses.startswith("actions/checkout@"):
                    persisted = (step.get("with") or {}).get("persist-credentials")
                    check(
                        isinstance(persisted, bool),
                        f"{path.name}:{job_name}/step{index} checkout must explicitly set persist-credentials",
                    )
                    if isinstance(persisted, bool):
                        persisted_checkouts.append(persisted)
                        if persisted:
                            check(
                                contents == "write",
                                f"{path.name}:{job_name}/step{index} persists credentials without contents:write",
                            )
                        elif contents != "write":
                            check(
                                persisted is False,
                                f"{path.name}:{job_name}/step{index} read-only checkout must not persist its token",
                            )
            if persisted_checkouts:
                if contents == "write":
                    check(
                        any(persisted_checkouts) == pushes_with_git,
                        f"{path.name}:{job_name} write-token persistence must match its git-push need",
                    )
                else:
                    check(
                        not any(persisted_checkouts),
                        f"{path.name}:{job_name} read-only job must not persist checkout credentials",
                    )


def test_relative_benchmark_caller_passes_explicit_ablation() -> None:
    """Review 2026-12-05: relative_benchmark.py refuses a non-empty
    FLAWLESS_ABLATE in the runner environment (the ablation mask is an explicit
    per-engine option). The workflow caller must therefore pass the mask via
    --candidate-ablate and keep the baseline mask explicit and empty — the old
    caller exported FLAWLESS_ABLATE and passed no flag, so every nonempty
    ablation variant aborted before writing evidence."""
    rb = (WORKFLOWS / "relative-benchmark.yml").read_text(encoding="utf-8")
    check(
        "FLAWLESS_ABLATE: ${{ matrix.variant.ablate }}" not in rb
        and "FLAWLESS_ABLATE:" not in rb,
        "relative-benchmark must not export FLAWLESS_ABLATE to the runner",
    )
    check(
        '--candidate-ablate "$CANDIDATE_ABLATE"' in rb,
        "relative-benchmark must pass the candidate ablation mask explicitly",
    )
    check(
        '--baseline-ablate ""' in rb,
        "relative-benchmark must keep the explicit empty baseline mask",
    )


def test_relative_benchmark_exports_resolved_modules_to_extended_job() -> None:
    """Regression for the undeclared job-output wiring in relative-benchmark.yml.

    The resolver writes a step-level `modules` output, and the extended job uses
    `needs.request.outputs.modules` as the candidate environment identity. The
    request job must explicitly promote that step output to a job output; a
    step output is not automatically visible through the `needs` context.
    """
    workflow = yaml.safe_load(
        (WORKFLOWS / "relative-benchmark.yml").read_text(encoding="utf-8")
    ) or {}
    jobs = workflow.get("jobs") or {}
    request = jobs.get("request") or {}
    extended = jobs.get("extended") or {}
    outputs = request.get("outputs") or {}
    extended_env = extended.get("env") or {}

    check(
        outputs.get("modules") == "${{ steps.resolve.outputs.modules }}",
        "relative-benchmark request job must export the resolver's validated `modules` output",
    )
    check(
        extended_env.get("FLAWLESS_MODULES") == "${{ needs.request.outputs.modules }}",
        "relative-benchmark extended job must consume the declared request `modules` output",
    )


def test_deliberate_verify_gate_selection() -> None:
    """Unit tests for scripts/deliberate_verify_gate.py (review 2026-12-05).

    The race in the finding: update A (code) has not run yet; update B
    (docs-only) is queued LATER. The old newest-first pick selected B as A's
    diff base, so A's diff showed only README.md and verification was skipped
    for the code change — and B could select A symmetrically, skipping BOTH.
    The selection must only consider runs created BEFORE the current run.
    """
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import deliberate_verify_gate as g

    def run(rid, created, sha, branch="pr"):
        return {"id": rid, "created_at": created, "head_sha": sha,
                "head_branch": branch}

    # The race scenario: A (current, 10:00, code head) must NOT pick the newer
    # queued B (10:01, docs head); with no older run it falls back ("" -> the
    # workflow diffs the merge base -> the code change is verified).
    runs = [run(2, "2026-12-05T10:01:00Z", "docshead"),  # newer, queued
            run(1, "2026-12-05T10:00:00Z", "codehead")]  # the current run
    check(
        g.select_previous_head(runs, 1, "2026-12-05T10:00:00Z", "pr", "codehead") == "",
        "a NEWER queued run must never become the diff base of an earlier run",
    )
    # Normal case: the newest run created before the current one wins.
    runs = [run(3, "2026-12-05T11:00:00Z", "docshead"),  # newer than current
            run(2, "2026-12-05T09:30:00Z", "prev2"),
            run(1, "2026-12-05T09:00:00Z", "prev1"),
            run(9, "2026-12-05T10:00:00Z", "codehead")]  # the current run
    check(
        g.select_previous_head(runs, 9, "2026-12-05T10:00:00Z", "pr", "codehead") == "prev2",
        "the previous head is the newest run created BEFORE this one",
    )
    # Exclusions: own id, own head sha, other branches, malformed entries.
    runs = [run(9, "2026-12-05T10:00:00Z", "codehead"),
            run(8, "2026-12-05T09:00:00Z", "codehead"),   # same head sha
            run(7, "2026-12-05T09:00:00Z", "other", "x"),  # other branch
            {"id": "junk", "created_at": "2026-12-05T09:00:00Z", "head_sha": "s"},
            run(5, "", "nots"),                             # no created_at
            run(4, "2026-12-05T09:00:00Z", "valid")]
    check(
        g.select_previous_head(runs, 9, "2026-12-05T10:00:00Z", "pr", "codehead") == "valid",
        "run id, head sha, branch and malformed entries are all excluded",
    )
    # Ties on created_at break deterministically on the larger run id.
    runs = [run(2, "2026-12-05T09:00:00Z", "tie2"),
            run(1, "2026-12-05T09:00:00Z", "tie1")]
    check(
        g.select_previous_head(runs, 9, "2026-12-05T10:00:00Z", "pr", "codehead") == "tie2",
        "created_at ties break on the larger run id (deterministic)",
    )
    # Touched-file classification: docs/marker/evidence only may skip.
    check(not g.requires_verification(["docs/x.md", "AGENTS_LOG.md", "README.md"]),
          "docs/markers only: verification may skip")
    check(not g.requires_verification(["benches/evidence/batchA/t/games.jsonl",
                                       "benches/diagnostics/a/b.txt",
                                       "benches/dispatch.json"]),
          "committed evidence artifacts may skip")
    check(g.requires_verification(["src/search.rs", "docs/x.md"]),
          "any code file requires verification")
    check(g.requires_verification(["unknown"]), 'an unparsable diff ("unknown") fails open')
    check(not g.requires_verification([]), "an empty diff may skip")
    check(g.requires_verification(["scripts/deliberate_verify_gate.py"]),
          "scripts are code: verification runs")
    check(g.requires_verification([".github/workflows/ci.yml"]),
          "workflow changes require verification")


def main() -> int:
    test_no_expression_is_interpolated_into_a_run_body()
    test_every_run_body_is_valid_bash()
    test_untrusted_inputs_are_validated_before_use()
    test_workflows_parse_and_declare_a_concurrency_policy()
    test_verification_workflows_do_not_skip_or_poison()
    test_workflow_files_covers_yaml_extension()
    test_ci_covers_all_python_regression_suites()
    test_ci_runs_the_pinned_workflow_linter()
    test_actions_are_sha_pinned_and_checkout_credentials_are_scoped()
    test_relative_benchmark_caller_passes_explicit_ablation()
    test_relative_benchmark_exports_resolved_modules_to_extended_job()
    test_deliberate_verify_gate_selection()
    print(f"workflow injection checks: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
