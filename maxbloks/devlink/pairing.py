# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

import hmac
import secrets
import threading
import time


class Pairing:
    """A 6 digit code, new on every start."""

    def __init__(self, code=None, delay=1.0):
        self.code = code or f"{secrets.randbelow(10**6):06d}"
        self.delay = delay
        self.paired = False
        self._penalty = threading.Lock()

    def check(self, code):
        if hmac.compare_digest(str(code or "").encode(), self.code.encode()):
            self.paired = True
            return True
        with self._penalty:  # wrong guesses queue up, so parallel guessing is no faster
            time.sleep(self.delay)
        return False
