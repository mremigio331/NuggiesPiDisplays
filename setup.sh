#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Re-exec as root if not already — ensures all internal sudo calls succeed
# without password prompts (important when triggered from the API or --update).
if [[ $EUID -ne 0 ]]; then
    exec sudo bash "$0" "$@"
fi

USER="${SUDO_USER:-$(whoami)}"
# Kept for run_update, which re-runs the freshly pulled setup.sh with the same flags.
_ORIG_ARGS=("$@")
# On disk, not /tmp: /tmp is a small RAM disk on newer Pi OS (~200 MB on a
# 512 MB Pi) and the clone + pip build of rgbmatrix overflowed it.
RGBMATRIX_REPO="/var/tmp/rpi-rgb-led-matrix"

MODE=""
SUBCOMMAND=""
FORCE_REBOOT=""
# Which components an update touches. Default (plain --update) = all of them.
# A scoped flag (--update-api etc.) narrows this to one; repeated flags union.
# FORCE=1 (--force) bypasses the skip-if-unchanged checks for a full reinstall.
COMPONENTS=""
FORCE=""
_add_component() { case " $COMPONENTS " in *" $1 "*) ;; *) COMPONENTS="${COMPONENTS:+$COMPONENTS }$1" ;; esac; }
# --branch NAME: install/update from the origin/NAME branch instead of the beta/prod
# stage tag. For testing a branch on a device before it is merged. It is NEVER
# remembered: a later plain --update (or the update button) returns the device to
# its stage tag. A branch carries no CI-built website/dist/, so the bundle is built
# on the device (a test-device step; do not use --branch on a field device).
BRANCH=""
while [[ $# -gt 0 ]]; do
  arg="$1"; shift
  case "$arg" in
    --branch)
      BRANCH="${1:-}"
      if [[ -z "$BRANCH" || "$BRANCH" == -* ]]; then
        echo "!!! --branch needs a branch name, e.g. --branch my-feature" >&2; exit 1
      fi
      shift ;;
    --branch=*) BRANCH="${arg#--branch=}" ;;
    --dev)   MODE="dev"  ;;
    --prod)  MODE="prod" ;;
    --update)          SUBCOMMAND="update" ;;
    --update-api)      SUBCOMMAND="update"; _add_component api ;;
    --update-display)  SUBCOMMAND="update"; _add_component display ;;
    --update-website)  SUBCOMMAND="update"; _add_component website ;;
    --update-system)   SUBCOMMAND="update"; _add_component system ;;
    --force)   FORCE="1" ;;
    --reboot)  FORCE_REBOOT="1" ;;
  esac
done
if [[ -n "$BRANCH" && ! "$BRANCH" =~ ^[A-Za-z0-9._][A-Za-z0-9._/-]*$ ]]; then
  echo "!!! Invalid branch name: $BRANCH" >&2; exit 1
fi
# No scoped component named -> update everything (the classic --update behaviour).
[[ "$SUBCOMMAND" == "update" && -z "$COMPONENTS" ]] && COMPONENTS="website api display system"

if [[ -z "$MODE" && -z "$SUBCOMMAND" ]]; then
  echo "Usage: bash setup.sh --dev | --prod | --update [--force]"
  echo "       bash setup.sh --update-api | --update-display | --update-website | --update-system [--force]"
  echo ""
  echo "  --dev              Full install: screen sessions (API + webpack dev server)"
  echo "  --prod             Full install: systemd service (API serves built React app)"
  echo "  --update           Pull latest, update every component that changed, reapply config"
  echo "  --update-api       Pull latest, update only the API (pip) if it changed"
  echo "  --update-display   Pull latest, update only the display (pip) if it changed"
  echo "  --update-website   Pull latest, refresh only the website bundle if it changed"
  echo "  --update-system    Pull latest, reapply only system config (sudoers/hardware)"
  echo "  --branch NAME      With --dev/--prod/--update: use origin/NAME instead of the stage tag (testing only; builds the website on the device; not remembered)"
  echo "  --force            With any update: skip the 'did it change?' checks and reinstall anyway"
  exit 1
fi

cd "$SCRIPT_DIR"

# ---------------------------------------------------------------------------
# System packages
# ---------------------------------------------------------------------------
install_system_packages() {
    echo "--- Installing system packages..."
    sudo apt update && sudo apt upgrade -y
    # Remove full dnsmasq if installed — it binds 0.0.0.0:53 and blocks NM's hotspot dnsmasq.
    # Only dnsmasq-base (binary only, no service) is needed for NM to run its own instance.
    sudo apt remove -y dnsmasq 2>/dev/null || true
    sudo apt install -y \
        python3-pip python3-pil python3-dev \
        python3-protobuf python3-pandas python3-requests \
        avahi-daemon git curl screen iptables \
        dnsmasq-base network-manager
    echo "System packages installed."
}

# ---------------------------------------------------------------------------
# Avahi / mDNS — make the Pi's <hostname>.local reachable and keep it reachable
# from phones. Phones aggressively sleep their mDNS resolver to save battery, so
# a .local lookup that works from a laptop silently times out from a phone that
# has not asked recently. We cannot change the phone, so we make the Pi's
# responder as resilient as possible:
#   * pin the advertised host-name to the system hostname (no "hostname-2"
#     rename collisions after a reboot or a duplicate-name blip),
#   * advertise on BOTH IPv4 and IPv6 (iOS prefers IPv6 mDNS and will fail the
#     lookup if only IPv4 is published).
# This is the single most effective server-side fix for "works everywhere but
# the phone" — the rest of that problem is router AP-isolation / band-splitting,
# which lives on the user's router, not here.
#
# Deliberately NOT changed: avahi's default rate-limiting is left in place (it
# only throttles replies, never the Pi's own traffic, and the default burst is
# already ample for a phone waking up), and the reflector stays OFF — it only
# matters on a multi-interface host, and these Pis have a single wlan0.
# ---------------------------------------------------------------------------
setup_avahi() {
    echo "--- Configuring Avahi (mDNS / .local) for reliable phone reachability..."

    # Advertise under the real system hostname (what the user types as .local).
    local HOST
    HOST="$(hostname)"

    sudo tee /etc/avahi/avahi-daemon.conf > /dev/null <<AVAHI
# Managed by nuggies_pi_displays setup.sh — hardened for phone mDNS reachability.
[server]
host-name=$HOST
domain-name=local
use-ipv4=yes
use-ipv6=yes

[publish]
publish-addresses=yes
publish-hinfo=yes
publish-workstation=yes
publish-aaaa-on-ipv4=yes
publish-a-on-ipv6=yes

[rlimits]
AVAHI

    sudo chmod 644 /etc/avahi/avahi-daemon.conf

    # Make sure the service is enabled and pick up the new config now.
    sudo systemctl enable avahi-daemon 2>/dev/null || true
    sudo systemctl restart avahi-daemon 2>/dev/null || true
    echo "Avahi configured and restarted — ${HOST}.local advertised on IPv4+IPv6."
}

# ---------------------------------------------------------------------------
# Node.js 18
# ---------------------------------------------------------------------------
install_node() {
    echo "--- Checking Node.js..."
    if command -v node &>/dev/null && [[ "$(node -v)" == "v22."* ]]; then
        echo "Node.js 22 already installed."
        return
    fi
    echo "Installing Node.js 22..."
    sudo apt remove -y nodejs npm 2>/dev/null || true
    curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
    sudo apt install -y nodejs
    echo "Node.js 22 installed."
}

# ---------------------------------------------------------------------------
# Python packages
#
# --no-cache-dir on every install: a corrupt entry in root's pip cache (a
# cached wheel .metadata file that isn't valid UTF-8) aborts pip with a
# UnicodeDecodeError and stops the whole install. Skipping the cache costs a
# few re-downloads and also spares the SD card the writes.
# ---------------------------------------------------------------------------
install_python_packages() {
    echo "--- Installing Python packages (API)..."
    pip install -r requirements-api.txt --break-system-packages --ignore-installed --no-cache-dir

    echo "--- Installing Python packages (captive portal — root, for systemd service)..."
    pip install -r requirements-api.txt --break-system-packages --ignore-installed --no-cache-dir

    echo "--- Installing Python packages (display — root, for sudo python3)..."
    pip install -r requirements-display.txt --break-system-packages --ignore-installed --no-cache-dir
}

