# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import os
import pathlib
import sys

import pygame

from maxbloks.devlink import app


def main():
    root = pathlib.Path(__file__).resolve().parents[2]  # the dir holding maxbloks/
    pygame.init()
    if app.App(root).run():
        os.chdir(root)
        os.execv(sys.executable, [sys.executable, "-m", "maxbloks.devlink.main"])  # nosec B606


if __name__ == "__main__":
    main()
