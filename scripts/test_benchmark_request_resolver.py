#!/usr/bin/env python3
"""Regression tests for the benchmark request resolver in the workflow.

The resolver decides what a hosted benchmark run measures. Two of its decisions are easy to get
wrong in a way that is silent: a request that names something the job would ignore is accepted and
then measured as something else. The tests below exercise the resolver's own Python, extracted from
the committed workflow, so the rules are pinned:

* the `extended` profile runs the full candidate and the frozen batch suites, and a request that
  asks for anything else is rejected instead of quietly measured as something else;
* the `screen` profile does run the ablation variants, so those requests stay valid;
* an unknown profile is rejected.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "relative-benchmark.yml"

PASS = 0
FAIL = 0

FULL = {"name": "full", "ablate": ""}
ABLATED = {"name": "no-space", "ablate": "space"}
BATCH_SUITES = [
    "benches/rating-openings-100-batchA.txt",
    "benches/rating-openings-100-batchB.txt",
]


def check(cond: bool, message: str) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {message}")
    else:
        FAIL += 1
        print(f"FAIL {message}")


def resolver_source() -> str:
    """The resolver's Python, extracted from the committed workflow."""
    text = WORKFLOW.read_text(encoding="utf-8")
    start_marker = "python3 - <<'PY' >> \"$GITHUB_OUTPUT\"\n"
    start = text.index(start_marker) + len(start_marker)
    # The heredoc terminator is the first following line whose stripped content is exactly "PY".
    rest = text[start:]
    lines = rest.splitlines(keepends=True)
    collected: list[str] = []
    for line in lines:
        if line.strip() == "PY":
            break
        collected.append(line)
    return textwrap.dedent("".join(collected))


def dispatch_source() -> str:
    """The resolver's shell for a manual dispatch, extracted from the committed workflow."""
    text = WORKFLOW.read_text(encoding="utf-8")
    start_marker = 'if [ "$EVENT_NAME" = "workflow_dispatch" ]; then\n'
    start = text.index(start_marker)
    end = text.index("\n          fi\n", start) + len("\n          fi\n")
    return textwrap.dedent(text[start:end])



def module_validation_source() -> str:
    """The module-vocabulary validation python, extracted from the committed workflow."""
    text = WORKFLOW.read_text(encoding="utf-8")
    start_marker = "python3 - \"$INPUT_MODULES\" <<'PY'\n"
    start = text.index(start_marker) + len(start_marker)
    rest = text[start:]
    collected: list[str] = []
    for line in rest.splitlines(keepends=True):
        if line.strip() == "PY":
            break
        collected.append(line)
    return textwrap.dedent("".join(collected))


def validate_modules(spec: str) -> tuple[int, str]:
    """Run the module-vocabulary validation; return (rc, last stderr line)."""
    code = module_validation_source()
    proc = subprocess.run(
        [sys.executable, "-c", code, spec], capture_output=True, text=True, timeout=60
    )
    stderr = proc.stderr.strip().splitlines()
    return proc.returncode, stderr[-1] if stderr else ""


def resolve(request: dict) -> tuple[int, str, str]:
    """Run the resolver against a request; return (rc, stdout, last stderr line)."""
    code = resolver_source()
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "benches").mkdir()
        (Path(td) / "benches" / "benchmark-request.json").write_text(
            json.dumps(request), encoding="utf-8"
        )
        # The job runs from the repository root, where the resolver finds its shared helper under
        # scripts/ (`sys.path.insert(0, "scripts")`). The temp directory must reproduce that layout.
        (Path(td) / "scripts").mkdir()
        shutil.copy2(REPO_ROOT / "scripts" / "module_spec.py", Path(td) / "scripts" / "module_spec.py")
        proc = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, cwd=td
        )
    stderr = proc.stderr.strip().splitlines()
    return proc.returncode, proc.stdout.strip(), stderr[-1] if stderr else ""


