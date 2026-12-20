# Shared helpers for the emulator entrypoint and stubs.
EMU_STATE=${NUGGIES_EMU_STATE:-/run/nuggies-emu}
EMU_LOG=/var/log/nuggies/emulator-stubs.log

# Show a line in the emulator page's event list.
emu_event() {
    local text=${1//\"/\'}
    printf '{"t":"event","text":"%s"}' "$text" >/dev/udp/127.0.0.1/${NUGGIES_EMU_HUB_PORT:-7701} 2>/dev/null || true
    echo "$(date '+%F %T') $text" >>"$EMU_LOG" 2>/dev/null || true
}

# Stop the API (and so the display) the way a reboot would. Detached and a
# little late, so the caller gets its exit code before it is killed.
emu_stop_api() {
    (sleep 0.5; pkill -TERM -f 'uvicorn main:app') >/dev/null 2>&1 &
}
