# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

import pygame

from maxbloks.devlink import screen


class TestScreen(unittest.TestCase):

    def test_draw(self):
        surface = pygame.Surface((640, 480))
        screen.StatusScreen(surface).draw("10.0.0.2:8790", "123456", False, "idle",
                                          True, ["a\x00b"])
        self.assertEqual(surface.get_at((0, 0))[:3], screen.BACKGROUND)
