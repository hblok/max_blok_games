# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Agent side of the hook: the running game connects here."""

import socket
import threading
import time

from maxbloks.devlink import devhook


class HookServer:

    def __init__(self, port):
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", port))
        self._listener.listen(1)
        self.port = self._listener.getsockname()[1]
        self._channel = None
        self._request_id = 0
        self._lock = threading.Lock()
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                connection, _ = self._listener.accept()
            except OSError:
                return
            self._channel = devhook.LineChannel(connection)

    def request(self, message, timeout=5.0):
        """Send a command to the game; return its reply or {"error": ...}."""
        with self._lock:
            channel = self._channel
            if channel is None:
                return {"error": "no game hook connected"}
            self._request_id += 1
            try:
                channel.send(dict(message, id=self._request_id))
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    reply = channel.receive(deadline - time.monotonic())
                    if reply and reply.get("id") == self._request_id:
                        return reply
                return {"error": "game did not answer"}
            except (OSError, ValueError):
                self._channel = None
                return {"error": "game hook disconnected"}

    def close(self):
        self._listener.close()
