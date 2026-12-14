#!/usr/bin/env python3
"""The core tests take the extensions a 4G mono release takes (ticket 0268).

    python3 core/test_paths.py
"""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO, extension_folders  # noqa: E402

SCRATCH = REPO / "build/test_paths"


class ExtensionFolders(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        self.addCleanup(shutil.rmtree, SCRATCH, ignore_errors=True)

    def test_only_extensions_that_list_the_4g_mono_or_list_no_models_are_built(self):
        for name, models in (("mono", ["ipod-4g-mono"]), ("both", ["ipod-mini-2g", "ipod-4g-mono"]),
                             ("mini", ["ipod-mini-2g"]), ("video", ["ipod-video-5g"]), ("unlisted", None)):
            (SCRATCH / name).mkdir(parents=True)
            listing = {"models": models} if models else {}
            (SCRATCH / name / "extension.json").write_text(json.dumps({"name": name, **listing}))
        self.assertEqual([f.name for f in extension_folders(SCRATCH)], ["both", "hello", "mono", "unlisted"])
        self.assertIn(REPO / "extensions/hello", extension_folders(SCRATCH))


if __name__ == "__main__":
    unittest.main(verbosity=2)
