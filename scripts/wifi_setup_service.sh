#!/bin/bash
# Runs as the nuggies-wifi-setup systemd service (as root).
# If the Pi has no WiFi on boot, starts the NuggiesSetup hotspot and
# a captive portal so the user can configure WiFi from a browser.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOG="/var/log/nuggies/wifi_setup.log"
NM_DNSMASQ_DIR="/etc/NetworkManager/dnsmasq-shared.d"

_AP_CFG="$PROJECT_DIR/wifi_ap.yaml"
# Setup-AP SSID is Nuggies-<last 4 MAC hex>, from wifi_setup/device_name.py (the same
# code that names the AP). Falls back to the yaml ssid, then the literal NuggiesDisplay.
_SUFFIX=$(cd "$PROJECT_DIR" && python3 -m wifi_setup.device_name --suffix 2>/dev/null || true)
if [[ -n "$_SUFFIX" ]]; then
    AP_SSID="Nuggies-${_SUFFIX}"
else
    AP_SSID=$(grep '^ssid:' "$_AP_CFG" | sed 's/^ssid:[[:space:]]*//' || true)
    [[ -n "$AP_SSID" ]] || AP_SSID="NuggiesDisplay"
fi
AP_PASSWORD=$(grep '^password:'    "$_AP_CFG" | sed 's/^password:[[:space:]]*//')
AP_CON_NAME=$(grep '^connection_name:' "$_AP_CFG" | sed 's/^connection_name:[[:space:]]*//')
AP_IP=$(grep '^ap_ip:'            "$_AP_CFG" | sed 's/^ap_ip:[[:space:]]*//')

mkdir -p "$PROJECT_DIR/logs"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

# Ensure exactly one port-80 → 8000 REDIRECT rule exists (client/connected mode).
# Check-then-add: -C returns non-zero when the rule is absent, which is expected and
# must not abort the script under `set -e`; the `||` handles that non-match cleanly by
# adding the rule. If the rule already exists, -C succeeds and we add nothing, so the
# rule count stays at exactly 1 no matter how many times this runs.
ensure_port80_redirect() {
    iptables -t nat -C PREROUTING -p tcp --dport 80 -j REDIRECT --to-port 8000 2>/dev/null \
        || iptables -t nat -A PREROUTING -p tcp --dport 80 -j REDIRECT --to-port 8000
    log "Port-80 → 8000 redirect ensured."
}

# Remove every port-80 → 8000 REDIRECT rule (portal mode owns port 80 directly).
# Loop while -C still matches so duplicate rules manufactured earlier all get cleared,
# leaving zero instances. Bounded by a max-iteration guard so a persistently-failing
# delete cannot spin forever. The -C check returning non-zero (no more matches) is the
# normal loop-exit condition and must not trip `set -e`, so it drives the `while` guard.
clear_port80_redirect() {
    local max_iter=10
    local i=0
    while iptables -t nat -C PREROUTING -p tcp --dport 80 -j REDIRECT --to-port 8000 2>/dev/null; do
        iptables -t nat -D PREROUTING -p tcp --dport 80 -j REDIRECT --to-port 8000 2>/dev/null || true
        i=$((i + 1))
        if [[ "$i" -ge "$max_iter" ]]; then
            log "WARNING: port-80 redirect delete hit max iterations ($max_iter) — giving up."
            break
        fi
    done
    log "Removed port-80 forward rule (if present)."
}