# ---------------------------------------------------------------------------
# rgbmatrix — clone + pip install as root
# ---------------------------------------------------------------------------
setup_rgbmatrix() {
    echo "--- Setting up rgbmatrix..."
    # Free the old RAM-disk copy left by earlier versions of this script.
    rm -rf /tmp/rpi-rgb-led-matrix
    # Re-clone if a past run left a partial checkout behind.
    if [ -d "$RGBMATRIX_REPO" ] && ! git -C "$RGBMATRIX_REPO" rev-parse HEAD >/dev/null 2>&1; then
        echo "rgbmatrix checkout is incomplete, re-cloning."
        rm -rf "$RGBMATRIX_REPO"
    fi
    if [ ! -d "$RGBMATRIX_REPO" ]; then
        git clone --depth 1 https://github.com/hzeller/rpi-rgb-led-matrix.git "$RGBMATRIX_REPO"
    else
        echo "rgbmatrix repo already cloned."
    fi
    # Build on disk too: pip unpacks cmake/ninja (~60 MB) into TMPDIR.
    local build_tmp="/var/tmp/nuggies-pip-build"
    mkdir -p "$build_tmp"
    # Small Pis (Zero 2 W, 512 MB) run out of memory building in parallel: the
    # kernel kills the compiler (exit 137). Build one job at a time and add a
    # temporary swap file for the build when RAM is under 1 GB.
    local mem_kb jobs swap_file=""
    mem_kb=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
    jobs=$(nproc 2>/dev/null || echo 1)
    if [ "${mem_kb:-0}" -lt 1048576 ]; then
        jobs=1
        swap_file=$(add_build_swap)
    fi
    echo "Building rgbmatrix with $jobs parallel job(s)."
    # Script already runs as root (re-exec above), so no sudo: sudo can drop TMPDIR.
    local rc=0
    TMPDIR="$build_tmp" CMAKE_BUILD_PARALLEL_LEVEL="$jobs" MAKEFLAGS="-j$jobs" \
        pip install "$RGBMATRIX_REPO" --break-system-packages --ignore-installed --no-cache-dir || rc=$?
    remove_build_swap "$swap_file"
    rm -rf "$build_tmp"
    if [ "$rc" -ne 0 ]; then
        echo "!!! rgbmatrix build failed (exit $rc)." >&2
        return "$rc"
    fi
    echo "rgbmatrix installed."
}

