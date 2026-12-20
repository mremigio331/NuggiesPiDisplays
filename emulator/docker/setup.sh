#!/bin/bash
# Emulator stub, mounted over /app/setup.sh inside the container only. The real
# setup.sh installs packages, writes sudoers and pulls code; none of that
# belongs in the emulator. Mirrors its log sentinels so the website's update
# view finishes, then applies a reboot or API restart like the real one.
source /app/emulator/docker/lib.sh
emu_event "setup.sh $* (stubbed)"
echo "[emulator] setup.sh $* skipped: nothing is installed or pulled in the emulator"
echo "=== NUGGIES UPDATE COMPLETE ==="
rm -f /var/log/nuggies/update.lock
case " $* " in
    *" --reboot "*) exec reboot ;;
    *" --update"*) emu_stop_api ;;
esac
exit 0
