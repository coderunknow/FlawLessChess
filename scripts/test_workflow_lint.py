#!/usr/bin/env python3
"""Regression tests for the pinned GitHub Actions workflow lint gate."""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import unittest
from unittest import mock

import lint_workflows


class WorkflowLintTests(unittest.TestCase):
    def test_discovers_both_yaml_extensions_in_sorted_order(self) -> None:
        self.assertEqual(
            lint_workflows.workflow_files(),
            sorted(
                path.relative_to(lint_workflows.ROOT)
                for path in lint_workflows.WORKFLOWS.iterdir()
                if path.is_file() and path.suffix in (".yml", ".yaml")
            ),
        )

    def test_command_uses_exact_package_pin_and_no_shell(self) -> None:
        files = [
            pathlib.Path(".github/workflows/first.yml"),
            pathlib.Path(".github/workflows/second.yaml"),
        ]
        command = lint_workflows.command_for("/usr/bin/npm", files)
        self.assertEqual(
            command,
            [
                "/usr/bin/npm",
                "exec",
                "--yes",
                "--package=@kjanat/actionlint@1.17.1",
                "--",
                "actionlint",
                "--no-color",
                "-shellcheck=",
                "-pyflakes=",
                ".github/workflows/first.yml",
                ".github/workflows/second.yaml",
            ],
        )

    def test_main_propagates_linter_exit_status(self) -> None:
        files = [pathlib.Path(".github/workflows/ci.yml")]
        completed = subprocess.CompletedProcess([], 1)
        with (
            mock.patch.object(lint_workflows.shutil, "which", return_value="/usr/bin/npm"),
            mock.patch.object(lint_workflows, "workflow_files", return_value=files),
            mock.patch.object(lint_workflows.subprocess, "run", return_value=completed) as run,
        ):
            self.assertEqual(lint_workflows.main(), 1)
        run.assert_called_once_with(
            lint_workflows.command_for("/usr/bin/npm", files),
            cwd=lint_workflows.ROOT,
            check=False,
        )

    def test_main_fails_closed_without_npm(self) -> None:
        with mock.patch.object(lint_workflows.shutil, "which", return_value=None):
            self.assertEqual(lint_workflows.main(), 2)

    def test_main_fails_closed_when_no_workflows_exist(self) -> None:
        with (
            mock.patch.object(lint_workflows.shutil, "which", return_value="/usr/bin/npm"),
            mock.patch.object(lint_workflows, "workflow_files", return_value=[]),
        ):
            self.assertEqual(lint_workflows.main(), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
