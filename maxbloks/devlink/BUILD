# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

load("//tools:py_package_wheel.bzl", "py_package_wheel")

py_library(
    name = "devlink",
    srcs = glob(["*.py"]),
    data = ["Devlink.png", "Devlink.sh", "game.json", "version.json"],
    deps = [
        "@games_pip_deps//pygame_ce",
    ],
    visibility = [":__subpackages__"],
)

py_package_wheel(
    name = "devlink",
    deps = [":devlink"],
)
