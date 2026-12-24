# Nuggies display emulator

Test display changes on a Mac without the Pi.

```bash
./emulator/run.sh
```

| Page     | URL                                    |
| -------- | -------------------------------------- |
| Emulator | http://127.0.0.1:8090                  |
| Website  | http://127.0.0.1:8080 (next free port) |
| API      | http://127.0.0.1:8000/api              |

Ctrl-C stops everything. Logs: `docker exec nuggies-emulator tail -f /var/log/nuggies/display.log`.

## How it works

- `docker/Dockerfile`: Debian arm64 plus the Raspberry Pi OS apt repo, the
  same apt, pip and Node packages `setup.sh` installs, and the real
  `rgbmatrix` built from source. `--suite bookworm` matches an older Pi.
- The repo is mounted at `/app`, so edits on the Mac apply on the next
  display restart. `website/node_modules` lives in a Docker volume.
- `shim/` is first on `PYTHONPATH` in the container only. It shadows
  `rgbmatrix` (frames go to the hub over UDP) and `RPi.GPIO` (pins come from
  the hub). No file under `api/` or `display/` is changed.
- `hub/server.py` streams frames, button presses and the power LED to the
  page over a WebSocket.
- `docker/bin/` stubs `systemctl`, `reboot`, `poweroff`, `nmcli`,
  `hostnamectl`, `timedatectl`, `vcgencmd` and network `git` calls. `docker/setup.sh`
  replaces `setup.sh` inside the container. Stub calls show in the page's
  event list.

## Controls

| Button   | Tap            | Hold                         |
| -------- | -------------- | ---------------------------- |
| Button 1 | next mode      | 2 s: next item               |
| Button 2 | prev mode      | 2 s: prev item               |
| Both     | -              | 10 s: factory reset          |
| Power    | display on/off | 5 s: shutdown, 10 s: restart |

After a shutdown, press Power to boot again. Factory reset rewrites
`api/settings.json` in your checkout, as on the device.

## Force data

The **Force data** box under the panel lets you fake what the display gets
from the API, for example a hockey score.

1. Switch to the mode (say Sports, NHL) and wait for it to draw once.
2. Type or pick a path, e.g. `/sports/nhl/scoreboard` or
   `/api/sports/nhl/game/401146077`, and press Load. The last real answer
   loads (fetched from the API if the display has not asked for it yet).
3. Edit it. Scoreboards get a table (teams, scores, state, period, clock).
   League leaders (`/sports/leaders?sport=nfl`) get one table per board:
   title, then rank, name, team and value, with **↑ first**, copy and remove
   per board and **+ row** up to 4. Anything else is edited as JSON.
   Leaders show only when they are on for that league in Sports Settings. To
   see a board right away, also force that league's scoreboard to
   `{"games": []}`: with no games the boards are all the display shows.
4. Press **Force**. The display restarts and draws your data.
5. **Release** (or **Release all**) goes back to real data.

Forced data is frozen: the clock and score do not move until you change them.
Game detail panels (goals, stats) come from `/sports/<league>/game/<id>`,
which you can force the same way. Only the display sees forced data; the
website still shows the real API. It lasts until the emulator stops.

How: `shim/sitecustomize.py` runs in each display process. It saves every
API answer to `/run/nuggies-emu/seen/` and returns the forced copy from
`/run/nuggies-emu/overrides.json` when there is one.

## Not emulated

WiFi and the captive portal, real systemd units, `git pull` updates, panel
brightness and flicker, and GPIO timing. Those only work on the Pi.
