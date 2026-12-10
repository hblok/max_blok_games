# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

HTTP_PORT = 8790
HOOK_PORT = 8792
VERSION = "0.0.1"

SCREEN_SIZE = (640, 480)
FPS = 20

# tankbattle's indices; confirm per device (see CLAUDE.md).
BUTTONS = {
    "A": 0, "B": 1, "X": 2, "Y": 3, "L1": 4, "R1": 5, "L2": 6, "R2": 7,
    "SELECT": 8, "START": 9, "MENU": 13,
}
QUIT_HOLD_SECONDS = 2.0
STOP_GRACE_SECONDS = 3.0

LOG_LINES = 5000
RUNS_KEPT = 20
MAX_UPLOAD = 512 * 1024 * 1024
MAX_EXEC_SECONDS = 60
MAX_EXEC_OUTPUT = 200_000
