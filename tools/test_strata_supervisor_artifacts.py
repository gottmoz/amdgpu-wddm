"""Regression tests for task-scoped artifact change detection."""

import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strata_supervisor


class DeclaredOutputChangeTests(unittest.TestCase):
    def setUp(self):
        self.original_root = strata_supervisor.ROOT
        self.temp = tempfile.TemporaryDirectory()
        strata_supervisor.ROOT = Path(self.temp.name)
        self.task = {"allowed_writes": ["result.md"]}

    def tearDown(self):
        strata_supervisor.ROOT = self.original_root
        self.temp.cleanup()

    def test_existing_unchanged_output_is_not_a_task_result(self):
        output = strata_supervisor.ROOT / "result.md"
        output.write_text("old result", encoding="utf-8")
        before = strata_supervisor.declared_output_snapshots(self.task)

        self.assertFalse(strata_supervisor.declared_outputs_changed(self.task, before))

    def test_changed_existing_output_is_a_task_result(self):
        output = strata_supervisor.ROOT / "result.md"
        output.write_text("old result", encoding="utf-8")
        before = strata_supervisor.declared_output_snapshots(self.task)
        output.write_text("new result", encoding="utf-8")

        self.assertTrue(strata_supervisor.declared_outputs_changed(self.task, before))

    def test_created_output_is_a_task_result(self):
        before = strata_supervisor.declared_output_snapshots(self.task)
        output = strata_supervisor.ROOT / "result.md"
        output.write_text("new result", encoding="utf-8")

        self.assertTrue(strata_supervisor.declared_outputs_changed(self.task, before))

    def test_missing_output_is_not_a_task_result(self):
        before = strata_supervisor.declared_output_snapshots(self.task)

        self.assertFalse(strata_supervisor.declared_outputs_changed(self.task, before))


if __name__ == "__main__":
    unittest.main()
