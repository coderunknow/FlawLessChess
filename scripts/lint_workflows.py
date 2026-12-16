#!/usr/bin/env python3
"""Lint every GitHub Actions workflow with the pinned actionlint distribution.

The npm package is pinned here rather than floated by npx, so local runs and CI
use the same checker. The checker understands this repository's supported
GitHub concurrency `queue` key and `ubuntu-24.04` runner label. Its optional
ShellCheck and Pyflakes executables are disabled explicitly so actionlint is not
made dependent on ambient host tools that CI does not install.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
ACTIONLINT_PACKAGE = "@kjanat/actionlint@1.17.1"


def workflow_files() -> list[pathlib.Path]:
    """Return every workflow file, including both supported YAML extensions."""
    return sorted(
        path.relative_to(ROOT)
        for path in WORKFLOWS.iterdir()
        if path.is_file() and path.suffix in (".yml", ".yaml")
    )


def command_for(npm: str, files: list[pathlib.Path]) -> list[str]:
    """Build an argv vector (not shell source) for a reproducible lint run."""
    return [
        npm,
        "exec",
        "--yes",
        f"--package={ACTIONLINT_PACKAGE}",
        "--",
        "actionlint",
        "--no-color",
        "-shellcheck=",
        "-pyflakes=",
        *(str(path) for path in files),
    ]


def main() -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("npm is required to run the pinned GitHub Actions workflow linter", file=sys.stderr)
        return 2

    files = workflow_files()
    if not files:
        print(f"no .yml or .yaml workflows found under {WORKFLOWS}", file=sys.stderr)
        return 2

    print(f"Linting {len(files)} workflow files with {ACTIONLINT_PACKAGE}")
    try:
        result = subprocess.run(command_for(npm, files), cwd=ROOT, check=False)
    except OSError as exc:
        print(f"could not start npm workflow linter: {exc}", file=sys.stderr)
        return 2
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
