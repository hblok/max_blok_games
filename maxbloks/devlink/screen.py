# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""The status screen."""

import pygame

from maxbloks.devlink import constants

BACKGROUND = (12, 16, 28)
TEXT = (225, 230, 240)
DIM = (130, 140, 165)
ACCENT = (0, 220, 200)
WARN = (255, 170, 60)


class StatusScreen:

    def __init__(self, surface):
        pygame.font.init()
        self.surface = surface
        self._big = pygame.font.Font(None, 56)
        self._font = pygame.font.Font(None, 28)
        self._small = pygame.font.Font(None, 20)

    def draw(self, address, code, paired, job, exec_enabled, lines):
        self.surface.fill(BACKGROUND)
        self._text(self._big, "devlink", ACCENT, 20, 16)
        self._text(self._font, f"address  {address}", TEXT, 20, 70)
        self._text(self._big, f"code  {code[:3]} {code[3:]}", TEXT, 20, 100)
        self._text(self._font, "paired" if paired else "waiting for the container",
                   ACCENT if paired else DIM, 20, 148)
        self._text(self._font, f"job  {job}", TEXT, 20, 176)
        self._text(self._font, f"exec  {'ON' if exec_enabled else 'off'}",
                   WARN if exec_enabled else DIM, 20, 204)
        for row, line in enumerate(lines[-10:]):
            self._text(self._small, line[:90], DIM, 20, 240 + row * 20)
        self._text(self._small, "Y: exec on/off    hold MENU 2 s: quit", DIM, 20, 456)

    def _text(self, font, text, color, x, y):
        self.surface.blit(font.render(text.replace("\x00", ""), True, color), (x, y))
