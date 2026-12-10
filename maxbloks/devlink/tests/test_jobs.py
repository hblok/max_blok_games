# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import pathlib
import tempfile
import time
import unittest

from maxbloks.devlink import installer, jobs


class TestJobs(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        game = self.root / "maxbloks" / "g"
        game.mkdir(parents=True)
        (game / "main.py").write_text(
            "import os, sys, time\nprint(sys.argv[1], os.environ['DEVLINK_HOOK'])\n"
            "time.sleep(float(sys.argv[2]))\n")
        self.subject = jobs.JobRunner(self.root, hook_port=1234)
        self.addCleanup(self.subject.stop)

    def test_run_to_end(self):
        self.subject.start("g", ["hi", "0"])
        self.subject.wait()
        self.assertEqual(self.subject.exit_code, 0)
        self.assertIn("hi 1234", self.subject.log.since(0)[0])
        self.assertEqual(len(list(self.subject.runs_dir.glob("g-*/log.txt"))), 1)

    def test_one_at_a_time_and_stop(self):
        self.subject.start("g", ["hi", "30"])
        with self.assertRaises(installer.InstallError):
            self.subject.start("g", ["hi", "0"])
        started = time.monotonic()
        self.assertTrue(self.subject.stop())
        self.assertLess(time.monotonic() - started, 10)
        self.assertFalse(self.subject.running)
        self.assertFalse(self.subject.stop())

    def test_log_ring(self):
        ring = jobs.LogRing(size=2)
        for line in "abc":
            ring.append(line)
        self.assertEqual(ring.since(0), (["b", "c"], 3))
        self.assertEqual(ring.since(2), (["c"], 3))
        self.assertEqual(ring.since(3, wait=0.01), ([], 3))
