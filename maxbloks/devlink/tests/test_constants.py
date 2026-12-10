# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import json
import pathlib
import unittest

from maxbloks.devlink import constants


class TestConstants(unittest.TestCase):

    def test_version_matches_version_json(self):
        path = pathlib.Path(constants.__file__).parent / "version.json"
        self.assertEqual(json.loads(path.read_text())["version"], constants.VERSION)

    def test_button_indices_are_unique(self):
        self.assertEqual(len(set(constants.BUTTONS.values())), len(constants.BUTTONS))
