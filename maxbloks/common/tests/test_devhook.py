# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import socket
import unittest
from unittest import mock

from maxbloks.common import devhook


class TestDevhook(unittest.TestCase):

    def setUp(self):
        self.near, self.far = socket.socketpair()
        self.addCleanup(self.near.close)
        self.addCleanup(self.far.close)
        self.hook = devhook.Hook(devhook.LineChannel(self.near))
        self.agent = devhook.LineChannel(self.far)

    def test_message_split_over_two_packets(self):
        self.far.sendall(b'{"cmd": "st')
        self.assertIsNone(self.hook.channel.receive())
        self.far.sendall(b'ate"}\n{"x": 1}\n')
        self.assertEqual(self.hook.channel.receive(), {"cmd": "state"})
        self.assertEqual(self.hook.channel.receive(), {"x": 1})

    def test_state_request_is_answered_with_its_id(self):
        self.hook.state_callback = lambda: {"score": 3}
        self.agent.send({"cmd": "state", "id": 7})
        self.hook.pump()
        self.assertEqual(self.agent.receive(1), {"state": {"score": 3}, "id": 7})

    def test_bad_request_does_not_raise(self):
        self.assertIn("error", self.hook.handle({"cmd": "nope"}))
        self.assertIn("error", self.hook.handle({"cmd": "input"}))
        self.assertIn("error", self.hook.handle({"cmd": "screenshot"}))

    def test_input_is_held_then_released(self):
        with mock.patch.object(devhook.pygame.event, "post") as post:
            self.hook.handle({"cmd": "input", "steps": [
                {"button": 1, "hold_ms": 100}, {"hat": [1, 0], "hold_ms": 100}]})
            self.hook.pump(now=10.0)
            self.assertEqual(self.hook.buttons, {1})
            self.hook.pump(now=10.05)
            self.assertEqual(self.hook.buttons, {1})
            self.hook.pump(now=10.2)
            self.assertEqual(self.hook.buttons, set())
            self.hook.pump(now=10.21)
            self.assertEqual(self.hook.hat, (1, 0))
            self.assertEqual(post.call_count, 3)

    def test_closed_channel_is_dropped(self):
        self.far.close()
        self.hook.pump()
        self.assertIsNone(self.hook.channel)
