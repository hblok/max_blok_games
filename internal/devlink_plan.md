# devlink: a direct link between the handhelds and the dev container (plan)

Date: 2026-12-10. New app: `maxbloks/devlink/`. Status: M1-M4 code on branch `devlink`, tested on desktop only. M0, M5 and the first release wait for a device.

## 1. Goal

Speed up the device loop. Today it goes: build → release → install through the launcher → play → describe the problem in words. With devlink, the dev container (Claude) can do these directly:

- push code to a device and install it,
- start, stop and restart a game,
- read its log live and take screenshots,
- inject button presses,
- collect bug reports and saved state,
- read device facts (screen, buttons, Python, pygame, disk).

The user only starts devlink on the device once per session, and gets told when something needs a look or a play.

First customer: the Dune II handheld port (`/repos/dune/maxbloks/dune2`, plan in `/repos/dune/plans/maxbloks_dune2_handheld_plan.md`). The app is generic, so any maxbloks game works.

## 2. Network facts (measured 2026-12-10)

- The container runs on docker's default bridge (172.17.0.2, gateway 172.17.0.1), and `start_claude.sh` publishes no ports, so **devices cannot connect into the container.**
- The container *can* open connections outward through the host's NAT, so it can reach LAN addresses if the host routes them. This is not yet tested against a device; it is the first check of M0.
- Multicast or broadcast from the LAN does not reach the container. Device discovery is therefore: the device shows its IP and a pairing code on screen, or the container scans a /24 for the devlink port.

**Design that follows:** the device runs the server and the container is the client. If M0 shows the container cannot reach the LAN, the fallback is a published port: one `-p 8791:8791` line in `start_claude.sh`, with devices connecting to the host's LAN IP and the roles reversed. The user would have to restart the container for that.

## 3. Parts

```
device                                            container
┌───────────────────────────────────┐            ┌─────────────────────────────┐
│ devlink app (pygame, gamepad UI)  │   HTTP     │ tools/devlink.py (CLI,      │
│  ├ status screen: IP, code, job   │◀───────────│  stdlib only)               │
│  ├ HTTP server thread (stdlib)    │  LAN :8790 │  devices.json (name→ip,code)│
│  ├ job runner: install / run game │            └─────────────────────────────┘
│  └ hook socket (127.0.0.1:8792) ◀─┼── game process with common/devhook.py
└───────────────────────────────────┘     (screenshot, input, log, state)
```

1. **`maxbloks/devlink/`**, the device app, written to the maxbloks conventions (`maxbloks/CLAUDE.md`):
   - a pygame status screen showing the IP, the pairing code, the connection state, the current job and the last 10 log lines;
   - an HTTP server on a stdlib `http.server.ThreadingHTTPServer` thread;
   - a job runner that launches games as subprocesses.

   It is installed once through the normal launcher, like every other game: a wheel release plus a `docs/games.json` entry. After that, it updates itself over the link.
2. **`maxbloks/common/devhook.py`**, a small opt-in module the games import. It does nothing unless the env var `DEVLINK_HOOK` is set, which only happens when devlink launched the game. A game adds two calls: `devhook.attach(screen)` after display init and `devhook.pump()` once per frame. It connects to the agent's local hook port and serves:
   - `screenshot`: `pygame.image.save` of the display surface to PNG bytes;
   - `input`: posts synthetic `JOYBUTTONDOWN`/`UP`, `JOYHATMOTION` and `KEYDOWN`/`UP` events with `pygame.event.post`, so the game's own input code handles them unchanged;
   - `state`: calls an optional game callback (`devhook.on_state(fn)`) that returns JSON, for example the Dune port's state digest.

   Stdout and stderr are captured by the agent and need no hook.
3. **`tools/devlink.py`**, the container CLI: stdlib `urllib`, no dependencies, one subcommand per endpoint (§5). A device is given by name or IP; the names live in `~/.config/devlink/devices.json`, which is outside any repo because it holds the codes.

## 4. Display hand-over

Under kmsdrm or mali, only one process can hold the screen. When devlink starts a game, it calls `pygame.display.quit()`, runs the game as a subprocess and keeps its HTTP thread alive, then re-initialises its status screen when the game exits. If a game hangs, `devlink stop` sends SIGTERM and then, after 3 s, SIGKILL to the process group, and the agent takes the screen back. The Menu button (13) held for 2 s in the devlink screen quits devlink itself.

## 5. HTTP API (JSON; `X-Devlink-Code` header on every call except `/ping`)

