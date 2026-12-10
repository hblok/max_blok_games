# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import tempfile
import unittest
from unittest import mock

import pygame

from maxbloks.devlink import app, constants


class TestApp(unittest.TestCase):

    def setUp(self):
        env = mock.patch.dict("os.environ", {"SDL_VIDEODRIVER": "dummy"})
        env.start()
        self.addCleanup(env.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.subject = app.App(folder.name, port=0, hook_port=0)
        self.addCleanup(self.subject.server.server_close)
        self.addCleanup(self.subject.hook.close)
        self.addCleanup(pygame.display.quit)
        self.subject.open_display()

    def post(self, kind, button, now):
        pygame.event.post(pygame.event.Event(kind, button=button))
        self.subject.handle_events(now)

    def test_buttons(self):
        self.post(pygame.JOYBUTTONDOWN, constants.BUTTONS["Y"], 0)
        self.assertTrue(self.subject.api.exec_enabled)
        self.post(pygame.JOYBUTTONDOWN, constants.BUTTONS["MENU"], 0)
        self.assertTrue(self.subject.running)
        self.subject.handle_events(constants.QUIT_HOLD_SECONDS)
        self.assertFalse(self.subject.running)

    def test_display_hand_over(self):
        self.subject.step()
        self.assertEqual(self.subject.screenshot()[:4], b"\x89PNG")
        with mock.patch.object(type(self.subject.jobs), "running", True):
            self.subject.step()
        self.assertIsNone(self.subject.status)
        self.subject.step()
        self.assertIsNotNone(self.subject.status)
