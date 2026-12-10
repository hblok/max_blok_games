# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run one game at a time as a subprocess and keep its output."""

import collections
import os
import pathlib
import signal
import subprocess  # nosec B404 - starting games is the purpose of devlink
import sys
import threading
import time

from maxbloks.devlink import constants, installer


class LogRing:
    """The last lines of output, addressed by an ever-growing line number."""

    def __init__(self, size=constants.LOG_LINES):
        self._lines = collections.deque(maxlen=size)
        self.next = 0
        self._changed = threading.Condition()

    def append(self, line):
        with self._changed:
            self._lines.append(line)
            self.next += 1
            self._changed.notify_all()

    def since(self, number, wait=0.0):
        with self._changed:
            if number >= self.next and wait:
                self._changed.wait(wait)
            first = self.next - len(self._lines)
            return list(self._lines)[max(0, number - first):], self.next

    def tail(self, count):
        with self._changed:
            return list(self._lines)[-count:]


class JobRunner:

    def __init__(self, root, hook_port=constants.HOOK_PORT):
        self.root = pathlib.Path(root)
        self.runs_dir = self.root / "devlink" / "runs"
        self.hook_port = hook_port
        self.log = LogRing()
        self.app = None
        self.exit_code = None
        self._process = None
        self._reader = None
        self._lock = threading.Lock()

    @property
    def running(self):
        return self._process is not None and self._process.poll() is None

    def start(self, app, args=(), env=None):
        installer.check_name(app)
        with self._lock:
            if self.running:
                raise installer.InstallError(f"{self.app} is already running")
            run_dir = self._new_run_dir(app)
            command = [sys.executable, "-u", "-m", f"maxbloks.{app}.main",
                       *[str(a) for a in args]]
            # nosec: argv list, no shell, and the module name is checked above
            self._process = subprocess.Popen(  # nosec B603
                command, cwd=self.root, env=self._environment(app, env),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                start_new_session=True)
            self.app = app
            self.exit_code = None
            self.log.append(f"--- start {app} {' '.join(map(str, args))}".rstrip())
            self._reader = threading.Thread(
                target=self._read, args=(self._process, run_dir / "log.txt"), daemon=True)
            self._reader.start()

    def stop(self):
        process = self._process
        if process is None or process.poll() is not None:
            return False
        self._signal(process, signal.SIGTERM)
        try:
            process.wait(constants.STOP_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            self._signal(process, signal.SIGKILL)
            process.wait()
        self.wait()
        return True

    def wait(self, timeout=5):
        if self._reader is not None:
            self._reader.join(timeout)

    def _signal(self, process, number):
        try:
            os.killpg(process.pid, number)
        except ProcessLookupError:
            pass

    def _environment(self, app, extra):
        env = dict(os.environ)
        env.update({str(k): str(v) for k, v in (extra or {}).items()})
        paths = [str(self.root), env.get("PYTHONPATH", "")]
        env["PYTHONPATH"] = os.pathsep.join(p for p in paths if p)
        env["DEVLINK_HOOK"] = str(self.hook_port)
        data = self.root / "data" / app
        if data.is_dir():
            env.setdefault(f"{app.upper()}_DATA", str(data))
        return env

    def _new_run_dir(self, app):
        run_dir = self.runs_dir / f"{app}-{time.strftime('%Y%m%d-%H%M%S')}"
        run_dir.mkdir(parents=True, exist_ok=True)
        runs = sorted(self.runs_dir.iterdir(), key=lambda p: p.stat().st_mtime)
        for old in runs[:-constants.RUNS_KEPT]:
            for item in old.iterdir():
                item.unlink()
            old.rmdir()
        return run_dir

    def _read(self, process, log_path):
        with log_path.open("w", encoding="utf-8") as sink:
            for raw in process.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\n")
                sink.write(line + "\n")
                sink.flush()
                self.log.append(line)
        self.exit_code = process.wait()
        self.log.append(f"--- exit {self.exit_code}")
