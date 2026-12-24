#!/bin/bash
# Emulator "boot": stands in for the Pi's systemd units and @reboot crons.
# Starts the hub and the website once, then loops the API like a Pi that
# reboots: the reboot/poweroff stubs stop the API, this loop brings it back
# (after a Power press, for poweroff).
set -u
cd /app
source /app/emulator/docker/lib.sh

LOG=/var/log/nuggies
mkdir -p "$EMU_STATE" "$LOG"
rm -f "$EMU_STATE"/halted "$EMU_STATE"/rebooting

shutdown_all() {
    pkill -TERM -f 'uvicorn main:app' 2>/dev/null
    pkill -KILL -f 'display/.*/main\.py' 2>/dev/null
    screen -S nuggies-web -X quit >/dev/null 2>&1
    exit 0
}
trap shutdown_all TERM INT

# --- one-time prep (what setup.sh does on a Pi) -----------------------------
# Time zone: start in the Mac's zone through /etc/localtime, the way a Pi
# keeps it, and drop TZ so the System page's time zone setting takes effect.
if [[ -n "${NUGGIES_EMU_TZ:-}" && -f "/usr/share/zoneinfo/$NUGGIES_EMU_TZ" ]]; then
    ln -sf "/usr/share/zoneinfo/$NUGGIES_EMU_TZ" /etc/localtime
    echo "$NUGGIES_EMU_TZ" > /etc/timezone
fi
unset TZ
mkdir -p display/fonts
for font in 4x6.bdf 5x8.bdf 6x10.bdf; do
    [[ -f display/fonts/$font ]] || cp "/var/tmp/rpi-rgb-led-matrix/fonts/$font" display/fonts/
done
if [[ ! -f dev_config.json ]]; then
    echo '{"dev_mode": true}' > dev_config.json
    echo "[emulator] created dev_config.json (dev_mode true)"
fi

# Website deps live in a named volume; refresh it when package-lock changes.
if ! (cd website && sha256sum -c node_modules/.emulator-lock >/dev/null 2>&1); then
    echo "[emulator] website/package-lock.json changed, running npm ci"
    (cd website && npm ci --no-audit --no-fund && sha256sum package-lock.json > node_modules/.emulator-lock)
fi

# --- long-lived services ------------------------------------------------------
( while true; do python3 emulator/hub/server.py; sleep 1; done ) >>"$LOG/hub.log" 2>&1 &

# Same screen session name as setup.sh dev mode, so the API's
# restart-website endpoint works unchanged.
screen -dmS nuggies-web bash -c "cd /app/website && npm start -- --host 0.0.0.0 >>$LOG/website.log 2>&1"

# --- boot loop ------------------------------------------------------------------
boot=0
while true; do
    while [[ -e "$EMU_STATE/halted" ]]; do sleep 0.2; done
    rm -f "$EMU_STATE/rebooting"
    boot=$((boot + 1))
    # The container has a network: treat WiFi as joined, as the WiFi setup
    # service would after a factory reset.
    rm -f .force_portal .factory_wifi_reset
    touch .wifi_configured
    echo "[emulator] boot #$boot"
    [[ $boot -gt 1 ]] && emu_event "Booted (#$boot)"

    python3 scripts/boot_led.py >>"$LOG/boot_led.log" 2>&1 &
    (cd api && exec bash run_api.sh) >>"$LOG/api-console.log" 2>&1 &
    api=$!
    while kill -0 "$api" 2>/dev/null; do wait "$api"; done

    pkill -KILL -f 'display/.*/main\.py' 2>/dev/null
    pkill -f 'scripts/boot_led\.py' 2>/dev/null
    [[ -e "$EMU_STATE/halted" ]] && emu_event "Halted (press Power to boot)"
    sleep 1
done
