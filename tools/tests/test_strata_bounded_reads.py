"""Bounded source reads keep task context precise without widening file scope."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import strata_supervisor as worker


class BoundedReadTests(unittest.TestCase):
    def test_reads_requested_lines_from_declared_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "source.txt").write_text("".join(f"line {n}\n" for n in range(1, 21)), encoding="utf-8")
            task = {"sources": ["source.txt"]}

            with patch.object(worker, "ROOT", root):
                result = worker.tool("read_file", {"path": "source.txt", "start_line": 9, "max_lines": 3}, task)

        self.assertEqual(result["content"], "line 9\nline 10\nline 11\n")
        self.assertEqual(result["start_line"], 9)
        self.assertEqual(result["end_line"], 11)
        self.assertTrue(result["truncated"])

    def test_rejects_unbounded_or_invalid_line_ranges(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "source.txt").write_text("line\n", encoding="utf-8")
            task = {"sources": ["source.txt"]}
            with patch.object(worker, "ROOT", root):
                for arguments in (
                    {"path": "source.txt", "start_line": 0},
                    {"path": "source.txt", "max_lines": 401},
                    {"path": "source.txt", "max_lines": True},
                ):
                    with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                        worker.tool("read_file", arguments, task)


if __name__ == "__main__":
    unittest.main()
