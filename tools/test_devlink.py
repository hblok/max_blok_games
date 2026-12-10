# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import io
import pathlib
import tarfile
import tempfile
import unittest
from unittest import mock

from tools import devlink


class TestDevlink(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)

    def test_parse_presses(self):
        self.assertEqual(devlink.parse_presses("a,wait:200,R1:500,up,key:x"), [
            {"button": "A"}, {"wait_ms": 200}, {"button": "R1", "hold_ms": 500},
            {"hat": [0, 1]}, {"key": "x"}])

    def test_devices_follow_a_new_address(self):
        devices = devlink.Devices(self.root / "d.json")
        devices.set("dev1", "10.0.0.2", "1", "ANBERNIC")
        devices.moved("ANBERNIC", "10.0.0.9")
        again = devlink.Devices(self.root / "d.json")
        self.assertEqual(again.client("dev1").base, "http://10.0.0.9:8790")
        self.assertEqual((self.root / "d.json").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(devlink.DeviceError):
            again.client("other")

    def test_pack_skips_tests_and_caches(self):
        for name in ("main.py", "tests/t.py", "__pycache__/c.pyc"):
            (self.root / name).parent.mkdir(exist_ok=True)
            (self.root / name).write_text("x")
        with tarfile.open(fileobj=io.BytesIO(devlink.pack(self.root))) as tar:
            self.assertEqual(sorted(tar.getnames()), ["app", "app/main.py"])

    def test_pull_refuses_names_that_leave_the_target(self):
        client = unittest.mock.Mock()
        client.call.return_value = {"dir": ["../x"]}
        with self.assertRaises(devlink.DeviceError):
            devlink.pull(client, "p", self.root)
