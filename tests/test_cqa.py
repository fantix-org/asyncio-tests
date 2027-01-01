"""Code quality checks, each run with a development tool when it is installed.

The tools are development dependencies only, so a test whose tool is missing
is skipped.
"""

import importlib.util
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class CQATests(unittest.TestCase):
    def run_tool(self, module, *args):
        """Run ``python -m module`` on the repository, skip if not installed."""
        if importlib.util.find_spec(module) is None:
            self.skipTest(f"{module} is not installed")
        proc = subprocess.run(
            [sys.executable, "-m", module, *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    # @lat: [[self-tests#Code quality#The code is formatted]]
    def test_format(self):
        self.run_tool("ruff", "format", "--check", "--diff")

    # @lat: [[self-tests#Code quality#The code passes the linter]]
    def test_lint(self):
        self.run_tool("ruff", "check", "--no-fix")
