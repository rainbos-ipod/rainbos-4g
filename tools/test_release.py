#!/usr/bin/env python3
"""Checks release.py's guard on extension versions, without building anything.

    python3 tools/test_release.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release import check, unbumped  # noqa: E402

LAST = {"custom-eq": {"version": "1.0", "sha256": "aa"}, "gapless": {"version": "1.2", "sha256": "bb"}}


class Guard(unittest.TestCase):
    def test_a_changed_rbx_with_the_same_version_is_refused_by_name(self):
        built = {**LAST, "custom-eq": {"version": "1.0", "sha256": "cc"}}
        (problem,) = unbumped(LAST, built)
        self.assertTrue(problem.startswith("custom-eq: its .rbx changed"), problem)

    def test_a_bumped_version_or_an_unchanged_rbx_is_allowed(self):
        self.assertEqual(unbumped(LAST, LAST), [])
        self.assertEqual(unbumped(LAST, {**LAST, "custom-eq": {"version": "1.1", "sha256": "cc"}}), [])
        self.assertEqual(unbumped(LAST, {**LAST, "gapless": {"version": "1.10", "sha256": "bb"}}), [])

    def test_a_version_that_goes_down_is_refused(self):
        (problem,) = unbumped(LAST, {**LAST, "gapless": {"version": "1.1", "sha256": "dd"}})
        self.assertIn("gapless: version 1.1 is older than 1.2", problem)

    def test_an_extension_new_since_the_last_release_or_no_record_at_all_is_allowed(self):
        self.assertEqual(unbumped(LAST, {**LAST, "quick-scroll": {"version": "1.0", "sha256": "ee"}}), [])
        self.assertEqual(unbumped({}, LAST), [])


class Manifest(unittest.TestCase):
    FIELDS = {"display_name": "Custom EQ", "description": "Five bands.", "where": "Settings › Custom EQ"}

    def test_a_release_needs_a_major_minor_version(self):
        folder = Path("custom-eq")
        self.assertIsNone(check({**self.FIELDS, "version": "1.0"}, folder))
        for bad in (None, "1", "1.0.2", "v1.0", 1.0):
            with self.subTest(bad):
                manifest = {**self.FIELDS} if bad is None else {**self.FIELDS, "version": bad}
                self.assertIn("needs version", check(manifest, folder))


if __name__ == "__main__":
    unittest.main(verbosity=2)