| Method and path | What | CLI |
|---|---|---|
| `GET /ping` | name, devlink version (no auth, used by scan) | `devlink scan 192.168.1.0/24` |
| `GET /info` | model (`/proc/device-tree/model`), hostname, `anbernic.is_anbernic_device()`, SDL driver + display size (from the status screen's `compat_sdl` info), Python + pygame versions, free disk, joystick name/axes/buttons/hats, installed apps + versions | `devlink info dev1` |
| `PUT /apps/<name>` | body: tar.gz of a `maxbloks/<name>/` tree (+ optional data dir); unpacked into a staging dir, sha256 checked, then swapped in atomically (rename), the previous version kept as `<name>.prev` | `devlink push dev1 dune2 [--data /repos/dune/dune2]` |
| `POST /apps/<name>/rollback` | swap `.prev` back | `devlink rollback dev1 dune2` |
| `POST /run` | `{app, args, env}` → starts `python3 -m maxbloks.<app>.main`, with `DEVLINK_HOOK` set; one game at a time | `devlink run dev1 dune2 -- --mission SCENH001.INI` |
| `POST /stop` | stops the running game | `devlink stop dev1` |
| `GET /log?since=<n>` | the stdout + stderr lines since line n, with a short wait for new lines | `devlink log dev1 [-f]` |
| `GET /screenshot` | PNG: the game's screen through the hook, or devlink's own screen when no game runs | `devlink shot dev1 -o /tmp/claude-…/shot.png` |
| `POST /input` | `[{button: "A", hold_ms: 80}, {hat: [1,0], hold_ms: 400}, {key: "a"}, {wait_ms: 200}]`; names are resolved through the device's button table | `devlink press dev1 A,wait:200,R1` |
| `GET /state` | the game's `on_state` JSON | `devlink state dev1` |
| `GET /files?path=` | read one file under the app's data / reports dirs (bug reports, saves, the `/tmp/<game>.log` files of other games) | `devlink pull dev1 dune2/reports` |
| `POST /exec` | `{argv}` with a timeout; **off by default**, switched on per session in the devlink screen (needed for one-off checks such as `pip list` or `dmesg`) | `devlink exec dev1 -- uname -a` |

For `devlink push --run`: push, then run, then follow the log, in one command. This is the everyday loop.

## 6. Security (LAN, but it can install and run code)

- Pairing code: 6 random digits, new each time devlink starts, shown on the device screen. The user says it once (`devlink pair dev1 192.168.1.57 483920`). The server compares it with `hmac.compare_digest` and answers wrong codes with a 1-second delay.
- No TLS: this is a home LAN, and the code is short-lived. The reason is written in CLAUDE.md. Add TLS only if devlink is ever used off the home network.
- `/exec` is off until it is switched on in the device UI. App names are checked against `^[a-z0-9_]+$`. Unpacking refuses absolute paths, `..`, links pointing outside the tree and devices (`tarfile` `filter="data"` where Python ≥ 3.12, otherwise the same checks by hand).
- The server listens only while devlink is running. Nothing autostarts.
- Bandit must stay clean (`bandit.yaml`). Any `subprocess` call gets a `# nosec` with a reason, and none uses `shell=True`.
- Private data: Dune II game files are pushed from the private dune repo to the device over the LAN only. devlink never uploads anywhere else.

## 7. Where things go on the device

The install root is the same directory the launcher installs games into. M0 finds out where that is with `devlink info` / `exec` on each device. Each pushed app goes in `<root>/maxbloks/<name>/`; data goes in `<root>/data/<name>/` and is passed as an env var (for example `DUNE2_DATA`). Logs and reports go in `<root>/devlink/runs/<app>-<stamp>/`, keeping the last 20 runs.

## 8. Milestones

| # | Content | Gate | Size |
|---|---|---|---|
| **M0** | Connectivity spike: a 40-line stdlib HTTP `/ping` + `/info` script copied to the device by hand once; the container curls it | the container reaches the device over the LAN (or the fallback in §2 is chosen); the install root and button table are recorded in `devlink/CLAUDE.md` | S |
| **M1** | Device app skeleton: status screen (IP, code, state), server thread, `/ping`, `/info`, pairing; CLI `scan`, `pair`, `info`; unit tests (server handlers against a fake request, code check); README/CLAUDE.md/game.json/version.json/Devlink.sh, BUILD + tests/BUILD | installed via the launcher (first release) on one device; `devlink info` works from the container | M |
| **M2** | Install + run: `PUT /apps` (staging, checks, atomic swap, rollback), `/run`, `/stop`, `/log`, display hand-over; CLI `push`, `run`, `stop`, `log -f`, `push --run`; self-update (`devlink push dev1 devlink` then restart itself) | starfighter pushed from the repo, launched, its log followed, stopped, all from the container; the display comes back to devlink | M |
| **M3** | Hook: `common/devhook.py`, `/screenshot`, `/input`, `/state`; wire the hook into one existing game (starfighter) | `devlink shot` gives a PNG of the running game; `devlink press` moves the ship; tests for the hook's message parsing | M |
| **M4** | Files + exec + polish: `/files`, `/exec` (with the on-device toggle), run history, reconnect after the device's IP changes (`scan` updates devices.json) | a Dune bug report pulled from the device; `exec` refused while the toggle is off | S |
| **M5** | Second device + docs | the same commands work on the second device type (TrimUI or R46H); `devlink/CLAUDE.md` holds the per-device notes | S |

M0–M2 are enough to start the Dune port's M0 (the device spike) without manual downloads. M3 makes the remote screenshot and play-test loop possible.

## 9. Conventions and rules

- maxbloks style (module imports, pathlib, classes < 400 lines, unittest, one test file per module, a BUILD target for each, `tools/missing.sh` clean, bandit clean, GPL-3.0-or-later headers). Use stdlib only on both sides, plus pygame on the device.
- Work happens on a branch (`devlink`), per this repo's CLAUDE.md. A release (tag + wheel) is needed for the first install through the launcher, and is **only done when the user says go**.
- Small modules: `server.py` (handlers), `jobs.py` (subprocess + log ring), `installer.py` (tar checks + swap), `screen.py` (status UI), `pairing.py`, `hook_server.py`, `main.py`, `constants.py`; on the container side, `tools/devlink.py` (+ `tools/test_devlink.py`).

## 10. Questions for the user (defaults in brackets)

**Decided 2026-12-10: the user took all four defaults** (H700 first; try the outbound route in M0; `/exec` exists, off by default; name `devlink`). The user gave the go on 2026-12-10.

1. Which devices first, and does each one have Wi-Fi with an SSH-free stock OS? [the Anbernic H700 first]
2. Does the host firewall or docker setup allow the container to open connections to the LAN, or would you rather publish a port (§2)? [try the outbound route in M0 first]
3. Should `/exec` exist at all? [yes, off by default, switched on on the device per session]
4. App name: `devlink`? [devlink]