# Factory reset: remove everything the last owner left behind, so only the code and
# what it needs to run stay. Runs as root at boot, before the setup portal starts.
# Every step is best effort: a failed delete must never stop the portal coming up.
# Kept: code, website/dist, fonts, venv, dev_config.json, tracked data files, the
# airline logo cache (public images), and SSH keys (the owner's way back in).
wipe_user_data() {
    log "Factory reset: wiping logs, history and caches..."
    # Project runtime files (all gitignored, recreated on demand).
    rm -f "$PROJECT_DIR"/api/baby_log.json* \
          "$PROJECT_DIR"/api/data/health.jsonl "$PROJECT_DIR"/api/data/health.tmp \
          "$PROJECT_DIR"/api/data/weather_cache.json "$PROJECT_DIR"/api/data/weather_cache.tmp \
          "$PROJECT_DIR"/api/data/flight_routes.json "$PROJECT_DIR"/api/data/flight_routes.tmp \
          "$PROJECT_DIR"/wifi_setup/.last_scan.json 2>/dev/null || true
    rm -rf "$PROJECT_DIR"/logs 2>/dev/null || true
    # NetworkManager memory of old networks (leases, last-used times, seen access points).
    rm -f /var/lib/NetworkManager/*.lease /var/lib/NetworkManager/timestamps \
          /var/lib/NetworkManager/seen-bssids 2>/dev/null || true
    # Shell history of the device user and root.
    local owner home
    owner="$(stat -c %U "$PROJECT_DIR" 2>/dev/null || echo pi)"
    home="$(getent passwd "$owner" | cut -d: -f6)"
    for h in "$home" /root; do
        [[ -n "$h" ]] || continue
        rm -f "$h/.bash_history" "$h/.zsh_history" "$h/.python_history" "$h/.lesshst" 2>/dev/null || true
    done
    # System journal (holds network names and activity).
    journalctl --rotate >/dev/null 2>&1 || true
    journalctl --vacuum-time=1s >/dev/null 2>&1 || true
    # App logs last. Rotated copies and state files go; live logs are emptied in
    # place so services that hold them open keep writing to the same file.
    if [[ -d /var/log/nuggies ]]; then
        find /var/log/nuggies -mindepth 1 -type f ! -name "*.log" -delete 2>/dev/null || true
        find /var/log/nuggies -mindepth 1 -type f -name "*.log" -exec truncate -s 0 {} + 2>/dev/null || true
        find /var/log/nuggies -mindepth 1 -type d -empty -delete 2>/dev/null || true
    fi
    log "Factory reset: logs, history and caches wiped."
}

log "=== Nuggies WiFi boot check starting ==="

# If a factory WiFi reset was requested, wipe all saved WiFi connections now
# (running as root, so nmcli has the permissions the API user lacks). This privileged
# WIPE must happen BEFORE the verdict — the shared resolver knows the MEANING of the
# reset marker but does not do the profile deletion, which needs root. Removing
# .factory_wifi_reset here leaves the device with no saved networks, so the resolver's
# settle poll below returns unconfigured/no_association and we fall through to the portal.
if [[ -f "$PROJECT_DIR/.factory_wifi_reset" ]]; then
    log "Factory WiFi reset marker found — wiping all saved WiFi connections..."
    while IFS=: read -r uuid type; do
        [[ "$type" == "802-11-wireless" ]] || continue
        nmcli connection delete "$uuid" 2>/dev/null \
            && log "  Deleted connection: $uuid" || true
    done < <(nmcli -t -f UUID,TYPE connection show 2>/dev/null || true)
    nmcli device disconnect wlan0 2>/dev/null || true
    rm -f "$PROJECT_DIR/.factory_wifi_reset"
    log "WiFi connections wiped."
    # A factory reset also forgets the user's device name: back to nuggies-<mac suffix>.
    # Never fatal — a failed rename must not stop the setup portal from coming up.
    ( cd "$PROJECT_DIR" && python3 -m wifi_setup.device_name --reset-hostname ) 2>&1 | tee -a "$LOG" \
        && log "Hostname reset to default." || log "WARNING: hostname reset failed (continuing)."
    wipe_user_data
fi

# --- Resolve the configured verdict via the single shared resolver (task 2.1). ---
# One call replaces the old fixed `sleep 8` + point-in-time nmcli read AND the inline
# .force_portal handling: the resolver runs a bounded settle-poll (SETTLE_TIMEOUT_S=45)
# so "still associating" is never mistaken for "unconfigured", and it already consumes
# the MEANING of .force_portal (-> unconfigured/forced). It does NOT remove .force_portal
# itself, so the script removes that marker below AFTER the resolver has seen it.
# Output is one line: "<verdict> <reason> [ssid]", verdict ∈ {configured, unconfigured}.
VERDICT_LINE=$(cd "$PROJECT_DIR" && python3 -m wifi_setup.wifi_state --verdict 2>>"$LOG" || echo "unconfigured resolver_error")
log "WiFi verdict: $VERDICT_LINE"
VERDICT=$(awk '{print $1}' <<<"$VERDICT_LINE")

if [[ "$VERDICT" == "configured" ]]; then
    log "WiFi connected as client — no setup needed (verdict: $VERDICT_LINE)."
    ensure_port80_redirect
    exit 0
fi

# Unconfigured: consume the force-portal marker now that the resolver has already taken
# its meaning into account, then proceed to captive-portal setup.
if [[ -f "$PROJECT_DIR/.force_portal" ]]; then
    rm -f "$PROJECT_DIR/.force_portal"
    log "Force-portal flag consumed."
fi

log "No WiFi connection detected. Starting captive portal setup..."

# --- Remove the 80 → 8000 iptables forward so port 80 reaches us directly ---
clear_port80_redirect

# --- Stop system dnsmasq so NM's hotspot dnsmasq can bind to port 53 ---
systemctl stop dnsmasq 2>/dev/null && log "Stopped system dnsmasq." || log "System dnsmasq not running (OK)."

# --- Pre-install the catch-all dnsmasq config BEFORE the hotspot starts ---
# iOS probes for a captive portal the instant it connects. If the DNS catch-all
# isn't in place at that moment, iOS gets a DNS failure and decides there's no
# portal — and won't show the popup. Installing before NM starts its dnsmasq
# instance means the catch-all is active from the very first connection.
mkdir -p "$NM_DNSMASQ_DIR"
cp "$PROJECT_DIR/wifi_setup/ap_config/captive-portal.conf" \
   "$NM_DNSMASQ_DIR/captive-portal.conf"
log "Pre-installed captive-portal dnsmasq config."

# --- Clean up any stale hotspot connection and release the interface ---
nmcli connection delete "$AP_CON_NAME" 2>/dev/null && log "Removed stale $AP_CON_NAME connection." || true
nmcli device disconnect wlan0 2>/dev/null || true
sleep 2
log "Interface released."

# --- Cache a network scan while wlan0 is still free (before the AP takes the radio) ---
# The portal serves this cache when a live rescan is unavailable in AP mode. Runs as root
# here; the Python helper chowns the cache file back to the project-root owner so the pi
# API can read it. Non-fatal: a failed scan must not block portal bring-up.
log "Scanning networks to cache before hotspot..."
( cd "$PROJECT_DIR" && python3 -m wifi_setup.wifi_manager --scan-cache ) 2>&1 | tee -a "$LOG" \
    || log "WARNING: network scan cache failed (portal will fall back to a live rescan)."

log "Starting hotspot..."

# --- Start the WPA-protected hotspot ---
# Delegate to the single Python implementation so there is one hotspot invocation for
# every caller (SSID/password/con-name/band all come from wifi_ap.yaml via ap_config).
log "Starting NuggiesSetup hotspot..."
hotspot_rc=0
( cd "$PROJECT_DIR" && python3 -m wifi_setup.wifi_manager --start-hotspot ) 2>&1 | tee -a "$LOG" || hotspot_rc="${PIPESTATUS[0]}"
if [[ "$hotspot_rc" -ne 0 ]]; then
    log "ERROR: Failed to start hotspot. Is NetworkManager running?"
    exit 1
fi

# Wait for the AP IP to be assigned before continuing.
AP_ADDR=""
for i in $(seq 1 15); do
    AP_ADDR=$(ip -4 addr show wlan0 2>/dev/null | grep -oP '(?<=inet )\d+\.\d+\.\d+\.\d+' || true)
    if [[ -n "$AP_ADDR" ]]; then
        log "Hotspot up — AP address: $AP_ADDR"
        break
    fi
    sleep 1
done

if [[ -z "$AP_ADDR" ]]; then
    log "WARNING: AP address not detected after 15s, using default $AP_IP"
    AP_ADDR="$AP_IP"
fi

# Signal NM's dnsmasq to reload in case it started before the config was written.
pkill -HUP -f "dnsmasq" 2>/dev/null && log "Reloaded dnsmasq." || log "dnsmasq not running yet (OK)."

log "Starting setup display on matrix..."
python3 "$PROJECT_DIR/display/setup/main.py" >> "$LOG" 2>&1 &
DISPLAY_PID=$!
log "Setup display started (pid $DISPLAY_PID)."

log "Starting captive portal on port 80..."
# exec replaces this script with uvicorn — systemd then tracks uvicorn directly.
# The setup display process will be orphaned when uvicorn takes over; systemd
# will clean it up when the service stops.
log "HTTP access logs available via: journalctl -u nuggies-wifi-setup.service -f"
exec python3 -m uvicorn wifi_setup.captive_portal:app \
    --host 0.0.0.0 \
    --port 80 \
    --log-level info
