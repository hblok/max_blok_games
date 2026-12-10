# devlink

A LAN link between a handheld and the development machine: push a game, run it,
read its log, take screenshots, press buttons, pull files.

## On the device

Start devlink. It shows its address and a 6 digit pairing code (new on every start).
Y switches `exec` on or off. Hold MENU for 2 seconds to quit.

## On the development machine

```bash
tools/devlink.py scan 192.168.1.0/24
tools/devlink.py pair dev1 192.168.1.57 483920
tools/devlink.py info dev1
tools/devlink.py push dev1 starfighter --run       # push, run, follow the log
tools/devlink.py shot dev1 -o shot.png
tools/devlink.py press dev1 A,wait:200,up:500,R1
tools/devlink.py stop dev1
tools/devlink.py log dev1 -f
tools/devlink.py state dev1
tools/devlink.py pull dev1 starfighter -o /tmp/starfighter
tools/devlink.py push dev1 dune2 --src /repos/dune/maxbloks/dune2 --data /repos/dune/dune2
tools/devlink.py push dev1 devlink                 # update devlink itself, it restarts
tools/devlink.py rollback dev1 starfighter
tools/devlink.py exec dev1 -- uname -a             # only while exec is ON
```

Arguments for the game go after `--`: `run dev1 dune2 -- --mission SCENH001.INI`.

## First install, before there is a release

Build the wheel and unpack it where the device keeps its apps:

```bash
bazel build --define=devlink-version=0.0.1 //maxbloks/devlink:wheel
```
