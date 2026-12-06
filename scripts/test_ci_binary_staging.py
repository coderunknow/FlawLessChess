#!/usr/bin/env python3
"""Regression tests for the CI release-binary path (review thread PRRT_kwDOVgPdlM6-lCiw).

Defect: the Windows build emits `target/release/flawless.exe`, but the staging step hashed and
named the extensionless `target/release/flawless`. The hash appeared to work only through shell
suffix resolution, and the recorded path did not name the file that was hashed.

These tests parse the real `.github/workflows/ci.yml`, extract the resolve and staging scripts,
and run them with bash:

* static checks (every platform): one resolved path feeds every binary step, the staging step has
  no masking, and evidence uploads fail when empty;
* behavioural checks (Linux; the Windows branch is selected with RUNNER_OS_NAME=Windows, so the
  same script logic is exercised without a Windows host): a missing binary terminates, the
  checksum names the resolved file and `sha256sum -c` verifies it, and the manifest names it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"

PASS = 0
FAIL = 0


def check(cond: bool, msg: str) -> bool:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {msg}")
    else:
        FAIL += 1
        print(f"FAIL {msg}")
    return cond


def steps_of(job: str) -> list[dict]:
    doc = yaml.safe_load(CI.read_text(encoding="utf-8"))
    return doc["jobs"][job]["steps"]


def find_step(steps: list[dict], prefix: str) -> dict | None:
    for step in steps:
        if str(step.get("name", "")).startswith(prefix):
            return step
    return None


tests = steps_of("test")
resolve = find_step(tests, "Resolve release binary path")
stage = find_step(tests, "Stage release binary evidence")
upload = find_step(tests, "Upload evidence artifacts")
bench = find_step(tests, "Bench ")

# ---------------------------------------------------------------------------
# Static checks (all platforms)
# ---------------------------------------------------------------------------
check(resolve is not None and resolve.get("id") == "binary",
      "a resolve step with id `binary` exists in the test job")
check(stage is not None, "the release-binary staging step exists")
check(upload is not None, "the evidence upload step exists")
if resolve is None or stage is None or upload is None or bench is None:
    print(f"\n{PASS} checks passed, {FAIL} failed")
    raise SystemExit(1)

for label, step in (("resolve", resolve), ("staging", stage)):
    check(not step.get("continue-on-error"), f"{label} step is not masked by continue-on-error")
# The bench is fail-closed on EVERY OS (2026-12-02). An earlier revision made Windows
# informational, which turned a mandatory check into an advisory one. Assert the absence
# of any masking, and that the step exits on the bench's own status through pipefail.
check("continue-on-error" not in bench,
      "bench step has no continue-on-error on any OS (fail-closed on windows-latest too)")
check("set -euo pipefail" in str(bench.get("run", "")),
      "bench step runs with pipefail, so tee cannot hide a failing bench")

for label, step in (("bench", bench), ("staging", stage)):
    env = step.get("env", {})
    check(env.get("EXE") == "${{ steps.binary.outputs.path }}",
          f"{label} step takes the resolved path from steps.binary (single source)")

check(upload.get("with", {}).get("if-no-files-found") == "error",
      "evidence upload fails when no file is produced (if-no-files-found: error)")

# No bare extensionless binary path may be hashed or named in the test job.
offenders = []
for step in tests:
    run = str(step.get("run", ""))
    for line in run.splitlines():
        if ("sha256sum" in line or "git_commit=" in line) and "target/release/flawless" in line \
                and "flawless.exe" not in line and "$EXE" not in line:
            offenders.append(str(step.get("name")))
check(not offenders, f"no step hashes or names the extensionless binary path (offenders: {offenders})")

# ---------------------------------------------------------------------------
# Behavioural checks (run the real scripts with bash)
# ---------------------------------------------------------------------------
BASH = shutil.which("bash")
if sys.platform == "win32" or BASH is None:
    print("note: behavioural checks run on the Linux job; the Windows branch is covered there "
          "by RUNNER_OS_NAME=Windows.")
else:
    def run_script(script: str, env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess:
        full_env = {"PATH": os.environ.get("PATH", ""), "HOME": str(cwd), **env}
        return subprocess.run([BASH, "-eo", "pipefail", "-c", script], cwd=cwd, env=full_env,
                              capture_output=True, text=True, check=False)

    resolve_script = str(resolve["run"])
    stage_script = str(stage["run"])

    def make_tree(files: list[str]) -> Path:
        root = Path(tempfile.mkdtemp(prefix="ci-binary-"))
        for rel in files:
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"MZ-test-binary\n")
        return root

    # Windows branch: only the .exe exists, so the resolver must choose it.
    root = make_tree(["target/release/flawless.exe"])
    out = root / "gho.txt"
    res = run_script(resolve_script, {"RUNNER_OS_NAME": "Windows", "GITHUB_OUTPUT": str(out)}, root)
    check(res.returncode == 0 and out.read_text().strip() == "path=target/release/flawless.exe",
          "Windows resolver selects target/release/flawless.exe")

    # Windows branch with only the extensionless file: must terminate, not fall through.
    root = make_tree(["target/release/flawless"])
    out = root / "gho.txt"
    res = run_script(resolve_script, {"RUNNER_OS_NAME": "Windows", "GITHUB_OUTPUT": str(out)}, root)
    wrote_path = out.exists() and "path=" in out.read_text()
    check(res.returncode != 0 and not wrote_path,
          "Windows resolver refuses the extensionless file (fail-closed)")

    # Linux branch selects the extensionless binary.
    root = make_tree(["target/release/flawless"])
    out = root / "gho.txt"
    res = run_script(resolve_script, {"RUNNER_OS_NAME": "Linux", "GITHUB_OUTPUT": str(out)}, root)
    check(res.returncode == 0 and out.read_text().strip() == "path=target/release/flawless",
          "Linux resolver selects target/release/flawless")

    # Missing binary: resolver terminates the job.
    root = make_tree([])
    out = root / "gho.txt"
    res = run_script(resolve_script, {"RUNNER_OS_NAME": "Windows", "GITHUB_OUTPUT": str(out)}, root)
    check(res.returncode != 0, "missing binary terminates the resolve step")

    # Staging on Windows: the checksum and manifest name the .exe, and the digest verifies.
    root = make_tree(["target/release/flawless.exe"])
    env = {"MATRIX_OS": "windows-latest", "GIT_SHA": "0" * 40,
           "EXE": "target/release/flawless.exe"}
    res = run_script(stage_script, env, root)
    sha_file = root / "release-binary-windows-latest.sha256"
    manifest = root / "release-manifest-windows-latest.txt"
    check(res.returncode == 0, f"Windows staging succeeds with the .exe present ({res.stderr.strip()[:120]})")
    if sha_file.exists() and manifest.exists():
        sha_text = sha_file.read_text()
        check(sha_text.rstrip().endswith("target/release/flawless.exe"),
              "the checksum names target/release/flawless.exe")
        check("binary=target/release/flawless.exe" in manifest.read_text().splitlines(),
              "the manifest names target/release/flawless.exe")
        verify = subprocess.run(["sha256sum", "-c", sha_file.name], cwd=root,
                                capture_output=True, text=True, check=False)
        check(verify.returncode == 0, "sha256sum -c re-verifies the staged digest")

    # Staging with the binary missing: no checksum may be produced, and the step must fail.
    root = make_tree([])
    res = run_script(stage_script, {"MATRIX_OS": "windows-latest", "GIT_SHA": "0" * 40,
                                    "EXE": "target/release/flawless.exe"}, root)
    check(res.returncode != 0, "staging terminates when the binary is missing")
    check(not (root / "release-binary-windows-latest.sha256").exists(),
          "no checksum file is written for a missing binary")

print(f"\n{PASS} checks passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
