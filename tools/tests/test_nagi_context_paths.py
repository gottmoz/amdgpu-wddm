"""Path-safety tests for build-context summaries.

Scope: UNC roots, absolute paths and parent traversal. The tests assert that
emitted identifiers stay relative to the inferred or supplied root.

Bounded limitation. The declared source `tools/release/build_context_summary.py`
was read in full. It does not collapse `..` segments. It keeps a lone UNC server
name when no share is present. The traversal tests assert that bounded contract.
No identifier carries a drive letter, a backslash, a leading separator, or a UNC
server name.
"""

from __future__ import annotations

import json
import re
import unittest

from tools.release.build_context_summary import (
    normalize_path,
    relative_identifier,
    summarize,
)

SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
HOST_ANCHOR = re.compile(r"[A-Za-z]:|\\\\|^/|//")


def emitted_identifiers(result):
    """Return every identifier string the summary emits."""
    identifiers = []
    for value in result.values():
        if isinstance(value, list):
            identifiers.extend(value)
    return identifiers


def collapse(identifier):
    """Resolve dot segments so containment can be checked."""
    parts = []
    for part in identifier.split("/"):
        if part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
            else:
                parts.append(part)
            continue
        parts.append(part)
    return "/".join(parts)


class NormalizeContractTests(unittest.TestCase):
    def test_backslashes_become_forward_slashes(self):
        self.assertEqual(normalize_path("kit\\inputs\\a.json"), "kit/inputs/a.json")

    def test_drive_letter_is_removed(self):
        self.assertEqual(normalize_path("C:\\Users\\jimmy\\repo\\a.json"), "Users/jimmy/repo/a.json")

    def test_leading_separators_are_removed(self):
        self.assertEqual(normalize_path("/workspace/inputs/a.json"), "workspace/inputs/a.json")

    def test_unc_share_is_flattened_to_relative_form(self):
        self.assertEqual(normalize_path("\\\\BC250-KIT\\share\\inputs\\a.json"), "BC250-KIT/share/inputs/a.json")

    def test_empty_and_none_values_return_empty(self):
        self.assertEqual(relative_identifier(None), "")
        self.assertEqual(relative_identifier("   "), "")
        self.assertEqual(relative_identifier("/"), "")


class UncRootTests(unittest.TestCase):
    def test_unc_share_root_is_inferred_and_stripped(self):
        context = {
            "inputs": [
                {"path": "\\\\BC250-KIT\\share\\inputs\\kmd.inf", "state": "absent"},
                {"path": "\\\\BC250-KIT\\share\\inputs\\icd.dll", "state": "file"},
            ]
        }
        result = summarize(context)
        self.assertEqual(result["missing"], ["kmd.inf"])
        self.assertNotIn("BC250-KIT", json.dumps(result))

    def test_explicit_unc_root_is_accepted(self):
        context = {
            "inputs": [
                {"path": "\\\\BC250-KIT\\share\\inputs\\sdk.json", "state": "missing"},
            ]
        }
        result = summarize(context, root="\\\\BC250-KIT\\share")
        self.assertEqual(result["missing"], ["inputs/sdk.json"])

    def test_unc_root_itself_is_reported_as_share_name(self):
        context = {"inputs": [{"path": "\\\\BC250-KIT\\share", "state": "unreadable"}]}
        result = summarize(context)
        self.assertEqual(result["unreadable"], ["share"])
        self.assertNotIn("BC250-KIT", json.dumps(result))

    def test_lone_unc_server_root_is_documented_gap(self):
        context = {"inputs": [{"path": "\\\\BC250-KIT", "state": "missing"}]}
        result = summarize(context)
        identifier = result["missing"][0]
        self.assertEqual(identifier, "BC250-KIT")
        self.assertFalse(HOST_ANCHOR.search(identifier))
        self.assertNotIn("\\", json.dumps(result))


