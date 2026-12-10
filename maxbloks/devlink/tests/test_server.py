# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""End to end: the CLI's client against a real server and a pushed game."""

import hashlib
import pathlib
import tempfile
import threading
import time
import unittest
from unittest import mock

from maxbloks.devlink import api, hook_server, jobs, pairing, server
from tools import devlink

GAME = """
import os, time
from maxbloks.g import devhook
import pygame

pygame.display.init()
screen = pygame.display.set_mode((64, 48))
devhook.attach(screen)
devhook.on_state(lambda: {"a": devhook.button_held(0)})
print("ready", flush=True)
while True:
    devhook.pump()
    time.sleep(0.01)
"""


class TestServer(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.hook = hook_server.HookServer(0)
        self.runner = jobs.JobRunner(self.root, self.hook.port)
        calls = api.Api(self.root, self.runner, self.hook)
        self.server = server.create(calls, pairing.Pairing("123456", delay=0), "dev",
                                    port=0, host="127.0.0.1")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.hook.close)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.runner.stop)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        self.client = devlink.Client(self.host, "123456")

    def push_game(self):
        source = self.root / "src"
        source.mkdir()
        (source / "main.py").write_text(GAME)
        hook = pathlib.Path(devlink.REPO) / "maxbloks" / "common" / "devhook.py"
        (source / "devhook.py").symlink_to(hook.resolve())
        body = devlink.pack(source)
        return self.client.call("PUT", "/apps/g", body,
                                {"X-Devlink-Sha256": hashlib.sha256(body).hexdigest()})

    def test_code_is_required_except_for_ping(self):
        stranger = devlink.Client(self.host, "000000")
        self.assertEqual(stranger.call("GET", "/ping")["name"], "dev")
        with self.assertRaisesRegex(devlink.DeviceError, "401"):
            stranger.call("GET", "/log?since=0")

    @mock.patch.dict("os.environ", {"SDL_VIDEODRIVER": "dummy"})
    def test_push_run_hook_stop(self):
        self.assertEqual(self.push_game()["installed"], ["app"])
        self.client.call("POST", "/run", {"app": "g"})
        deadline = time.monotonic() + 15
        while "ready" not in self.client.call("GET", "/log?since=0")["lines"]:
            self.assertLess(time.monotonic(), deadline, self.runner.log.tail(20))
            time.sleep(0.1)
        self.assertEqual(self.client.call("GET", "/screenshot")[:4], b"\x89PNG")
        self.client.call("POST", "/input", devlink.parse_presses("A:3000"))
        time.sleep(0.1)
        self.assertEqual(self.client.call("GET", "/state"), {"state": {"a": True}})
        self.assertTrue(self.client.call("POST", "/stop", {})["stopped"])
