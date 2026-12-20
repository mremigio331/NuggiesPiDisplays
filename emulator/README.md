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
  `hostnamectl`, `vcgencmd` and network `git` calls. `docker/setup.sh`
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

## Not emulated

WiFi and the captive portal, real systemd units, `git pull` updates, panel
brightness and flicker, and GPIO timing. Those only work on the Pi.
