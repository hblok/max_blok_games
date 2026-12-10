# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import pathlib
import tempfile
import unittest
from unittest import mock

from maxbloks.devlink import api


class TestApi(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name).resolve()
        (self.root / "data" / "g").mkdir(parents=True)
        (self.root / "data" / "g" / "save").write_text("s")
        (self.root / "secret").write_text("no")
        (self.root / "x.log").write_text("log")
        self.hook = mock.Mock()
        self.hook.request.return_value = {"queued": 1, "id": 1}
        self.subject = api.Api(self.root, mock.Mock(running=False), self.hook,
                               tmp_dir=self.root)

    def test_files_stay_inside_the_allowed_dirs(self):
        self.assertEqual(self.subject.file("g"), {"dir": ["save"]})
        self.assertEqual(self.subject.file("g/save").read_text(), "s")
        self.assertEqual(self.subject.file(str(self.root / "x.log")).name, "x.log")
        for path in ("../secret", str(self.root / "secret"), "/etc/passwd"):
            with self.assertRaises(api.ApiError):
                self.subject.file(path)

    def test_input_resolves_button_names(self):
        self.subject.input([{"button": "r1"}])
        sent = self.hook.request.call_args[0][0]
        self.assertEqual(sent["steps"], [{"button": 5}])
        with self.assertRaises(api.ApiError):
            self.subject.input([{"button": "Z"}])

    def test_exec_is_off_by_default(self):
        with self.assertRaises(api.ApiError) as caught:
            self.subject.execute(["true"])
        self.assertEqual(caught.exception.status, 403)
        self.subject.exec_enabled = True
        self.assertEqual(self.subject.execute(["echo", "hi"])["output"], "hi\n")

    def test_run_needs_an_installed_app(self):
        for app in ("missing", "devlink"):
            with self.assertRaises(api.ApiError):
                self.subject.run({"app": app})
