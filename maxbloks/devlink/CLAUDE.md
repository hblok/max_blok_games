# devlink

Plan: `internal/devlink_plan.md`. Usage: `README.md`. Container CLI: `tools/devlink.py`.

## Files
- `main.py` / `app.py`: main loop, status screen input, display hand-over
- `server.py`: HTTP and pairing check; `api.py`: what each call does
- `jobs.py`: game subprocess and log ring; `installer.py`: checked unpack and swap
- `hook_server.py`: agent side of the hook; `devhook.py` (symlink to common): game side
- `screen.py`, `info.py`, `pairing.py`, `constants.py`

## Hooking a game
Symlink `../common/devhook.py` into the game, call `devhook.attach(screen)` after display
init and `devhook.pump()` once per frame. A game that polls held input must also ask
`devhook.button_held / key_held / hat`: posted events do not change SDL's polled state.
`devhook.on_state(fn)` serves `devlink state`.

## Invariants
- No TLS: home LAN only, the code is new on every start. Add TLS before using it elsewhere.
- `/exec` stays off until switched on at the device. No `shell=True`.
- The installer accepts plain files and directories only.
- `compat_sdl.init_display` runs once; reopening through it after a game segfaulted on
  desktop (pygame 2.6.1), so `app._set_mode` reopens with the driver found the first time.
- The install root is the directory holding `maxbloks/` (taken from `main.py`'s path).

## Devices (fill in at M0 / M5 from `devlink info`)
Button indices in `constants.BUTTONS` are tankbattle's and not yet confirmed on a device.
No device has been connected yet.