def test_the_extended_profile_rejects_what_it_cannot_measure() -> None:
    rc, out, _err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 20261201,
            "variants": [FULL],
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc == 0, "the shipped extended request resolves")
    check("profile=extended" in out, "the extended profile is exported")
    check(
        "suites=benches/rating-openings-100-batchA.txt,benches/rating-openings-100-batchB.txt" in out,
        "the frozen batch suites are exported",
    )

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 20261201,
            "variants": [ABLATED],
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc != 0, "an extended request with an ablation variant is rejected")
    check("ablation variants" in err, "the rejection names the ablation variants")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 20261201,
            "variants": [FULL, ABLATED],
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc != 0, "an extended request with more than one variant is rejected")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 20261201,
            "variants": [FULL],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc != 0, "an extended request with other opening suites is rejected")
    check("frozen to the two batch opening suites" in err, "the rejection names the frozen suites")


def test_the_screen_profile_still_runs_the_ablation_variants() -> None:
    variants = [
        FULL,
        ABLATED,
        {"name": "no-counter-move", "ablate": "counter_move"},
        {"name": "no-new-terms", "ablate": "space,counter_move,outpost"},
    ]
    rc, out, _err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 20261130,
            "variants": variants,
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc == 0, "the ablation request resolves")
    check("profile=screen" in out, "the screen profile is exported")
    for variant in variants:
        check(variant["name"] in out, f"the variant {variant['name']} is exported")
    check("counter_move" in out, "the ablation mask of the counter-move variant is exported")


def test_the_screen_profile_carries_the_per_engine_module_masks() -> None:
    """The paired A/B screen declares the module mask of each side.

    The resolver must carry `modules` (candidate) and `baseline_modules`
    (baseline) through to the matrix, so the harness can run ONE binary in two
    configurations. The extended profile still refuses them: it measures the
    full candidate only.
    """
    variants = [
        {"name": "full", "ablate": "", "modules": "", "baseline_modules": ""},
        {"name": "king-attack", "ablate": "", "modules": "king_attack", "baseline_modules": ""},
    ]
    rc, out, _err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 1,
            "variants": variants,
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc == 0, "the screen profile accepts module variants")
    resolved = json.loads(
        [line for line in out.splitlines() if line.startswith("variants=")][0][len("variants="):]
    )
    check(len(resolved) == 2, "both variants survive the resolver")
    check(resolved[1]["modules"] == "king_attack", "the candidate module mask is carried")
    check(resolved[1]["baseline_modules"] == "", "the baseline module mask is carried")
    check(resolved[0]["modules"] == "", "a variant without module masks defaults to empty")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 1,
            "variants": [
                {"name": "king-attack", "ablate": "", "modules": "king_attack", "baseline_modules": ""}
            ],
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc != 0, "the extended profile refuses a module variant")
    check("module variants" in err, "the rejection names the module variants")


def test_the_same_commit_baseline_is_resolved_and_validated() -> None:
    """The paired same-commit comparison runs ONE binary in two configurations.

    The resolver accepts a request only when it actually describes a paired
    comparison: one variant whose two EFFECTIVE configurations differ — on the
    module-mask axis, on the candidate-ablation axis, or on both (2026-12-07
    sync with DEFAULT_MODULES: ablating the default-on `king_attack` is a real
    difference and is the registered term-isolation screen). Anything that
    computes to the same effective configuration would measure nothing and is
    refused.
    """
    rc, out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 20261202,
            "baseline_mode": "same-commit",
            "variants": [
                {
                    "name": "full",
                    "ablate": "king_attack",
                    "modules": "",
                    "baseline_modules": "",
                }
            ],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc == 0, f"the king_attack term-isolation request resolves ({err})")
    check("baseline_mode=same-commit" in out, "the same-commit baseline mode is exported")
    check('"ablate":"king_attack"' in out, "the candidate ablation reaches the variant output")

    rc, out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 20261202,
            "baseline_mode": "same-commit",
            "variants": [
                {
                    "name": "full",
                    "ablate": "",
                    "modules": "pawn_structure",
                    "baseline_modules": "",
                }
            ],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc == 0, f"a same-commit screen request with differing module masks resolves ({err})")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 1,
            "baseline_mode": "same-commit",
            "variants": [
                {"name": "full", "ablate": "", "modules": "king_attack", "baseline_modules": "king_attack"}
            ],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc != 0, "a same-commit request with identical module masks is rejected")
    check("two different effective configurations" in err, "the rejection names the effective configurations")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 1,
            "baseline_mode": "same-commit",
            "variants": [
                {"name": "full", "ablate": "", "modules": "king_attack", "baseline_modules": ""}
            ],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc != 0, "spelling the shipped default explicitly is refused as a no-op pair")
    check("two different effective configurations" in err, "the no-op pair is named as such")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 1,
            "baseline_mode": "same-commit",
            "variants": [
                {"name": "full", "ablate": "king_attack", "modules": "htn", "baseline_modules": ""}
            ],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc == 0, "a candidate ablation combined with a differing module mask still resolves")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 1,
            "baseline_mode": "same-commit",
            "variants": [
                {"name": "full", "ablate": "", "modules": "king_attack", "baseline_modules": ""},
                {"name": "other", "ablate": "", "modules": "", "baseline_modules": "king_attack"},
            ],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc != 0, "a same-commit request with more than one variant is rejected")
    check("exactly one variant" in err, "the rejection names the variant count")

    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "screen",
            "seed": 1,
            "baseline_mode": "nonsense",
            "variants": [FULL],
            "opening_suites": ["benches/openings-20.txt"],
        }
    )
    check(rc != 0, "an unknown baseline mode is rejected")
    check("unknown baseline mode" in err, "the rejection names the unknown baseline mode")


