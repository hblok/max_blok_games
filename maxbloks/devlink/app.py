# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Main loop: status screen, input, and handing the display to a game."""

import io
import os
import socket
import threading
import time

import pygame

from maxbloks.devlink import (api, compat_sdl, constants, hook_server, info,
                              jobs, pairing, screen, server)


class App:

    def __init__(self, root, port=constants.HTTP_PORT, hook_port=constants.HOOK_PORT):
        self.hook = hook_server.HookServer(hook_port)
        self.jobs = jobs.JobRunner(root, self.hook.port)
        self.api = api.Api(root, self.jobs, self.hook)
        self.pairing = pairing.Pairing()
        self.server = server.create(self.api, self.pairing, socket.gethostname(), port)
        self.status = None
        self.running = True
        self._menu_since = None
        self._draw_lock = threading.Lock()
        self.api.own_screenshot = self.screenshot

    def run(self):
        """Returns True when devlink was updated and should restart."""
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        clock = pygame.time.Clock()
        try:
            while self.running and not self.api.restart_requested:
                self.step()
                clock.tick(constants.FPS)
            time.sleep(0.5)  # let the reply to the update go out
        finally:
            self.jobs.stop()
            self.server.shutdown()
            self.server.server_close()
            self.hook.close()
            pygame.quit()
        return self.api.restart_requested

    def step(self, now=None):
        if self.jobs.running:
            self.release_display()  # kmsdrm and mali allow one owner only
            return
        if self.status is None:
            self.open_display()
        self.handle_events(time.monotonic() if now is None else now)
        with self._draw_lock:
            self.status.draw(f"{info.local_ip()}:{self.server.server_address[1]}",
                             self.pairing.code, self.pairing.paired, self._job_text(),
                             self.api.exec_enabled, self.jobs.log.tail(10))
            pygame.display.flip()

    def open_display(self):
        surface = self._set_mode()
        pygame.joystick.init()
        for index in range(pygame.joystick.get_count()):
            pygame.joystick.Joystick(index).init()
        pygame.mouse.set_visible(False)
        self.status = screen.StatusScreen(surface)

    def _set_mode(self):
        """compat_sdl finds the driver once. Running it again after a game segfaults."""
        if not self.api.display:
            surface, details = compat_sdl.init_display(
                fullscreen=True, vsync=True, size=constants.SCREEN_SIZE)
            self.api.display = {"driver": details["driver"], "size": list(details["size"])}
            return surface
        os.environ["SDL_VIDEODRIVER"] = self.api.display["driver"]
        pygame.display.init()
        return pygame.display.set_mode(constants.SCREEN_SIZE,
                                       pygame.FULLSCREEN | getattr(pygame, "SCALED", 0))

    def release_display(self):
        if self.status is None:
            return
        with self._draw_lock:
            self.status = None
            self._menu_since = None
            pygame.joystick.quit()
            pygame.display.quit()

    def handle_events(self, now):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.JOYBUTTONDOWN:
                self._button(event.button, now)
            elif event.type == pygame.JOYBUTTONUP:
                if event.button == constants.BUTTONS["MENU"]:
                    self._menu_since = None
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_e:
                    self.api.exec_enabled = not self.api.exec_enabled
        if self._menu_since is not None and now - self._menu_since >= constants.QUIT_HOLD_SECONDS:
            self.running = False

    def screenshot(self):
        with self._draw_lock:
            if self.status is None:
                raise api.ApiError("no screen", 503)
            buffer = io.BytesIO()
            pygame.image.save(self.status.surface, buffer, "shot.png")
            return buffer.getvalue()

    def _button(self, button, now):
        if button == constants.BUTTONS["MENU"]:
            self._menu_since = now
        elif button == constants.BUTTONS["Y"]:
            self.api.exec_enabled = not self.api.exec_enabled

    def _job_text(self):
        if self.jobs.app is None:
            return "idle"
        return f"{self.jobs.app} ended ({self.jobs.exit_code})"
