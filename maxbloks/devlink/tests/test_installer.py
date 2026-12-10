# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import io
import pathlib
import tarfile
import tempfile
import unittest

from maxbloks.devlink import installer


class TestInstaller(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.subject = installer.Installer(self.root)

    def archive(self, name, content=b"x", kind=tarfile.REGTYPE):
        path = self.root / "a.tar.gz"
        with tarfile.open(path, "w:gz") as tar:
            member = tarfile.TarInfo(name)
            member.type = kind
            member.linkname = "/etc/passwd"
            member.size = len(content) if kind == tarfile.REGTYPE else 0
            tar.addfile(member, io.BytesIO(content))
        return path, installer.sha256_of(path)

    def main_py(self):
        return (self.root / "maxbloks" / "g" / "main.py").read_bytes()

    def test_install_update_rollback(self):
        self.subject.install("g", *self.archive("app/main.py", b"one"))
        self.subject.install("g", *self.archive("app/main.py", b"two"))
        self.assertEqual(self.main_py(), b"two")
        self.subject.rollback("g")
        self.assertEqual(self.main_py(), b"one")
        self.assertEqual(self.subject.apps(), ["g"])

    def test_refusals(self):
        bad = [self.archive("../evil"), self.archive("/evil"),
               self.archive("app/link", kind=tarfile.SYMTYPE),
               self.archive("other/file")]
        for name in ("../evil", "/evil", "link", "other"):
            with self.subTest(name=name):
                path, digest = self.archive(
                    {"link": "app/link", "other": "other/f"}.get(name, name),
                    kind=tarfile.SYMTYPE if name == "link" else tarfile.REGTYPE)
                with self.assertRaises(installer.InstallError):
                    self.subject.install("g", path, digest)
        self.assertEqual(len(bad), 4)

    def test_bad_hash_and_name(self):
        path, _ = self.archive("app/main.py")
        with self.assertRaises(installer.InstallError):
            self.subject.install("g", path, "0" * 64)
        for name in ("..", "A", "a/b", ""):
            with self.assertRaises(installer.InstallError):
                installer.check_name(name)
        with self.assertRaises(installer.InstallError):
            self.subject.rollback("g")
