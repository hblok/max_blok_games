# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Device facts."""

import json
import pathlib
import platform
import shutil
import socket

import pygame

from maxbloks.devlink import anbernic, constants


def local_ip():
    """The address used towards the LAN. A UDP connect sends no packet."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("10.255.255.255", 1))
            return sock.getsockname()[0]
        except OSError:
            return "no network"


def model():
    try:
        text = pathlib.Path("/proc/device-tree/model").read_text(errors="ignore")
        return text.strip("\x00\n ")
    except OSError:
        return platform.machine()


def joysticks():
    if not pygame.joystick.get_init():
        return []
    found = []
    for index in range(pygame.joystick.get_count()):
        pad = pygame.joystick.Joystick(index)
        found.append({"name": pad.get_name(), "axes": pad.get_numaxes(),
                      "buttons": pad.get_numbuttons(), "hats": pad.get_numhats()})
    return found


def collect(root, apps, display):
    return {
        "name": socket.gethostname(),
        "devlink": constants.VERSION,
        "model": model(),
        "anbernic": anbernic.is_anbernic_device(),
        "display": display,
        "python": platform.python_version(),
        "pygame": pygame.version.ver,
        "root": str(root),
        "disk_free_mb": shutil.disk_usage(root).free // (1 << 20),
        "joysticks": joysticks(),
        "buttons": constants.BUTTONS,
        "apps": {name: version(root, name) for name in apps},
    }


def version(root, app):
    path = pathlib.Path(root) / "maxbloks" / app / "version.json"
    try:
        return json.loads(path.read_text())["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
