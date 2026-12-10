# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import pathlib
import tempfile
import unittest

from maxbloks.devlink import info


class TestInfo(unittest.TestCase):

    def test_collect(self):
        with tempfile.TemporaryDirectory() as folder:
            app = pathlib.Path(folder) / "maxbloks" / "g"
            app.mkdir(parents=True)
            (app / "version.json").write_text('{"version": "1.2.3"}')
            facts = info.collect(folder, ["g", "h"], {})
        self.assertEqual(facts["apps"], {"g": "1.2.3", "h": None})
        self.assertTrue(facts["model"])
        self.assertTrue(info.local_ip())