def test_the_extended_profile_carries_the_same_commit_module_masks() -> None:
    """The extended tournament is frozen except for the paired same-commit route."""
    rc, out, err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 20261202,
            "baseline_mode": "same-commit",
            "variants": [
                {
                    "name": "full",
                    "ablate": "",
                    "modules": "htn",
                    "baseline_modules": "",
                }
            ],
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc == 0, f"a same-commit extended request resolves ({err})")
    check("baseline_mode=same-commit" in out, "the same-commit baseline mode is exported")
    check("extended_candidate_modules=htn" in out,
          "the candidate module mask of the extended run is exported")
    check("extended_baseline_modules=" in out,
          "the baseline module mask of the extended run is exported")

    # Under the pinned baseline the extended profile still refuses module masks:
    # the pinned reference predates the module switch.
    rc, _out, err = resolve(
        {
            "schema": 1,
            "profile": "extended",
            "seed": 1,
            "baseline_mode": "pinned",
            "variants": [
                {"name": "full", "ablate": "", "modules": "king_attack", "baseline_modules": ""}
            ],
            "opening_suites": BATCH_SUITES,
        }
    )
    check(rc != 0, "the pinned extended profile still refuses a module variant")
    check("module variants" in err, "the rejection names the module variants")


def test_an_unknown_profile_is_rejected() -> None:
    rc, _out, err = resolve(
        {"schema": 1, "profile": "nonsense", "seed": 1, "variants": [FULL]}
    )
    check(rc != 0, "an unknown profile is rejected")
    check("unknown benchmark profile" in err, "the rejection names the unknown profile")


def bash_exe() -> str:
    """Resolve a real bash: on Windows, bare `bash` is System32\bash.exe (the
    WSL launcher, which fails with 'install a distribution' when WSL has no
    distro — run 46361986364's UTF-16 stdout); Git Bash must be named
    explicitly (it is what `shell: bash` means in Actions)."""
    if os.name == "nt":
        for root in (
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ):
            if not root:
                continue
            candidate = Path(root) / "Git" / "bin" / "bash.exe"
            if candidate.is_file():
                return str(candidate)
    return "bash"


def dispatch(profile: str, seed: str, modules: str = "") -> tuple[int, str, str]:
    """Run the manual-dispatch branch; return (rc, the resolved outputs, a diagnostic tail)."""
    script = dispatch_source()
    with tempfile.TemporaryDirectory() as td:
        out_file = Path(td) / "github_output"
        env = {
            # Merge os.environ: a bare 4-key env has no PATH, which POSIX
            # masks via the execvp default path but Windows cannot resolve
            # bash/python3 in (run 46358997292's windows failure).
            **os.environ,
            "EVENT_NAME": "workflow_dispatch",
            "INPUT_PROFILE": profile,
            "INPUT_SEED": seed,
            "INPUT_MODULES": modules,
            "GITHUB_OUTPUT": str(out_file),
        }
        proc = subprocess.run(
            [bash_exe(), "-c", script], capture_output=True, text=True, env=env, timeout=60
        )
        resolved = out_file.read_text(encoding="utf-8") if out_file.is_file() else ""
        diag = (
            f"rc={proc.returncode} out_exists={out_file.is_file()}"
            f" stdout={proc.stdout[-200:]!r} stderr={proc.stderr[-300:]!r}"
        )
    return proc.returncode, resolved, diag


