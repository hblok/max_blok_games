# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from maxbloks.devlink import pairing


class TestPairing(unittest.TestCase):

    def test_code(self):
        subject = pairing.Pairing(delay=0)
        self.assertRegex(subject.code, r"^\d{6}$")
        self.assertFalse(subject.check(None))
        self.assertFalse(subject.check("nope"))
        self.assertFalse(subject.paired)
        self.assertTrue(subject.check(subject.code))
        self.assertTrue(subject.paired)
