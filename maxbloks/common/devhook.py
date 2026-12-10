# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Opt-in game side of devlink. Does nothing unless DEVLINK_HOOK=<port> is set."""

import base64
import io
import json
import os
import select
import socket
import time

import pygame


class LineChannel:
    """JSON messages, one per line, over a socket."""

    def __init__(self, sock):
        self.sock = sock
        self._buffer = b""

    def send(self, message):
        self.sock.sendall(json.dumps(message).encode() + b"\n")

    def receive(self, timeout=0.0):
        """Next message, or None if none arrived in time. Raises OSError when closed."""
        deadline = time.monotonic() + timeout
        while b"\n" not in self._buffer:
            wait = max(0.0, deadline - time.monotonic())
            if not select.select([self.sock], [], [], wait)[0]:
                return None
            data = self.sock.recv(65536)
            if not data:
                raise ConnectionError("closed")
            self._buffer += data
        line, self._buffer = self._buffer.split(b"\n", 1)
        return json.loads(line)


class Hook:
    """Serves screenshot, input and state requests from the devlink app."""

    def __init__(self, channel=None):
        self.channel = channel
        self.surface = None
        self.state_callback = None
        self.buttons = set()
        self.keys = set()
        self.hat = (0, 0)
        self._steps = []
        self._release = None
        self._resume_at = 0.0

    def pump(self, now=None):
        self._run_input(time.monotonic() if now is None else now)
        if self.channel is None:
            return
        try:
            request = self.channel.receive()
            if request is not None:
                reply = self.handle(request)
                reply["id"] = request.get("id")
                self.channel.send(reply)
        except (OSError, ValueError):
            self.channel = None

    def handle(self, request):
        try:
            command = request.get("cmd")
            if command == "screenshot":
                return {"png": self._screenshot()}
            if command == "input":
                self._steps.extend(request["steps"])
                return {"queued": len(request["steps"])}
            if command == "state":
                if self.state_callback is None:
                    return {"error": "game has no state callback"}
                return {"state": self.state_callback()}
            return {"error": f"unknown command {command}"}
        except Exception as error:  # a hook problem must never crash the game
            return {"error": str(error)}

    def _screenshot(self):
        buffer = io.BytesIO()
        pygame.image.save(self.surface, buffer, "shot.png")
        return base64.b64encode(buffer.getvalue()).decode()

    def _run_input(self, now):
        """One input step at a time: press, hold, release, next."""
        if now < self._resume_at:
            return
        if self._release is not None:
            self._release()
            self._release = None
            return
        if not self._steps:
            return
        step = self._steps.pop(0)
        hold = step.get("hold_ms", 80)
        if "button" in step:
            self._press_button(step["button"])
        elif "hat" in step:
            self._press_hat(tuple(step["hat"]))
        elif "key" in step:
            self._press_key(pygame.key.key_code(step["key"]))
        else:
            hold = step.get("wait_ms", 0)
        self._resume_at = now + hold / 1000.0

    def _post(self, event_type, **fields):
        pygame.event.post(pygame.event.Event(event_type, **fields))

    def _press_button(self, button):
        self.buttons.add(button)
        self._post(pygame.JOYBUTTONDOWN, button=button, joy=0, instance_id=0)

        def release():
            self.buttons.discard(button)
            self._post(pygame.JOYBUTTONUP, button=button, joy=0, instance_id=0)
        self._release = release

    def _press_hat(self, value):
        self.hat = value
        self._post(pygame.JOYHATMOTION, hat=0, value=value, joy=0, instance_id=0)

        def release():
            self.hat = (0, 0)
            self._post(pygame.JOYHATMOTION, hat=0, value=(0, 0), joy=0, instance_id=0)
        self._release = release

    def _press_key(self, key):
        self.keys.add(key)
        self._post(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0)

        def release():
            self.keys.discard(key)
            self._post(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0)
        self._release = release


_hook = Hook()


def attach(surface):
    """Call once after the display is set up."""
    _hook.surface = surface
    port = os.environ.get("DEVLINK_HOOK")
    if not port or _hook.channel is not None:
        return
    try:
        sock = socket.create_connection(("127.0.0.1", int(port)), timeout=2)
        _hook.channel = LineChannel(sock)
    except (OSError, ValueError) as error:
        print(f"[devhook] no devlink: {error}")


def pump():
    """Call once per frame."""
    _hook.pump()


def on_state(callback):
    _hook.state_callback = callback


# Polling games do not see posted events, so they ask these as well.
def button_held(button):
    return button in _hook.buttons


def key_held(key):
    return key in _hook.keys


def hat():
    return _hook.hat
