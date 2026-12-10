#!/usr/bin/env python3
# Copyright (C) 2026 H. Blok
# SPDX-License-Identifier: GPL-3.0-or-later

"""Container side of devlink: drive a handheld over the LAN. Stdlib only."""

import argparse
import concurrent.futures
import hashlib
import io
import ipaddress
import json
import pathlib
import sys
import tarfile
import urllib.error
import urllib.parse
import urllib.request

PORT = 8790
REPO = pathlib.Path(__file__).resolve().parent.parent
DEVICES = pathlib.Path.home() / ".config" / "devlink" / "devices.json"


class DeviceError(Exception):
    pass


class Devices:
    """name -> {host, code}. Kept outside any repo because it holds the codes."""

    def __init__(self, path=DEVICES):
        self.path = pathlib.Path(path)
        try:
            self.entries = json.loads(self.path.read_text())
        except FileNotFoundError:
            self.entries = {}

    def set(self, name, host, code, hostname):
        self.entries[name] = {"host": host, "code": code, "hostname": hostname}
        self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(mode=0o600)
        self.path.write_text(json.dumps(self.entries, indent=2) + "\n")

    def moved(self, hostname, host):
        """A known device showed up at a new address."""
        for entry in self.entries.values():
            if entry.get("hostname") == hostname and entry["host"] != host:
                entry["host"] = host
                self.save()

    def client(self, name):
        entry = self.entries.get(name)
        if entry is None:
            raise DeviceError(f"unknown device {name}; use: devlink pair {name} <ip> <code>")
        return Client(entry["host"], entry["code"])


class Client:

    def __init__(self, host, code="", timeout=30):
        self.base = f"http://{host if ':' in host else f'{host}:{PORT}'}"
        self.code = code
        self.timeout = timeout

    def call(self, method, path, data=None, headers=None):
        """Return parsed JSON, or bytes for other content."""
        if data is not None and not isinstance(data, bytes):
            data = json.dumps(data).encode()
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("X-Devlink-Code", self.code)
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            # nosec: the URL is always http://<device>
            with urllib.request.urlopen(request, timeout=self.timeout) as reply:  # nosec B310
                body = reply.read()
                if reply.headers.get_content_type() == "application/json":
                    return json.loads(body)
                return body
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")
            raise DeviceError(f"{error.code}: {text}") from error
        except (urllib.error.URLError, OSError) as error:
            raise DeviceError(f"cannot reach {self.base}: {error}") from error


def scan(network, timeout=1.0):
    def probe(address):
        try:
            return str(address), Client(str(address), timeout=timeout).call("GET", "/ping")
        except (DeviceError, ValueError):
            return str(address), None

    hosts = ipaddress.ip_network(network, strict=False).hosts()
    with concurrent.futures.ThreadPoolExecutor(64) as pool:
        return [(a, r) for a, r in pool.map(probe, hosts)
                if isinstance(r, dict) and "devlink" in r]


def source_dir(name, src=None):
    for candidate in ([pathlib.Path(src)] if src else
                      [pathlib.Path.cwd() / "maxbloks" / name, REPO / "maxbloks" / name]):
        if candidate.is_dir():
            return candidate
    raise DeviceError(f"no source directory for {name}")


def pack(app_dir=None, data_dir=None):
    """tar.gz with app/ and data/; symlinks are followed."""
    def keep(member):
        parts = pathlib.PurePosixPath(member.name).parts
        return None if {"__pycache__", "tests"} & set(parts) else member

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", dereference=True) as tar:
        if app_dir:
            tar.add(app_dir, arcname="app", filter=keep)
        if data_dir:
            tar.add(data_dir, arcname="data")
    return buffer.getvalue()


def parse_presses(text):
    """"A,wait:200,R1:500,up,key:a" -> input steps."""
    hats = {"up": [0, 1], "down": [0, -1], "left": [-1, 0], "right": [1, 0]}
    steps = []
    for item in text.split(","):
        name, _, value = item.strip().partition(":")
        if name == "wait":
            steps.append({"wait_ms": int(value)})
            continue
        if name == "key":
            key, _, value = value.partition(":")
            step = {"key": key}
        elif name.lower() in hats:
            step = {"hat": hats[name.lower()]}
        else:
            step = {"button": name.upper()}
        if value:
            step["hold_ms"] = int(value)
        steps.append(step)
    return steps


