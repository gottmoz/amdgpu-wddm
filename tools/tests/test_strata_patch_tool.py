"""Tests for scoped unified-diff edits."""
import subprocess
import sys
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import strata_supervisor as worker


class ScopedPatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        git_env = {key: value for key, value in os.environ.items()
                   if key != "GIT_CONFIG_COUNT" and not key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, env=git_env)
        subprocess.run(["git", "config", "user.email", "strata-tests@example.invalid"],
                       cwd=self.root, check=True, env=git_env)
        subprocess.run(["git", "config", "user.name", "Strata tests"], cwd=self.root, check=True, env=git_env)
        path = self.root / "tools/tests/sample.py"
        path.parent.mkdir(parents=True)
        path.write_text("VALUE = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "--", "tools/tests/sample.py"], cwd=self.root, check=True, env=git_env)
        subprocess.run(["git", "commit", "-qm", "fixture"], cwd=self.root, check=True, env=git_env)
        self.task = {"allowed_writes": ["tools/tests/sample.py"]}

    def test_applies_one_declared_file_patch(self):
        patch_text = (
            "diff --git a/tools/tests/sample.py b/tools/tests/sample.py\n"
            "--- a/tools/tests/sample.py\n+++ b/tools/tests/sample.py\n"
            "@@ -1 +1 @@\n-VALUE = 1\n+VALUE = 2\n"
        )
        with patch.object(worker, "ROOT", self.root):
            result = worker.apply_patch_file("tools/tests/sample.py", patch_text, self.task)
        self.assertEqual(result["changed"], "tools/tests/sample.py")
        self.assertEqual((self.root / "tools/tests/sample.py").read_text(encoding="utf-8"), "VALUE = 2\n")

    def test_rejects_undeclared_or_multi_file_patch(self):
        valid = (
            "diff --git a/tools/tests/sample.py b/tools/tests/sample.py\n"
            "--- a/tools/tests/sample.py\n+++ b/tools/tests/sample.py\n"
            "@@ -1 +1 @@\n-VALUE = 1\n+VALUE = 2\n"
        )
        extra = valid + valid.replace("sample.py", "other.py")
        with patch.object(worker, "ROOT", self.root):
            with self.assertRaisesRegex(ValueError, "declared"):
                worker.apply_patch_file("tools/tests/other.py", valid, self.task)
            with self.assertRaisesRegex(ValueError, "one declared file"):
                worker.apply_patch_file("tools/tests/sample.py", extra, self.task)
        self.assertEqual((self.root / "tools/tests/sample.py").read_text(encoding="utf-8"), "VALUE = 1\n")

    def test_patch_tool_requires_task_scoped_code_write_path(self):
        docs_task = {"sources": ["README.md"], "allowed_writes": ["docs/research/note.md"]}
        code_task = {"sources": ["README.md"], "allowed_writes": ["tools/tests/new_test.py"]}
        self.assertNotIn("apply_patch", {x["function"]["name"] for x in worker.definitions(docs_task)})
        self.assertIn("apply_patch", {x["function"]["name"] for x in worker.definitions(code_task)})


if __name__ == "__main__":
    unittest.main()
