# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Unpack pushed apps: check, stage, swap. The previous version is kept."""

import hashlib
import pathlib
import re
import shutil
import tarfile

NAME_RE = re.compile(r"^[a-z0-9_]+$")


class InstallError(Exception):
    pass


def check_name(name):
    if not NAME_RE.match(name or ""):
        raise InstallError(f"bad app name: {name!r}")


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class Installer:
    """Layout: <root>/maxbloks/<name>/ and <root>/data/<name>/."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.apps_dir = self.root / "maxbloks"
        self.data_dir = self.root / "data"
        self.staging = self.root / "devlink" / "staging"

    def install(self, name, archive, sha256):
        """The archive holds app/... and optionally data/..."""
        check_name(name)
        if sha256_of(archive) != sha256:
            raise InstallError("sha256 mismatch")
        shutil.rmtree(self.staging, ignore_errors=True)
        self.staging.mkdir(parents=True)
        self._unpack(archive)
        installed = []
        for part, parent in (("app", self.apps_dir), ("data", self.data_dir)):
            if (self.staging / part).is_dir():
                self._swap_in(self.staging / part, parent / name)
                installed.append(part)
        shutil.rmtree(self.staging, ignore_errors=True)
        if not installed:
            raise InstallError("archive has neither app/ nor data/")
        return installed

    def rollback(self, name):
        check_name(name)
        current = self.apps_dir / name
        previous = self.apps_dir / f"{name}.prev"
        if not previous.is_dir():
            raise InstallError(f"no previous version of {name}")
        swap = self.apps_dir / f"{name}.swap"
        if current.exists():
            current.rename(swap)
        previous.rename(current)
        if swap.exists():
            swap.rename(previous)

    def apps(self):
        if not self.apps_dir.is_dir():
            return []
        return sorted(p.name for p in self.apps_dir.iterdir()
                      if p.is_dir() and NAME_RE.match(p.name))

    def _unpack(self, archive):
        """Only plain files and directories below the staging dir."""
        with tarfile.open(archive) as tar:
            for member in tar:
                path = pathlib.PurePosixPath(member.name)
                if path.is_absolute() or ".." in path.parts:
                    raise InstallError(f"unsafe path: {member.name}")
                target = self.staging.joinpath(*path.parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as source, target.open("wb") as sink:
                        shutil.copyfileobj(source, sink)
                    target.chmod(0o755 if member.mode & 0o100 else 0o644)
                else:
                    raise InstallError(f"links and devices refused: {member.name}")

    def _swap_in(self, staged, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        previous = target.parent / f"{target.name}.prev"
        if target.exists():
            shutil.rmtree(previous, ignore_errors=True)
            target.rename(previous)
        staged.rename(target)
