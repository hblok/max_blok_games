# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""HTTP layer over api.Api."""

import http.server
import io
import json
import pathlib
import shutil
import tempfile
import urllib.parse

from maxbloks.devlink import api, constants, installer


class Handler(http.server.BaseHTTPRequestHandler):
    """self.server carries .api and .pairing."""

    timeout = 60

    def do_GET(self):
        self._handle(self._get)

    def do_POST(self):
        self._handle(self._post)

    def do_PUT(self):
        self._handle(self._put)

    def log_message(self, format, *args):  # keep the console for game output
        pass

    def _handle(self, method):
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        try:
            if url.path == "/ping" and self.command == "GET":
                self._json({"name": self.server.name, "devlink": constants.VERSION})
            elif not self.server.pairing.check(self.headers.get("X-Devlink-Code")):
                self._json({"error": "wrong pairing code"}, 401)
            else:
                method(url.path, query)
        except api.ApiError as error:
            self._json({"error": str(error)}, error.status)
        except (installer.InstallError, ValueError, KeyError, TypeError) as error:
            self._json({"error": str(error)}, 400)
        except OSError as error:
            self._json({"error": str(error)}, 500)

    def _get(self, path, query):
        calls = self.server.api
        if path == "/info":
            self._json(calls.info())
        elif path == "/log":
            self._json(calls.log(int(query.get("since", 0))))
        elif path == "/screenshot":
            self._bytes(calls.screenshot(), "image/png")
        elif path == "/state":
            self._json(calls.state())
        elif path == "/files":
            found = calls.file(query["path"])
            if isinstance(found, dict):
                self._json(found)
            else:
                self._bytes(found.read_bytes(), "application/octet-stream")
        else:
            self._json({"error": "unknown path"}, 404)

    def _post(self, path, query):
        calls = self.server.api
        body = json.loads(self.rfile.read(self._length()) or b"{}")
        parts = path.strip("/").split("/")
        if path == "/run":
            self._json(calls.run(body))
        elif path == "/stop":
            self._json(calls.stop())
        elif path == "/input":
            self._json(calls.input(body))
        elif path == "/exec":
            self._json(calls.execute(body.get("argv"), body.get("timeout", 30)))
        elif len(parts) == 3 and parts[0] == "apps" and parts[2] == "rollback":
            self._json(calls.rollback(parts[1]))
        else:
            self._json({"error": "unknown path"}, 404)

    def _put(self, path, query):
        parts = path.strip("/").split("/")
        if len(parts) != 2 or parts[0] != "apps":
            self._json({"error": "unknown path"}, 404)
            return
        with tempfile.TemporaryDirectory(dir=self.server.api.root) as folder:
            archive = pathlib.Path(folder) / "upload.tar.gz"
            self._receive(archive, self._length())
            self._json(self.server.api.install(
                parts[1], archive, self.headers.get("X-Devlink-Sha256", "")))

    def _length(self):
        length = int(self.headers.get("Content-Length", 0))
        if not 0 <= length <= constants.MAX_UPLOAD:
            raise api.ApiError("body too large", 413)
        return length

    def _receive(self, path, length):
        with path.open("wb") as sink:
            while length:
                block = self.rfile.read(min(length, 1 << 20))
                if not block:
                    raise api.ApiError("upload cut off")
                sink.write(block)
                length -= len(block)

    def _json(self, value, status=200):
        self._bytes(json.dumps(value).encode(), "application/json", status)

    def _bytes(self, data, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        shutil.copyfileobj(io.BytesIO(data), self.wfile)


def create(calls, pairing, name, port=constants.HTTP_PORT, host="0.0.0.0"):  # nosec B104
    """Listens on the LAN on purpose; every call but /ping needs the code."""
    server = http.server.ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.api = calls
    server.pairing = pairing
    server.name = name
    return server
