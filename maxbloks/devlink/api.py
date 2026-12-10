# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""What each HTTP call does, without the HTTP."""

import base64
import pathlib
import subprocess  # nosec B404 - /exec, off unless switched on at the device

from maxbloks.devlink import constants, info, installer


class ApiError(Exception):

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Api:

    def __init__(self, root, jobs, hook, tmp_dir="/tmp"):  # nosec B108 - game logs live there
        self.root = pathlib.Path(root).resolve()
        self.tmp_dir = pathlib.Path(tmp_dir).resolve()
        self.jobs = jobs
        self.hook = hook
        self.installer = installer.Installer(self.root)
        self.exec_enabled = False
        self.restart_requested = False
        self.display = {}
        self.own_screenshot = None

    def info(self):
        facts = info.collect(self.root, self.installer.apps(), self.display)
        facts["running"] = self.jobs.app if self.jobs.running else None
        facts["exec"] = self.exec_enabled
        return facts

    def install(self, name, archive, sha256):
        if self.jobs.running and self.jobs.app == name:
            self.jobs.stop()
        parts = self.installer.install(name, archive, sha256)
        self.restart_requested = name == "devlink" and "app" in parts
        return {"installed": parts, "restart": self.restart_requested}

    def rollback(self, name):
        self.installer.rollback(name)
        self.restart_requested = name == "devlink"
        return {"rolled_back": name}

    def run(self, request):
        app = request.get("app", "")
        installer.check_name(app)
        if app == "devlink" or not (self.installer.apps_dir / app / "main.py").is_file():
            raise ApiError(f"not a runnable app: {app}", 404)
        self.jobs.start(app, request.get("args", []), request.get("env"))
        return {"running": app}

    def stop(self):
        return {"stopped": self.jobs.stop()}

    def log(self, since, wait=10.0):
        lines, following = self.jobs.log.since(since, wait if self.jobs.running else 0)
        return {"lines": lines, "next": following, "running": self.jobs.running,
                "exit_code": self.jobs.exit_code}

    def screenshot(self):
        """PNG bytes of the game, or of the devlink screen when none runs."""
        if not self.jobs.running:
            if self.own_screenshot is None:
                raise ApiError("no screen", 503)
            return self.own_screenshot()
        reply = self._ask({"cmd": "screenshot"})
        return base64.b64decode(reply["png"])

    def input(self, steps):
        resolved = [self._resolve(step) for step in steps]
        return self._ask({"cmd": "input", "steps": resolved})

    def state(self):
        return self._ask({"cmd": "state"})

    def execute(self, argv, timeout=30):
        if not self.exec_enabled:
            raise ApiError("exec is off; switch it on at the device (Y)", 403)
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ApiError("argv must be a list of strings")
        try:
            done = subprocess.run(  # nosec B603 - opt-in on the device, no shell
                argv, cwd=self.root, capture_output=True, check=False,
                timeout=min(float(timeout), constants.MAX_EXEC_SECONDS))
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ApiError(str(error)) from error
        output = (done.stdout + done.stderr)[-constants.MAX_EXEC_OUTPUT:]
        return {"code": done.returncode, "output": output.decode("utf-8", "replace")}

    def file(self, path):
        """A directory gives {"dir": [names]}, a file gives its path."""
        target = self._find(path)
        if target.is_dir():
            return {"dir": sorted(p.name + ("/" if p.is_dir() else "")
                                  for p in target.iterdir())}
        return target

    def _find(self, path):
        bases = [self.root / "data", self.root / "maxbloks",
                 self.root / "devlink" / "runs"]
        for base in bases:
            target = (base / path).resolve()
            if target.is_relative_to(base) and target.exists():
                return target
        target = pathlib.Path(path).resolve()
        if target.parent == self.tmp_dir and target.suffix == ".log" and target.is_file():
            return target
        raise ApiError(f"not found or not allowed: {path}", 404)

    def _resolve(self, step):
        """Button names become this device's indices."""
        if "button" not in step or isinstance(step["button"], int):
            return step
        name = str(step["button"]).upper()
        if name not in constants.BUTTONS:
            raise ApiError(f"unknown button: {name}")
        return dict(step, button=constants.BUTTONS[name])

    def _ask(self, message):
        reply = self.hook.request(message)
        if "error" in reply:
            raise ApiError(reply["error"], 409)
        reply.pop("id", None)
        return reply