def test_the_manual_dispatch_branch_resolves_the_right_suites() -> None:
    rc, resolved, diag = dispatch("quick", "20261124")
    check(rc == 0, f"a manual quick dispatch resolves ({diag})")
    check("profile=quick" in resolved, "the quick profile is exported")
    check("seed=20261124" in resolved, "the seed is exported")
    check("suites=benches/openings-20.txt" in resolved, "the quick profile uses the 20-opening suite")
    check(
        "suites=benches/rating-openings-100-batchA.txt,benches/rating-openings-100-batchB.txt"
        not in resolved,
        "the quick profile does not use the 100-opening batch suites",
    )

    for profile in ("screen", "extended"):
        rc, resolved, diag = dispatch(profile, "20261201")
        check(rc == 0, f"a manual {profile} dispatch resolves ({diag})")
        check(f"profile={profile}" in resolved, f"the {profile} profile is exported")
        check(
            "suites=benches/rating-openings-100-batchA.txt,benches/rating-openings-100-batchB.txt"
            in resolved,
            f"the {profile} profile uses the frozen 100-opening batch suites",
        )
        check(
            "suites=benches/openings-20.txt" not in resolved,
            f"the {profile} profile does not use the 20-opening quick suite",
        )

    rc, _resolved, _diag = dispatch("nonsense", "20261201")
    check(rc != 0, "a manual dispatch with an unknown profile is rejected")
    rc, _resolved, _diag = dispatch("quick", "not-a-number")
    check(rc != 0, "a manual dispatch with a non-numeric seed is rejected")
    rc, _resolved, _diag = dispatch("quick", "")
    check(rc != 0, "a manual dispatch with an empty seed is rejected")



def test_module_variants_flow_through_the_dispatch_branch() -> None:
    rc, resolved, diag = dispatch("quick", "20261124", "king_danger")
    check(rc == 0, f"a quick dispatch with a module spec resolves ({diag})")
    check(
        'variants=[{"name":"full","ablate":"","modules":"king_danger"}]' in resolved,
        "the module spec is exported as part of the variant identity",
    )
    check("modules=king_danger" in resolved,
          "the request-level module output is exported for the extended job")

    rc, resolved, diag = dispatch("extended", "20261201", "king_danger")
    check(rc == 0, f"an extended dispatch with a module spec resolves (stage 2 needs it) ({diag})")
    check("modules=king_danger" in resolved,
          "the extended dispatch exports the request-level module output")

    rc, resolved, diag = dispatch("quick", "20261124", "")
    check(rc == 0, f"a quick dispatch with an empty module spec resolves ({diag})")
    check('"modules":""' in resolved or 'modules":" "' in resolved or 'modules\=' in resolved,
          "the empty module spec is exported as the default identity")


def test_the_module_vocabulary_is_enforced() -> None:
    for spec in ("", "all", "king_danger", "htn,king_danger"):
        rc, err = validate_modules(spec)
        check(rc == 0, f"the module spec {spec!r} is accepted")
    for spec in ("Bogus", "king_danger,bogus", ",", "King_Danger", "king danger"):
        rc, err = validate_modules(spec)
        check(rc != 0, f"the module spec {spec!r} is rejected")
        check("unknown module term" in err, "the rejection names the unknown module term")


def main() -> int:
    test_the_manual_dispatch_branch_resolves_the_right_suites()
    test_module_variants_flow_through_the_dispatch_branch()
    test_the_module_vocabulary_is_enforced()
    test_the_extended_profile_rejects_what_it_cannot_measure()
    test_the_screen_profile_still_runs_the_ablation_variants()
    test_the_screen_profile_carries_the_per_engine_module_masks()
    test_the_same_commit_baseline_is_resolved_and_validated()
    test_the_extended_profile_carries_the_same_commit_module_masks()
    test_an_unknown_profile_is_rejected()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