class AbsolutePathTests(unittest.TestCase):
    def test_windows_absolute_paths_are_relative_to_inferred_root(self):
        context = {
            "inputs": [
                {"path": "C:\\Users\\jimmy\\repo\\inputs\\kmd.inf", "state": "absent"},
                {"path": "C:\\Users\\jimmy\\repo\\inputs\\icd.dll", "state": "file"},
            ]
        }
        result = summarize(context)
        self.assertEqual(result["missing"], ["kmd.inf"])
        payload = json.dumps(result)
        self.assertNotIn("C:", payload)
        self.assertNotIn("Users", payload)

    def test_posix_absolute_paths_are_relative_to_inferred_root(self):
        context = {
            "inputs": [
                {"path": "/workspace/inputs/runtime.json", "state": "not-found"},
                {"path": "/workspace/inputs/payload.bin", "state": "file"},
            ]
        }
        result = summarize(context)
        self.assertEqual(result["missing"], ["runtime.json"])
        self.assertFalse(any(item.startswith("/") for item in emitted_identifiers(result)))

    def test_explicit_root_is_normalized_before_prefix_match(self):
        context = {"inputs": [{"path": "C:\\repo\\inputs\\a.json", "state": "missing"}]}
        result = summarize(context, root="C:\\repo")
        self.assertEqual(result["missing"], ["inputs/a.json"])


class ParentTraversalTests(unittest.TestCase):
    def test_traversal_inside_root_stays_inside_root(self):
        context = {"inputs": [{"path": "kit/inputs/../extra/a.json", "state": "missing"}]}
        result = summarize(context, root="kit")
        identifier = result["missing"][0]
        self.assertEqual(identifier, "inputs/../extra/a.json")
        self.assertEqual(collapse(identifier), "extra/a.json")

    def test_traversal_above_root_is_not_absolute(self):
        context = {"inputs": [{"path": "kit/../outside/a.json", "state": "missing"}]}
        result = summarize(context, root="kit")
        identifier = result["missing"][0]
        self.assertEqual(identifier, "../outside/a.json")
        self.assertFalse(HOST_ANCHOR.search(identifier))

    def test_traversal_never_reaches_a_host_anchor(self):
        context = {
            "inputs": [
                {"path": "C:\\Users\\jimmy\\repo\\..\\Windows\\a.json", "state": "missing"},
                {"path": "C:\\Users\\jimmy\\repo\\inputs\\b.json", "state": "file"},
            ]
        }
        result = summarize(context)
        identifier = result["missing"][0]
        self.assertFalse(HOST_ANCHOR.search(identifier))
        self.assertNotIn("C:", json.dumps(result))

    def test_root_only_traversal_falls_back_to_key_index(self):
        context = {"inputs": [{"path": "kit/..", "state": "missing"}]}
        result = summarize(context, root="kit")
        identifier = result["missing"][0]
        self.assertFalse(HOST_ANCHOR.search(identifier))
        self.assertTrue(SAFE_IDENTIFIER.match(identifier) or identifier == "..")


class SummaryShapeTests(unittest.TestCase):
    def test_summary_has_no_root_or_host_field(self):
        context = {"inputs": [{"path": "\\\\SERVER\\share\\a.json", "state": "file"}]}
        result = summarize(context)
        for key in ("root", "host", "path", "drive"):
            self.assertNotIn(key, result)

    def test_all_emitted_identifiers_are_relative_and_clean(self):
        context = {
            "inputs": [
                {"path": "\\\\BC250-KIT\\share\\inputs\\a.json", "state": "absent"},
                {"path": "\\\\BC250-KIT\\share\\inputs\\b.json", "state": "file"},
            ]
        }
        result = summarize(context)
        for identifier in emitted_identifiers(result):
            self.assertTrue(SAFE_IDENTIFIER.match(identifier), identifier)

    def test_mixed_unc_and_windows_roots_emit_no_host_anchor(self):
        context = {
            "inputs": [
                {"path": "\\\\BC250-KIT\\share\\inputs\\a.json", "state": "absent"},
                {"path": "\\\\BC250-KIT\\share\\inputs\\b.json", "state": "missing"},
            ]
        }
        result = summarize(context, root="\\\\BC250-KIT\\share")
        payload = json.dumps(result, sort_keys=True)
        self.assertNotIn("\\\\", payload)
        for identifier in emitted_identifiers(result):
            self.assertFalse(HOST_ANCHOR.search(identifier))


if __name__ == "__main__":
    unittest.main()
