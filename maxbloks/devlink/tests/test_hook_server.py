# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import socket
import threading
import time
import unittest

from maxbloks.devlink import devhook, hook_server


class TestHookServer(unittest.TestCase):

    def setUp(self):
        self.subject = hook_server.HookServer(0)
        self.addCleanup(self.subject.close)

    def test_without_game(self):
        self.assertIn("error", self.subject.request({"cmd": "state"}))

    def test_round_trip_and_disconnect(self):
        sock = socket.create_connection(("127.0.0.1", self.subject.port))
        hook = devhook.Hook(devhook.LineChannel(sock))
        hook.state_callback = lambda: 5
        done = threading.Event()

        def game():
            while not done.is_set():
                hook.pump()
                time.sleep(0.01)

        thread = threading.Thread(target=game)
        thread.start()
        time.sleep(0.1)
        self.assertEqual(self.subject.request({"cmd": "state"})["state"], 5)
        done.set()
        thread.join()
        self.assertIn("error", self.subject.request({"cmd": "state"}, timeout=0.05))
        sock.close()
        self.assertIn("error", self.subject.request({"cmd": "state"}, timeout=0.5))