def follow(client):
    since = 0
    while True:
        reply = client.call("GET", f"/log?since={since}")
        for line in reply["lines"]:
            print(line, flush=True)
        since = reply["next"]
        if not reply["running"] and not reply["lines"]:
            return


def pull(client, path, target):
    reply = client.call("GET", "/files?" + urllib.parse.urlencode({"path": path}))
    if isinstance(reply, dict) and "dir" in reply:
        for name in reply["dir"]:
            leaf = name.rstrip("/")
            if leaf in ("", ".", "..") or "/" in leaf:
                raise DeviceError(f"unsafe name from device: {name!r}")
            pull(client, f"{path.rstrip('/')}/{leaf}", target / leaf)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    # a .json file arrives parsed
    target.write_bytes(reply if isinstance(reply, bytes) else json.dumps(reply).encode())
    print(target)


def show(value):
    print(json.dumps(value, indent=2))


def cmd_scan(args, devices):
    for address, reply in scan(args.network):
        devices.moved(reply["name"], address)
        print(address, reply["name"], reply["devlink"])


def cmd_pair(args, devices):
    facts = Client(args.host, args.code).call("GET", "/info")
    devices.set(args.device, args.host, args.code, facts["name"])
    print(f"paired {args.device}: {facts['model']}")


def cmd_push(args, devices):
    client = devices.client(args.device)
    app = None if args.data_only else source_dir(args.app, args.src)
    body = pack(app, args.data)
    client.timeout = 600
    show(client.call("PUT", f"/apps/{args.app}", body,
                     {"X-Devlink-Sha256": hashlib.sha256(body).hexdigest()}))
    if args.run:
        client.call("POST", "/run", {"app": args.app, "args": args.args})
        follow(client)


def cmd_run(args, devices):
    show(devices.client(args.device).call("POST", "/run",
                                          {"app": args.app, "args": args.args}))


def cmd_log(args, devices):
    client = devices.client(args.device)
    if args.follow:
        follow(client)
    else:
        print("\n".join(client.call("GET", "/log?since=0")["lines"]))


def cmd_shot(args, devices):
    png = devices.client(args.device).call("GET", "/screenshot")
    pathlib.Path(args.output).write_bytes(png)
    print(args.output)


def cmd_pull(args, devices):
    target = pathlib.Path(args.output or pathlib.PurePosixPath(args.path).name)
    pull(devices.client(args.device), args.path, target)


def cmd_exec(args, devices):
    reply = devices.client(args.device).call("POST", "/exec", {"argv": args.args})
    print(reply["output"], end="")
    return reply["code"]


def build_parser():
    parser = argparse.ArgumentParser(prog="devlink", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, *arguments):
        sub = commands.add_parser(name)
        sub.set_defaults(function=function)
        for flags, options in arguments:
            sub.add_argument(*flags, **options)
        return sub

    def arg(*flags, **options):
        return flags, options

    device = arg("device")
    app = arg("app")

    def simple(method, path):
        return lambda a, d: show(d.client(a.device).call(method, path))

    add("scan", cmd_scan, arg("network", help="e.g. 192.168.1.0/24"))
    add("pair", cmd_pair, device, arg("host"), arg("code"))
    add("info", simple("GET", "/info"), device)
    add("push", cmd_push, device, app, arg("--src"), arg("--data"),
        arg("--data-only", action="store_true"), arg("--run", action="store_true"))
    add("rollback", lambda a, d: show(d.client(a.device).call(
        "POST", f"/apps/{a.app}/rollback", {})), device, app)
    add("run", cmd_run, device, app)
    add("stop", simple("POST", "/stop"), device)
    add("log", cmd_log, device, arg("-f", "--follow", action="store_true"))
    add("shot", cmd_shot, device, arg("-o", "--output", default="shot.png"))
    add("press", lambda a, d: show(d.client(a.device).call(
        "POST", "/input", parse_presses(a.steps))), device, arg("steps"))
    add("state", simple("GET", "/state"), device)
    add("pull", cmd_pull, device, arg("path"), arg("-o", "--output"))
    add("exec", cmd_exec, device)
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    rest = []
    if "--" in argv:  # everything after -- goes to the game or command
        cut = argv.index("--")
        argv, rest = argv[:cut], argv[cut + 1:]
    args = build_parser().parse_args(argv)
    args.args = rest
    try:
        return args.function(args, Devices()) or 0
    except (DeviceError, OSError) as error:
        print(f"devlink: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