# Add a 1 GB swap file for the build if the Pi has less than 1 GB of swap and
# enough free disk. Prints the file path, or nothing if none was added.
add_build_swap() {
    local file="/var/tmp/nuggies-build.swap"
    local swap_kb free_kb
    swap_kb=$(awk '/^SwapTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
    [ "${swap_kb:-0}" -ge 1048576 ] && return 0
    free_kb=$(df -Pk /var/tmp 2>/dev/null | awk 'NR==2 {print $4}')
    if [ "${free_kb:-0}" -lt 3145728 ]; then
        echo "Not enough free disk for a build swap file, building without it." >&2
        return 0
    fi
    swapoff "$file" 2>/dev/null || true
    rm -f "$file"
    if fallocate -l 1G "$file" 2>/dev/null || dd if=/dev/zero of="$file" bs=1M count=1024 status=none; then
        chmod 600 "$file"
        if mkswap "$file" >/dev/null 2>&1 && swapon "$file" 2>/dev/null; then
            echo "Added a temporary 1 GB build swap file." >&2
            echo "$file"
            return 0
        fi
    fi
    rm -f "$file"
    echo "Could not add a build swap file, building without it." >&2
}

remove_build_swap() {
    local file="$1"
    [ -n "$file" ] || return 0
    swapoff "$file" 2>/dev/null || true
    rm -f "$file"
    echo "Removed the temporary build swap file."
}

# ---------------------------------------------------------------------------
# BDF fonts
# ---------------------------------------------------------------------------
copy_fonts() {
    echo "--- Copying BDF fonts..."
    mkdir -p display/fonts
    for font in 4x6.bdf 5x8.bdf 6x10.bdf; do
        if [ -f "$RGBMATRIX_REPO/fonts/$font" ]; then
            cp "$RGBMATRIX_REPO/fonts/$font" display/fonts/
            echo "  Copied $font"
        else
            echo "  Warning: $font not found in repo."
        fi
    done
    chmod 644 display/fonts/*.bdf 2>/dev/null || true
}

# ---------------------------------------------------------------------------
# Port forwarding — 80 → 8000 (API)
# ---------------------------------------------------------------------------
setup_port_forwarding() {
    echo "--- Setting up port forwarding (80 → 8000)..."
    sudo apt install -y iptables-persistent 2>/dev/null || true
    if ! sudo iptables -t nat -C PREROUTING -p tcp --dport 80 -j REDIRECT --to-port 8000 2>/dev/null; then
        sudo iptables -t nat -A PREROUTING -p tcp --dport 80 -j REDIRECT --to-port 8000
        echo "Port forwarding rule added."
    else
        echo "Port forwarding rule already exists."
    fi
    sudo netfilter-persistent save
    echo "iptables rules persisted."
}

# ---------------------------------------------------------------------------
# Sudoers — allow pi to run display scripts with sudo and no password prompt
# ---------------------------------------------------------------------------
setup_sudoers() {
    echo "--- Configuring sudoers for display scripts and system commands..."
    SUDOERS_FILE="/etc/sudoers.d/nuggies-display"
    PYTHON=$(command -v python3)
    BASH=$(command -v bash)
    REBOOT=$(command -v reboot 2>/dev/null || echo /usr/sbin/reboot)
    POWEROFF=$(command -v poweroff 2>/dev/null || echo /usr/sbin/poweroff)
    SYSTEMCTL=$(command -v systemctl 2>/dev/null || echo /usr/bin/systemctl)
    CHMOD=$(command -v chmod 2>/dev/null || echo /usr/bin/chmod)
    IPTABLES=$(command -v iptables 2>/dev/null || echo /usr/sbin/iptables)
    TIMEDATECTL=$(command -v timedatectl 2>/dev/null || echo /usr/bin/timedatectl)
    rm -f /tmp/nuggies-display-sudoers
    cat > /tmp/nuggies-display-sudoers <<EOF
# Display scripts
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/clock/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/flight/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/mta/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/sports/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/stocks/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/text/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/weather/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/baby/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/device/main.py
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/setup/main.py
# Rename the device from the System page. The script re-validates the name.
$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/wifi_setup/device_name.py --set *
# Set the device time zone from the System page. The API checks the name.
$USER ALL=(ALL) NOPASSWD: $TIMEDATECTL set-timezone *
# System commands called by the API.
# The trailing '' and '*' BOTH matter: a command listed with no argument spec
# only matches an invocation with ZERO arguments, but the API always calls
# "setup.sh --update" (and --dev/--prod). Without an argument wildcard, sudo
# refuses the argument-bearing form with "a password is required" and the
# detached update silently never runs. The '*' authorises the flag argument;
# the script path is fixed so this does not broaden the grant to other scripts.
$USER ALL=(ALL) NOPASSWD: $BASH $SCRIPT_DIR/setup.sh, $BASH $SCRIPT_DIR/setup.sh *
$USER ALL=(ALL) NOPASSWD: $REBOOT
$USER ALL=(ALL) NOPASSWD: $POWEROFF
$USER ALL=(ALL) NOPASSWD: $SYSTEMCTL restart nuggies-wifi-setup.service
$USER ALL=(ALL) NOPASSWD: $SYSTEMCTL restart nuggies-api.service
# Kill/sweep display processes (which run as root via sudo)
$USER ALL=(ALL) NOPASSWD: /bin/kill
$USER ALL=(ALL) NOPASSWD: /usr/bin/kill
$USER ALL=(ALL) NOPASSWD: /usr/bin/pkill
$USER ALL=(ALL) NOPASSWD: /usr/bin/pgrep
# Narrowly-scoped privileged actions the API issues.
# chmod is scoped to the single settings file factory reset repairs; a bare
# chmod grant would be equivalent to root (chmod on /etc/shadow, or on setup.sh).
# iptables is granted read-only: mutating forms (-A/-D/-I/-F) stay ungranted
# because every mutation in the WiFi flow already happens as root under systemd.
$USER ALL=(ALL) NOPASSWD: $CHMOD 666 $SCRIPT_DIR/api/settings.json
$USER ALL=(ALL) NOPASSWD: $IPTABLES -t nat -L PREROUTING -n
EOF
    install -m 0440 /tmp/nuggies-display-sudoers "$SUDOERS_FILE"
    rm -f /tmp/nuggies-display-sudoers
    echo "Sudoers entry written to $SUDOERS_FILE"
}

# ---------------------------------------------------------------------------
# Log directory
# ---------------------------------------------------------------------------
setup_logs() {
    echo "--- Creating log directory..."
    mkdir -p /var/log/nuggies
    # Display processes run as daemon user via sudo, API runs as pi —
    # make the directory writable by everyone who needs to log.
    chmod 777 /var/log/nuggies
    echo "Log directory ready at /var/log/nuggies"
}

# ---------------------------------------------------------------------------
# Frontend — npm install + point apiConfig at this Pi
# ---------------------------------------------------------------------------
install_frontend() {
    echo "--- Installing frontend packages..."
    cd "$SCRIPT_DIR/website"
    npm install
    cd "$SCRIPT_DIR"
    echo "Frontend installed."
}

# ---------------------------------------------------------------------------
# Frontend build — produce website/dist/ for the captive portal to serve
# ---------------------------------------------------------------------------
build_frontend() {
    echo "--- Building frontend..."
    cd "$SCRIPT_DIR/website"
    npm run build
    cd "$SCRIPT_DIR"
    echo "Frontend built to website/dist/"
}

# ---------------------------------------------------------------------------
# Frontend provisioning for a FRESH install — mode-aware.
#   dev  : install Node + npm deps + build locally (live reload, healthy disk)
#   prod : do NOT install Node or build. Check out the device's STAGE TAG
#          (beta/prod), which carries the CI-built website/dist/, and verify the
#          bundle. This keeps webpack's write-churn off prod SD cards.
# ---------------------------------------------------------------------------
# Fetch ONLY origin/$BRANCH and confirm it exists. Never touches the working tree.
fetch_branch_or_die() {
    if ! git -C "$SCRIPT_DIR" fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"; then
        echo "!!! Could not fetch branch '$BRANCH' from origin. Is it pushed? Nothing was changed." >&2
        exit 1
    fi
    if ! git -C "$SCRIPT_DIR" rev-parse -q --verify "refs/remotes/origin/$BRANCH^{commit}" >/dev/null 2>&1; then
        echo "!!! Branch 'origin/$BRANCH' does not exist. Nothing was changed." >&2
        exit 1
    fi
}

provision_frontend() {
    if [[ -n "$BRANCH" ]]; then
        # Test branch: check out origin/BRANCH, then build the website here (branches
        # have no CI-built bundle). Fails cleanly, before any reset, if it is missing.
        echo "--- Provisioning from branch '$BRANCH' (builds the website on this device)..."
        fetch_branch_or_die
        git -C "$SCRIPT_DIR" reset --hard "refs/remotes/origin/$BRANCH"
        restore_tree_ownership
        install_node
        install_frontend
        build_frontend
    elif [[ "$MODE" == "prod" ]]; then
        local stage; stage=$(read_update_stage)
        echo "--- Provisioning prebuilt website bundle (prod, stage: $stage — no on-device build)..."
        git -C "$SCRIPT_DIR" fetch origin --tags --force 2>&1
        if ! git -C "$SCRIPT_DIR" rev-parse -q --verify "refs/tags/$stage^{commit}" >/dev/null 2>&1; then
            echo "!!! Release tag '$stage' does not exist yet. Push to main once so CI" >&2
            echo "    publishes 'beta' (and approve 'prod' if stage=prod), then re-run --prod." >&2
            exit 1
        fi
        git -C "$SCRIPT_DIR" reset --hard "refs/tags/$stage"
        restore_tree_ownership
        if [[ ! -f "$SCRIPT_DIR/website/dist/index.html" ]] || ! ls "$SCRIPT_DIR/website/dist/"*.js >/dev/null 2>&1; then
            echo "!!! tag '$stage' is missing a built website/dist/. CI must publish it." >&2
            exit 1
        fi
        chown -R "$USER":"$USER" "$SCRIPT_DIR/website/dist" 2>/dev/null || true
        echo "Prebuilt bundle verified."
    else
        # Dev: full local toolchain.
        install_node
        install_frontend
        build_frontend
    fi
}

# ---------------------------------------------------------------------------
# WiFi setup service — install + enable the captive-portal systemd unit
# ---------------------------------------------------------------------------
install_wifi_setup_service() {
    echo "--- Installing WiFi setup service..."
    SERVICE_DST="/etc/systemd/system/nuggies-wifi-setup.service"

    sudo tee "$SERVICE_DST" > /dev/null <<SERVICE
[Unit]
Description=Nuggies WiFi Setup / Captive Portal
Documentation=https://github.com/nuggies/nuggies_pi_displays
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=simple
ExecStart=/bin/bash $SCRIPT_DIR/scripts/wifi_setup_service.sh
WorkingDirectory=$SCRIPT_DIR
User=root
StandardOutput=journal
StandardError=journal
Restart=no

[Install]
WantedBy=multi-user.target
SERVICE

    sudo chmod 644 "$SERVICE_DST"
    sudo chmod +x "$SCRIPT_DIR/scripts/wifi_setup_service.sh"
    sudo systemctl daemon-reload
    sudo systemctl enable nuggies-wifi-setup.service
    echo "WiFi setup service installed and enabled."
}

# ---------------------------------------------------------------------------
# Settings — copy defaults if settings.json doesn't exist yet
# ---------------------------------------------------------------------------
init_settings() {
    echo "--- Initialising settings..."
    if [ ! -f api/settings.json ]; then
        cp api/settings.default.json api/settings.json
        echo "Created api/settings.json from defaults."
    else
        echo "api/settings.json already exists, skipping."
    fi
    if [ ! -f dev_config.json ]; then
        cp dev_config.default.json dev_config.json
        echo "Created dev_config.json from defaults."
    else
        echo "dev_config.json already exists, skipping."
    fi
    # Ensure settings files are owned by the API user (pi), not root
    chown "$USER":"$USER" api/settings.json api/settings.json.lock 2>/dev/null || true
    chown "$USER":"$USER" dev_config.json 2>/dev/null || true
    chmod 644 api/settings.json
}

# ---------------------------------------------------------------------------
# Verify display — flash "Ready!" on the matrix for 5 seconds
# ---------------------------------------------------------------------------
verify_display() {
    echo "--- Verifying display..."
    sudo python3 - <<'EOF'
from rgbmatrix import RGBMatrix, RGBMatrixOptions
from rgbmatrix import graphics
from pathlib import Path
import time

options = RGBMatrixOptions()
options.rows = 32
options.cols = 64
options.chain_length = 1
options.parallel = 1
options.hardware_mapping = "adafruit-hat"
matrix = RGBMatrix(options=options)
canvas = matrix.CreateFrameCanvas()

font_path = Path(__file__).parent / "display/fonts/5x8.bdf" if False else Path("/var/tmp/rpi-rgb-led-matrix/fonts/5x8.bdf")
font = graphics.Font()
if font_path.exists():
    font.LoadFont(str(font_path))

green = graphics.Color(0, 255, 0)
white = graphics.Color(255, 255, 255)

graphics.DrawText(canvas, font, 2, 10, green, "Nuggies")
graphics.DrawText(canvas, font, 8, 20, white, "Ready!")
canvas = matrix.SwapOnVSync(canvas)

time.sleep(5)
matrix.Clear()
EOF
    echo "Display check complete."
}

# ---------------------------------------------------------------------------
# Cron helper — add an entry only if it isn't already present
# ---------------------------------------------------------------------------
#
# Always $USER's crontab. setup.sh runs as root (it re-execs under sudo), so a
# bare `crontab` edits ROOT's crontab — the API then starts twice at boot, once
# as $USER and once as root, and both drive the display and fight over GPIO.
# A copy of the entry in root's crontab (left by older runs) is removed.
# ---------------------------------------------------------------------------
add_cron_if_missing() {
    local entry="$1"
    local label="$2"
    if crontab -l 2>/dev/null | grep -qxF "$entry"; then
        crontab -l 2>/dev/null | grep -vxF "$entry" | crontab -
        echo "  [removed] root's duplicate cron: $label"
    fi
    if crontab -u "$USER" -l 2>/dev/null | grep -qF "$entry"; then
        echo "  [skip] Cron already has: $label"
    else
        (crontab -u "$USER" -l 2>/dev/null || true; echo "$entry") | crontab -u "$USER" -
        echo "  [added] Cron: $label"
    fi
}

# ---------------------------------------------------------------------------
# Dev mode — screen sessions via @reboot cron
# ---------------------------------------------------------------------------
setup_dev() {
    echo "--- Setting up dev environment (screen cron sessions)..."
    sudo apt install -y screen 2>/dev/null || true

    local api_entry="@reboot sleep 10 && screen -dmS nuggies-api bash -c 'cd $SCRIPT_DIR/api && bash run_api.sh'"
    local web_entry="@reboot sleep 10 && screen -dmS nuggies-web bash -c 'cd $SCRIPT_DIR/website && npm start'"

    add_cron_if_missing "$api_entry" "nuggies-api screen session"
    add_cron_if_missing "$web_entry" "nuggies-web screen session"

    echo "Dev cron jobs installed."
    echo "  Attach API:     screen -r nuggies-api"
    echo "  Attach webpack: screen -r nuggies-web"
    echo "  Start now:      screen -dmS nuggies-api bash -c 'cd $SCRIPT_DIR/api && bash run_api.sh'"
}

# ---------------------------------------------------------------------------
# Prod mode — systemd service for the API (React app served by FastAPI)
#
# --host= (empty) listens on every address, IPv4 AND IPv6. With 0.0.0.0 the
# API was IPv4-only, but avahi announces the IPv6 address too, so a phone or
# Mac that picked the IPv6 answer for <name>.local got "connection refused".
# An empty host makes asyncio open one socket per family; a family the Pi has
# turned off is skipped, so IPv4-only Pis still start.
# ---------------------------------------------------------------------------
write_api_service() {
    sudo tee /etc/systemd/system/nuggies-api.service > /dev/null <<SERVICE
[Unit]
Description=Nuggies Pi Displays API
After=network.target nuggies-wifi-setup.service
Wants=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$SCRIPT_DIR/api
ExecStart=/usr/bin/python3 -m uvicorn main:app --host= --port 8000
Restart=on-failure
RestartSec=5
StandardOutput=append:$SCRIPT_DIR/logs/api.log
StandardError=append:$SCRIPT_DIR/logs/api.log

[Install]
WantedBy=multi-user.target
SERVICE
    sudo systemctl daemon-reload
}

setup_prod() {
    echo "--- Installing production systemd service..."
    write_api_service
    sudo systemctl enable nuggies-api.service
    sudo systemctl restart nuggies-api.service
    echo "Production API service installed, enabled, and started."
}

# ---------------------------------------------------------------------------
# WiFi power-save — disable so the WiFi chip doesn't cause periodic interrupts
# that bleed into the RGB matrix timing.
# ---------------------------------------------------------------------------
disable_wifi_power_save() {
    echo "--- Disabling WiFi power management..."
    sudo tee /etc/systemd/system/nuggies-wifi-powersave.service > /dev/null <<SERVICE
[Unit]
Description=Disable WiFi power save (prevents RGB matrix bleed)
After=network.target

[Service]
Type=oneshot
ExecStart=/sbin/iw wlan0 set power_save off
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
SERVICE
    sudo systemctl daemon-reload
    sudo systemctl enable nuggies-wifi-powersave.service
    sudo systemctl start  nuggies-wifi-powersave.service
    echo "WiFi power save disabled."
}

# ---------------------------------------------------------------------------
# isolcpus — dedicate CPU core 3 to the RGB matrix for glitch-free refresh.
# ---------------------------------------------------------------------------
setup_isolcpus() {
    local CMDLINE=""
    if [[ -f /boot/firmware/cmdline.txt ]]; then
        CMDLINE="/boot/firmware/cmdline.txt"
    else
        CMDLINE="/boot/cmdline.txt"
    fi

    if grep -q "isolcpus" "$CMDLINE"; then
        echo "isolcpus already set in $CMDLINE, skipping."
        return
    fi

    echo "--- Adding isolcpus=3 to $CMDLINE..."
    sudo sed -i 's/$/ isolcpus=3/' "$CMDLINE"
    echo "isolcpus=3 added. Takes effect after reboot."
}

# ---------------------------------------------------------------------------
# Disable onboard audio — GPIO 18 (used for audio PWM) conflicts with the
# RGB matrix data lines causing random pixel noise / speckling.
# ---------------------------------------------------------------------------
disable_onboard_audio() {
    local CONFIG=""
    if [[ -f /boot/firmware/config.txt ]]; then
        CONFIG="/boot/firmware/config.txt"
    elif [[ -f /boot/config.txt ]]; then
        CONFIG="/boot/config.txt"
    else
        echo "Cannot find config.txt, skipping audio disable."
        return
    fi

    if grep -q "^dtparam=audio=off" "$CONFIG"; then
        echo "Onboard audio already disabled in $CONFIG, skipping."
        return
    fi

    echo "--- Disabling onboard audio (conflicts with RGB matrix)..."
    # Replace audio=on with audio=off, or add it if not present
    if grep -q "^dtparam=audio=" "$CONFIG"; then
        sudo sed -i 's/^dtparam=audio=on/dtparam=audio=off/' "$CONFIG"
    else
        echo "dtparam=audio=off" | sudo tee -a "$CONFIG" > /dev/null
    fi
    echo "Onboard audio disabled. Takes effect after reboot."
}

# ---------------------------------------------------------------------------
# Power button — switch on GPIO 3 (pin 5) + GND (pin 6), RGB LED on GPIO 24
# (anode) and GPIO 10/9/11 (R/G/B cathodes, LOW = on).
#
#   tap        -> display on/off        (API, helpers/buttons.py)
#   hold 5s    -> Pi shutdown           (API, sudo poweroff)
#   tap when off -> Pi boots            (Pi firmware wakes on GPIO 3 to GND)
#
# - Removes dtoverlay=gpio-shutdown if an earlier setup.sh added it: that
#   overlay claims GPIO 3 and makes every press a shutdown.
# - gpio= lines make the firmware light the LED solid green at power-on,
#   before Linux runs.
# - nuggies-led-boot.service pulses it green (blue during an update) from early boot until the API is
#   up and takes over.
# ---------------------------------------------------------------------------
setup_power_button() {
    local CONFIG=""
    if [[ -f /boot/firmware/config.txt ]]; then
        CONFIG="/boot/firmware/config.txt"
    elif [[ -f /boot/config.txt ]]; then
        CONFIG="/boot/config.txt"
    else
        echo "Cannot find config.txt, skipping power button setup."
        return
    fi

    echo "--- Configuring power button..."
    if grep -q "^dtoverlay=gpio-shutdown" "$CONFIG"; then
        sudo sed -i '/^dtoverlay=gpio-shutdown/d' "$CONFIG"
        echo "Removed dtoverlay=gpio-shutdown (a press now toggles the display). Takes effect after reboot."
    fi
    # Older versions lit all three colors (white), which reads as red here.
    if grep -qx "gpio=9-11=op,dl" "$CONFIG"; then
        sudo sed -i "/^gpio=9-11=op,dl$/d" "$CONFIG"
        echo "Removed gpio=9-11=op,dl (boot LED was white). Takes effect after reboot."
    fi
    local line
    for line in "gpio=24=op,dh" "gpio=9=op,dl" "gpio=10-11=op,dh"; do
        if ! grep -qx "$line" "$CONFIG"; then
            echo "$line" | sudo tee -a "$CONFIG" > /dev/null
            echo "Added $line (boot-time LED). Takes effect after reboot."
        fi
    done

    SERVICE_DST="/etc/systemd/system/nuggies-led-boot.service"
    sudo tee "$SERVICE_DST" > /dev/null <<SERVICE
[Unit]
Description=Nuggies power button LED boot pulse
DefaultDependencies=no
After=local-fs.target

[Service]
Type=simple
ExecStart=$(command -v python3) $SCRIPT_DIR/scripts/boot_led.py
User=root
Restart=no

[Install]
WantedBy=sysinit.target
SERVICE
    sudo chmod 644 "$SERVICE_DST"
    sudo systemctl daemon-reload
    sudo systemctl enable nuggies-led-boot.service
    echo "Power button configured (boot LED service enabled)."
}

# ---------------------------------------------------------------------------
# Marker ownership — every marker file in the WiFi flow is written by *both*
# the root boot script and the API (which runs as $USER), so each one has to be
# owned by $USER:$USER for both writers to work.
#
# The project root is drwxrwxr-x pi pi, so $USER can *unlink* a root-owned
# marker but cannot *open it for writing* — marker deletes succeed while marker
# writes fail. Normalising ownership here removes that asymmetry.
#
# This only ever changes ownership: a marker that does not exist is NOT created,
# because creating one would change the boot verdict.
# ---------------------------------------------------------------------------
MARKER_PATHS=(
    ".wifi_configured"
    ".force_portal"
    ".factory_wifi_reset"
    "wifi_setup/.last_scan.json"
)

normalize_marker_ownership() {
    echo "--- Normalising marker ownership to $USER:$USER..."
    local rel path
    for rel in "${MARKER_PATHS[@]}"; do
        path="$SCRIPT_DIR/$rel"
        if [[ -e "$path" ]]; then
            chown "$USER":"$USER" "$path"
            echo "    $rel -> $USER:$USER"
        else
            echo "    $rel absent, not created."
        fi
    done
}

# ---------------------------------------------------------------------------
# Tree ownership — hand the repository back to $USER after any root-level git
# operation. run_update() pulls as root, while api/helpers/update_check.py runs
# `git fetch origin` as $USER. Root-owned objects under .git accumulate and
# eventually break that fetch, so the update path silently degrades its own
# ability to notice that updates exist.
#
# .git is the mandatory part. The working tree is handed back too, excluding
# website/node_modules (~270MB of npm-owned files that no $USER-level git
# operation needs) so the pass stays cheap on a Pi.
# ---------------------------------------------------------------------------
restore_tree_ownership() {
    echo "--- Restoring tree ownership to $USER:$USER..."
    chown -R "$USER":"$USER" "$SCRIPT_DIR/.git"
    echo "    .git -> $USER:$USER"

    find "$SCRIPT_DIR" \
        -path "$SCRIPT_DIR/.git" -prune -o \
        -path "$SCRIPT_DIR/website/node_modules" -prune -o \
        -exec chown -h "$USER":"$USER" {} +
    echo "    working tree -> $USER:$USER (website/node_modules skipped)"
}

# ---------------------------------------------------------------------------
# WiFi flag — if WiFi is already connected, ensure the .wifi_configured flag
# exists so the API auto-starts the display on boot.
# Ownership is handled by normalize_marker_ownership().
# ---------------------------------------------------------------------------
ensure_wifi_flag() {
    WIFI_FLAG="$SCRIPT_DIR/.wifi_configured"
    if [[ -f "$WIFI_FLAG" ]]; then
        echo "--- WiFi flag already exists, skipping."
        return
    fi

    # Check if wlan0 is connected
    if nmcli -t -f STATE general 2>/dev/null | grep -q "connected"; then
        echo "--- WiFi is connected, creating .wifi_configured flag..."
        touch "$WIFI_FLAG"
        echo "WiFi flag created."
    else
        echo "--- WiFi not connected, skipping .wifi_configured flag."
    fi
}

# ---------------------------------------------------------------------------
# Verify permissions — probe every grant and every writable path this runtime
# depends on, print one pass/fail line per item, and exit 1 if any item failed.
#
# Why this fails loudly at provisioning time: the runtime failure mode is
# silent. A refused `sudo -n` inside an HTTP handler returns a non-zero code
# that nobody reads, so today the operator finishes setup believing it worked
# and the *user* discovers the gap later — as an action that reports success
# and changes nothing. Provisioning time is the only moment a human is present
# who can act on the information, so any gap has to be surfaced here, now.
#
# All grant probes use the non-interactive refusal probe (sudo's -n flag), never
# the list-privileges probe (sudo's -l flag): pi is in the sudo group and matches
# (ALL:ALL) ALL, so the list-privileges form exits 0 even for commands that would
# prompt for a password — it always reports a pass and is not a valid NOPASSWD
# probe. The -n form refuses with "sudo: a password is required" whenever no
# NOPASSWD rule matches, which is the exact condition each check is testing.
#
# setup.sh runs as root, but the API runs as $USER, so every probe is executed
# *as $USER* via `sudo -u "$USER" sudo -n …` to reproduce the runtime caller.
# ---------------------------------------------------------------------------
verify_permissions() {
    echo "--- Verifying permissions (provisioning-time gate)..."

    local SUDOERS_FILE="/etc/sudoers.d/nuggies-display"
    local PYTHON BASH REBOOT POWEROFF SYSTEMCTL CHMOD IPTABLES TIMEDATECTL
    PYTHON=$(command -v python3)
    BASH=$(command -v bash)
    REBOOT=$(command -v reboot 2>/dev/null || echo /usr/sbin/reboot)
    POWEROFF=$(command -v poweroff 2>/dev/null || echo /usr/sbin/poweroff)
    SYSTEMCTL=$(command -v systemctl 2>/dev/null || echo /usr/bin/systemctl)
    CHMOD=$(command -v chmod 2>/dev/null || echo /usr/bin/chmod)
    TIMEDATECTL=$(command -v timedatectl 2>/dev/null || echo /usr/bin/timedatectl)
    IPTABLES=$(command -v iptables 2>/dev/null || echo /usr/sbin/iptables)

    local failures=0

    # -- helper: run an argv as $USER through `sudo -n` and classify the result.
    # A refused grant prints "a password is required" on stderr; anything else
    # (success, or a command's own non-zero exit) means the grant matched.
    _probe_nopasswd() {
        local label="$1"; shift
        local err
        # `|| true`: do not let the substitution's non-zero exit (a refused
        # `sudo -n`) trip the script's `set -e` before we classify it below.
        err=$(sudo -u "$USER" sudo -n "$@" 2>&1 >/dev/null) || true
        if printf '%s' "$err" | grep -q "a password is required"; then
            echo "    [PROBED ] FAIL  $label — sudo refused (no matching NOPASSWD grant): $*"
            failures=$((failures + 1))
        else
            echo "    [PROBED ] pass  $label"
        fi
    }

    # -- helper: probe `bash setup.sh <arg>` with a sentinel argument. The runtime
    # never invokes setup.sh bare — it always passes --update/--dev/--prod — so the
    # probe must carry an argument to exercise the same match the grant needs to
    # cover. A sentinel like --verify-noop matches neither MODE nor SUBCOMMAND, so
    # the script prints its usage banner and exits 1 without doing any work (running
    # a real --update here would trigger an actual update). This still proves the
    # grant authorises the argument-bearing form: an argument-free NOPASSWD grant
    # matches any args, so if a future edit tightens it to zero args (trailing ""),
    # this probe starts failing exactly as the real invocations would. Distinguish
    # the legitimate exit-1 from a sudo refusal purely by the password message.
    _probe_setup_sh() {
        local label="bash setup.sh <arg> (argument-bearing form, usage-banner exit)"
        local err
        # `|| true`: same set -e guard as _probe_nopasswd — the refusal is the
        # signal, not a script-fatal error.
        err=$(sudo -u "$USER" sudo -n "$BASH" "$SCRIPT_DIR/setup.sh" --verify-noop 2>&1 >/dev/null) || true
        if printf '%s' "$err" | grep -q "a password is required"; then
            echo "    [PROBED ] FAIL  $label — sudo refused (no matching NOPASSWD grant)"
            failures=$((failures + 1))
        else
            echo "    [PROBED ] pass  $label"
        fi
    }

    # -- helper: assert an exact line is present in the installed sudoers file.
    # Used for grants that cannot be executed as a live test (they would seize
    # the LED matrix, reboot the device, or drop the WiFi association). Labelled
    # ASSERTED, never PROBED, so nobody mistakes a file match for an execution.
    _assert_sudoers_line() {
        local label="$1"; local expected="$2"
        if grep -qF "$expected" "$SUDOERS_FILE" 2>/dev/null; then
            echo "    [ASSERTED] pass  $label"
        else
            echo "    [ASSERTED] FAIL  $label — expected line absent from $SUDOERS_FILE: $expected"
            failures=$((failures + 1))
        fi
    }

    # === PROBED: granted argv executed as $USER, each read-only or idempotent ===
    _probe_nopasswd "chmod 666 api/settings.json" \
        "$CHMOD" 666 "$SCRIPT_DIR/api/settings.json"
    _probe_nopasswd "iptables -t nat -L PREROUTING -n (read-only)" \
        "$IPTABLES" -t nat -L PREROUTING -n
    _probe_nopasswd "kill -0 (/bin/kill)" \
        /bin/kill -0 "$$"
    _probe_nopasswd "kill -0 (/usr/bin/kill)" \
        /usr/bin/kill -0 "$$"
    _probe_nopasswd "pkill -0 (no-match sentinel)" \
        /usr/bin/pkill -0 -f nuggies-verify-no-match
    _probe_nopasswd "pgrep (no-match sentinel)" \
        /usr/bin/pgrep -f nuggies-verify-no-match
    _probe_setup_sh
    # Setting the zone it already has changes nothing.
    local current_tz
    current_tz=$(timedatectl show -p Timezone --value 2>/dev/null || true)
    if [[ -n "$current_tz" ]]; then
        _probe_nopasswd "timedatectl set-timezone (current zone, no change)" \
            "$TIMEDATECTL" set-timezone "$current_tz"
    else
        _assert_sudoers_line "grant: timedatectl set-timezone" \
            "$USER ALL=(ALL) NOPASSWD: $TIMEDATECTL set-timezone *"
    fi

    # === ASSERTED: grants that cannot be executed as a live test ===
    # Six display scripts (they seize the LED matrix):
    _assert_sudoers_line "grant: display/clock/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/clock/main.py"
    _assert_sudoers_line "grant: display/flight/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/flight/main.py"
    _assert_sudoers_line "grant: display/mta/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/mta/main.py"
    _assert_sudoers_line "grant: display/sports/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/sports/main.py"
    _assert_sudoers_line "grant: display/stocks/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/stocks/main.py"
    _assert_sudoers_line "grant: display/text/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/text/main.py"
    _assert_sudoers_line "grant: display/weather/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/weather/main.py"
    _assert_sudoers_line "grant: display/baby/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/baby/main.py"
    _assert_sudoers_line "grant: display/device/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/device/main.py"
    _assert_sudoers_line "grant: display/setup/main.py" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/display/setup/main.py"
    _assert_sudoers_line "grant: wifi_setup/device_name.py --set" \
        "$USER ALL=(ALL) NOPASSWD: $PYTHON $SCRIPT_DIR/wifi_setup/device_name.py --set *"
    # reboot (it reboots the device):
    _assert_sudoers_line "grant: reboot" \
        "$USER ALL=(ALL) NOPASSWD: $REBOOT"
    # poweroff (power button hold; it shuts the device down):
    _assert_sudoers_line "grant: poweroff" \
        "$USER ALL=(ALL) NOPASSWD: $POWEROFF"
    # systemctl restart of the wifi-setup service (it drops the WiFi association);
    # the .service suffix is load-bearing — the bare form does not match:
    _assert_sudoers_line "grant: systemctl restart nuggies-wifi-setup.service" \
        "$USER ALL=(ALL) NOPASSWD: $SYSTEMCTL restart nuggies-wifi-setup.service"
    # systemctl restart of the API service (the /system/restart-api endpoint);
    # asserted rather than probed because restarting mid-provision would kill setup:
    _assert_sudoers_line "grant: systemctl restart nuggies-api.service" \
        "$USER ALL=(ALL) NOPASSWD: $SYSTEMCTL restart nuggies-api.service"

    # === WRITABILITY: markers openable/creatable by $USER, plus .git ownership ===
    local rel path dir
    for rel in "${MARKER_PATHS[@]}"; do
        path="$SCRIPT_DIR/$rel"
        dir="$(dirname "$path")"
        if [[ -e "$path" ]]; then
            # Existing marker: must be openable for writing by $USER (append, so
            # the probe never truncates or alters the marker's contents).
            if sudo -u "$USER" test -w "$path" && \
               sudo -u "$USER" bash -c ": >> \"$path\"" 2>/dev/null; then
                echo "    [WRITABLE] pass  marker exists and is $USER-writable: $rel"
            else
                echo "    [WRITABLE] FAIL  marker exists but is NOT $USER-writable: $rel"
                failures=$((failures + 1))
            fi
        else
            # Absent marker: $USER must be able to create and remove it in its
            # directory. Create then immediately remove so the verdict is not
            # changed by inventing a marker.
            if sudo -u "$USER" bash -c "touch \"$path\" && rm -f \"$path\"" 2>/dev/null; then
                echo "    [WRITABLE] pass  marker absent but $USER can create/remove it: $rel"
            else
                echo "    [WRITABLE] FAIL  marker absent and $USER cannot create it in $dir: $rel"
                failures=$((failures + 1))
            fi
        fi
    done

    # .git must be $USER-owned so the $USER-level `git fetch origin` keeps working.
    local git_owner
    git_owner=$(stat -c '%U' "$SCRIPT_DIR/.git" 2>/dev/null || echo "?")
    if [[ "$git_owner" == "$USER" ]]; then
        echo "    [WRITABLE] pass  .git is owned by $USER"
    else
        echo "    [WRITABLE] FAIL  .git is owned by '$git_owner', expected $USER"
        failures=$((failures + 1))
    fi

    if [[ "$failures" -ne 0 ]]; then
        # Self-heal (once): a device whose sudoers drifted (e.g. the file went
        # empty, dropping the setup.sh grant) can otherwise never repair itself
        # through an update — every run dies here. Reapply the sudoers as root
        # and re-verify a single time before failing for real. setup_sudoers
        # needs no pre-existing grant (it runs as root during setup), so this
        # path works even when every $USER grant is missing.
        if [[ -z "$_PERM_HEALED" ]]; then
            echo ""
            echo "!!! verify_permissions: $failures item(s) FAILED — attempting one-time self-heal (reapplying sudoers)..."
            _PERM_HEALED=1
            setup_sudoers
            verify_permissions
            return
        fi
        echo ""
        echo "!!! verify_permissions: $failures item(s) FAILED after self-heal. Provisioning is incomplete."
        echo "!!! Fix the grants/ownership above and re-run: sudo bash setup.sh --update --force"
        exit 1
    fi
    echo "--- verify_permissions: all items passed."
}

# ---------------------------------------------------------------------------
# Update — pull latest code, reinstall deps, reapply sudoers
# ---------------------------------------------------------------------------
# Prod detection: the systemd unit FILE exists. NOT `systemctl is-enabled
# --quiet`, which is unreliable (non-zero for enabled-runtime/alias and during
# transient mid-update states) and historically sent prod devices down the dev
# branch, leaving the API on stale in-memory code. Unit-file existence is
# unambiguous and is the single source of truth for prod-vs-dev everywhere below.
is_prod() {
    systemctl list-unit-files nuggies-api.service >/dev/null 2>&1 \
        && [[ -f /etc/systemd/system/nuggies-api.service ]]
}

# Which release stage this device tracks: "beta" or "prod" (default prod). Read
# from api/settings.json (the SAME key the API/UI use via config.read_update_stage)
# so the updater and the UI always agree. Falls back to prod on any problem.
read_update_stage() {
    local f="$SCRIPT_DIR/api/settings.json" stage=""
    if [[ -f "$f" ]]; then
        # Prefer python (handles JSON robustly); fall back to grep if unavailable.
        stage=$(python3 -c "import json,sys; print(str(json.load(open('$f')).get('update_stage','prod')).strip().lower())" 2>/dev/null) \
            || stage=$(grep -oE '"update_stage"[[:space:]]*:[[:space:]]*"[^"]*"' "$f" 2>/dev/null | sed -E 's/.*"([^"]*)"$/\1/' | tr 'A-Z' 'a-z')
    fi
    case "$stage" in
        beta|prod) echo "$stage" ;;
        *)         echo "prod" ;;
    esac
}

# Did the just-pulled update range touch any of the given paths? Compares the
# pre-pull SHA ($_PRE_PULL_SHA, captured by pull_latest) to the new HEAD, scoped
# to those paths. Returns 0 (true = "needs update") when any path changed, OR
# when FORCE is set, OR when we have no pre-pull SHA to compare against (first
# run / unknown => be safe and update). Non-zero (false = "skip") otherwise.
component_behind() {
    [[ -n "$FORCE" ]] && return 0
    [[ -z "$_PRE_PULL_SHA" ]] && return 0
    # If nothing moved at all, nothing changed.
    [[ "$_PRE_PULL_SHA" == "$(git -C "$SCRIPT_DIR" rev-parse HEAD)" ]] && return 1
    local changed
    changed=$(git -C "$SCRIPT_DIR" diff --name-only "$_PRE_PULL_SHA" HEAD -- "$@" 2>/dev/null)
    [[ -n "$changed" ]]
}

# Shared git fetch + checkout of the STAGE TAG. Captures the pre-pull SHA first
# so component_behind can diff old..new. Every device pulls a tag named by its
# update_stage ("beta" or "prod"): beta gets each CI build immediately, prod gets
# only builds you approved. The tag carries the CI-built website/dist/, so a prod
# box never builds on-device. Dev boxes still build locally (see update_website).
# Runs once per update regardless of how many components are selected.
_PRE_PULL_SHA=""
_UPDATE_STAGE=""
pull_latest() {
    _UPDATE_STAGE=$(read_update_stage)
    # Second pass (see run_update): the old setup.sh already pulled, so keep its
    # pre-pull SHA and do not pull again.
    if [[ -n "${NUGGIES_SETUP_REEXEC:-}" ]]; then
        _PRE_PULL_SHA="${NUGGIES_PRE_PULL_SHA:-}"
        echo "--- Code already pulled ($_PRE_PULL_SHA -> $(git -C "$SCRIPT_DIR" rev-parse --short HEAD)); running the new setup.sh."
        return 0
    fi
    echo "--- Pulling latest code (stage: $_UPDATE_STAGE${BRANCH:+, OVERRIDDEN by --branch $BRANCH})..."
    _PRE_PULL_SHA=$(git -C "$SCRIPT_DIR" rev-parse HEAD 2>/dev/null || echo "")

    if [[ -n "$BRANCH" ]]; then
        fetch_branch_or_die
        if ! git -C "$SCRIPT_DIR" reset --hard "refs/remotes/origin/$BRANCH"; then
            echo "!!! git reset --hard origin/$BRANCH failed. Aborting update." >&2
            exit 1
        fi
        echo "Updated working tree to origin/$BRANCH ($_PRE_PULL_SHA -> $(git -C "$SCRIPT_DIR" rev-parse --short HEAD))."
        restore_tree_ownership
        return 0
    fi

    if ! git -C "$SCRIPT_DIR" fetch origin --prune --tags --force; then
        echo "!!! git fetch failed. Aborting update." >&2
        exit 1
    fi

    # The stage tag must exist (CI publishes beta on every push; prod after your
    # approval). If it doesn't yet, abort cleanly rather than resetting to nothing.
    if ! git -C "$SCRIPT_DIR" rev-parse -q --verify "refs/tags/$_UPDATE_STAGE^{commit}" >/dev/null 2>&1; then
        echo "!!! Release tag '$_UPDATE_STAGE' does not exist yet." >&2
        echo "    CI publishes 'beta' on each push to main; 'prod' after you approve." >&2
        echo "    Push to main (and approve prod, if stage=prod) first. Aborting." >&2
        exit 1
    fi
    TARGET="refs/tags/$_UPDATE_STAGE"

    if ! git -C "$SCRIPT_DIR" reset --hard "$TARGET"; then
        echo "!!! git reset --hard $TARGET failed. Aborting update." >&2
        exit 1
    fi
    echo "Updated working tree to $TARGET ($_PRE_PULL_SHA -> $(git -C "$SCRIPT_DIR" rev-parse --short HEAD))."

    # The reset ran as root; hand the tree back so $USER-level git (used by
    # api/helpers/update_check.py) keeps working.
    restore_tree_ownership
}

# ---- Per-component update steps. Each is a no-op when its paths did not change
# ---- in the pulled range, unless --force was given. Each restarts only what it
# ---- touched, so a scoped update is cheap and does not reboot the whole Pi.

update_api() {
    if ! component_behind api/ requirements-api.txt; then
        echo "--- API unchanged — skipping (use --force to reinstall)."; return 0
    fi
    echo "--- Updating API dependencies..."
    pip3 install --break-system-packages --ignore-installed --no-cache-dir -r "$SCRIPT_DIR/requirements-api.txt"
    _RESTART_API=1
}

update_display() {
    if ! component_behind display/ requirements-display.txt; then
        echo "--- Display unchanged — skipping (use --force to reinstall)."; return 0
    fi
    echo "--- Updating display dependencies..."
    pip3 install --break-system-packages --ignore-installed --no-cache-dir -r "$SCRIPT_DIR/requirements-display.txt"
    _RESTART_DISPLAY=1
}

update_website() {
    if ! component_behind website/; then
        echo "--- Website unchanged — skipping (use --force to rebuild/refresh)."; return 0
    fi
    if is_prod && [[ -z "$BRANCH" ]]; then
        # A1: the bundle was built in CI and arrived with the pull. Never build
        # on a prod Pi (that write-churn corrupted SD cards). Just verify it.
        echo "--- Verifying prebuilt website bundle (prod — no on-device build)..."
        if [[ ! -f "$SCRIPT_DIR/website/dist/index.html" ]] || ! ls "$SCRIPT_DIR/website/dist/"*.js >/dev/null 2>&1; then
            echo "!!! release branch is missing a built website/dist/. CI must publish it." >&2
            exit 1
        fi
        chown -R "$USER":"$USER" "$SCRIPT_DIR/website/dist" 2>/dev/null || true
        echo "Prebuilt bundle OK."
    else
        # Dev: build locally (healthy disk, wants live reload). npm ci with a
        # corruption-aware fallback, then build.
        echo "--- Building website (${BRANCH:+branch $BRANCH, }dev)..."
        [[ -n "$BRANCH" ]] && install_node
        cd "$SCRIPT_DIR/website"
        npm ci || { rm -rf node_modules; npm install; }
        npm run build
        chown -R "$USER":"$USER" "$SCRIPT_DIR/website/dist" 2>/dev/null || true
        cd "$SCRIPT_DIR"
    fi
    _RESTART_WEBSITE=1
}

update_system() {
    if ! component_behind setup.sh scripts/; then
        echo "--- System config unchanged — skipping (use --force to reapply)."; return 0
    fi
    echo "--- Reapplying system config (sudoers + hardware)..."
    setup_sudoers
    setup_avahi
    if is_prod; then
        echo "--- Rewriting nuggies-api.service (applies on the reboot after this update)..."
        write_api_service
    fi
    setup_isolcpus
    disable_onboard_audio
    setup_power_button
    setup_logs
    ensure_wifi_flag
    normalize_marker_ownership
    init_settings
}

run_update() {
    echo "========================================="
    echo " Nuggies Pi Displays — update [${COMPONENTS// /, }${FORCE:+ (force)}] [$(date '+%Y-%m-%d %H:%M:%S')]"
    echo "========================================="

    # Failure sentinel via EXIT trap (see history): emit FAILED unless we reach
    # the COMPLETE sentinel, so the web UI's modal can show failure, not spin.
    # The trap ALSO removes the update lock on every exit path (clean finish,
    # clean failure, or the reboot that ends a full update), so a second update
    # is free to run once this one is truly done. A hard crash that skips the
    # trap leaves the lock behind; the API clears it on the next boot.
    _UPDATE_DONE=0
    _RESTART_API=0; _RESTART_DISPLAY=0; _RESTART_WEBSITE=0
    _UPDATE_LOCK="/var/log/nuggies/update.lock"
    trap '[[ "$_UPDATE_DONE" == "1" ]] || echo "=== NUGGIES UPDATE FAILED ==="; rm -f "$_UPDATE_LOCK"' EXIT

    # One pull for the whole run; per-component skip logic keys off its diff.
    pull_latest

    # Bash read this script's functions before the pull, so this run still has
    # the OLD setup_sudoers and verify_permissions. A grant added in the pulled
    # setup.sh (like timedatectl set-timezone) would not be written until the
    # next update. When the pull changed setup.sh, hand over to the new copy
    # once. exec skips the EXIT trap; the new run sets its own and clears the lock.
    if [[ -z "${NUGGIES_SETUP_REEXEC:-}" ]] && component_behind setup.sh; then
        echo "--- setup.sh changed in this pull — continuing with the new version..."
        trap - EXIT
        NUGGIES_SETUP_REEXEC=1 NUGGIES_PRE_PULL_SHA="$_PRE_PULL_SHA" \
            exec bash "$SCRIPT_DIR/setup.sh" "${_ORIG_ARGS[@]}"
    fi

    # Run only the requested components (plain --update selects all four). Order:
    # system first (config), then api/display (deps), then website (bundle).
    case " $COMPONENTS " in *" system "*)  update_system  ;; esac
    case " $COMPONENTS " in *" api "*)     update_api     ;; esac
    case " $COMPONENTS " in *" display "*) update_display ;; esac
    case " $COMPONENTS " in *" website "*) update_website ;; esac

    # Verify grants/ownership BEFORE restart so a gap shows in the log.
    verify_permissions

    echo ""
    echo "[$(date '+%H:%M:%S')] Update complete — applying to running processes."
    echo "=== NUGGIES UPDATE COMPLETE ==="
    _UPDATE_DONE=1

    # Forced reboot (factory reset etc.) bypasses the targeted-restart logic.
    if [[ -n "$FORCE_REBOOT" ]]; then
        echo "[$(date '+%H:%M:%S')] --reboot requested — rebooting now..."
        reboot
        exit 0
    fi

    if ! is_prod; then
        echo "[$(date '+%H:%M:%S')] Dev mode: API runs --reload and webpack rebuilds; no restart."
        return 0
    fi

    # Prod: restart only what changed. A full/system/multi-component update still
    # reboots (cleanest way to pick up hardware config + every service at once);
    # a single-component update restarts just that service, no reboot.
    local only_component=""
    # Count selected components; if exactly one and it's not system, do a targeted restart.
    local n=0 c
    for c in $COMPONENTS; do n=$((n+1)); only_component="$c"; done

    if [[ "$n" -eq 1 && "$only_component" != "system" ]]; then
        case "$only_component" in
            api|website)
                if [[ "$_RESTART_API" == "1" || "$_RESTART_WEBSITE" == "1" ]]; then
                    echo "[$(date '+%H:%M:%S')] Restarting nuggies-api.service (serves API + website)..."
                    systemctl restart nuggies-api.service || true
                else
                    echo "[$(date '+%H:%M:%S')] Nothing changed — no restart needed."
                fi
                ;;
            display)
                if [[ "$_RESTART_DISPLAY" == "1" ]]; then
                    echo "[$(date '+%H:%M:%S')] Restarting display..."
                    systemctl restart nuggies-api.service || true
                else
                    echo "[$(date '+%H:%M:%S')] Display unchanged — no restart needed."
                fi
                ;;
        esac
        return 0
    fi

    # Full / system / multi-component prod update -> reboot to apply everything.
    if [[ "$_RESTART_API" == "0" && "$_RESTART_DISPLAY" == "0" && "$_RESTART_WEBSITE" == "0" && -z "$FORCE" ]] \
       && ! printf '%s\n' $COMPONENTS | grep -qx system; then
        echo "[$(date '+%H:%M:%S')] Nothing changed across selected components — no reboot."
        return 0
    fi
    echo "[$(date '+%H:%M:%S')] Prod — rebooting to apply update..."
    if ! reboot; then
        echo "[$(date '+%H:%M:%S')] reboot failed — restarting services directly" >&2
        systemctl restart nuggies-api.service || true
    fi
}

if [[ "$SUBCOMMAND" == "update" ]]; then
    run_update
    exit 0
fi

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
install_system_packages
setup_avahi
install_python_packages
setup_rgbmatrix
copy_fonts
setup_port_forwarding
setup_sudoers
setup_logs
# Frontend: dev installs Node + builds locally; prod pulls the CI-built bundle
# from the release branch (no Node/webpack on a prod device — A1).
provision_frontend
install_wifi_setup_service
disable_wifi_power_save
setup_isolcpus
disable_onboard_audio
setup_power_button
init_settings
verify_display
ensure_wifi_flag
normalize_marker_ownership

if [[ "$MODE" == "dev" ]]; then
    setup_dev
else
    setup_prod
fi

# Verify every grant and writable path before announcing success — this is the
# last step of the fresh-install path, and it exits non-zero (before the reboot
# below) if anything the runtime depends on is missing.
verify_permissions

echo ""
echo "========================================="
echo " Nuggies Pi Displays — setup complete!"
if [[ "$MODE" == "dev" ]]; then
    echo " Dev mode: reboot to start screen sessions, or run:"
    echo "   screen -dmS nuggies-api bash -c 'cd api && bash run_api.sh'"
    echo "   screen -dmS nuggies-web bash -c 'cd website && npm start'"
else
    echo " Prod mode: nuggies-api.service is running."
    echo "   Status: sudo systemctl status nuggies-api.service"
fi
echo "========================================="
echo ""
echo "Rebooting in 30 seconds... (Ctrl+C to cancel)"
sleep 30
sudo reboot
