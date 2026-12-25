# Nuggies Pi Displays

A Raspberry Pi RGB LED matrix display system with nine display modes, all controlled from a web app on your phone or desktop. See the [User Guide](USER_GUIDE.md) for how to use each one.

---

## Displays

| Mode            | What it shows                                                                               | Data source                                                       |
| --------------- | ------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| **Clock**       | Time in one or more time zones, running timers, full-screen TIME'S UP alerts                | Device clock                                                      |
| **Flights**     | Closest plane to a saved spot: airline logo, flight number, route, aircraft, distance flown | adsb.lol, adsb.fi, OpenSky (no key)                               |
| **Transit**     | NYC Subway, Metro-North, LIRR, Washington State Ferries, Sound Transit                      | MTA GTFS feeds (no key), WSDOT (access code), Sound Transit (key) |
| **Sports**      | Live, past and upcoming games, favorites, game locks, league leader boards                  | ESPN, HockeyTech (PWHL leaders)                                   |
| **Stocks**      | Ticker and charts for a watchlist                                                           | Yahoo Finance                                                     |
| **Text**        | Up to five rows with per-row color, alignment and scroll                                    | Settings                                                          |
| **Weather**     | Now, Hourly, 5-Day and an animated Sky screen                                               | Open-Meteo                                                        |
| **Baby**        | Time since the last feed and diaper, today's ounces, an overdue-feed alert                  | Local log                                                         |
| **Device Info** | Device name, IP and two chosen stats                                                        | The Pi                                                            |

Leagues: MLB, NBA, WNBA, NFL, NCAA Football, NHL, PWHL, NWSL, Premier League, La Liga,
Bundesliga and Favorites. Leader boards cover the NFL, MLB, NBA, WNBA, NHL and PWHL.

|               Penn Station               |                Yankee Stadium                |
| :--------------------------------------: | :------------------------------------------: |
| ![Penn Station](Images/Penn_station.jpg) | ![Yankee Stadium](Images/Yankee_stadium.jpg) |

### Alerts

Two alerts take over the panel in every mode and turn the display on if it was off:

| Alert         | Shows                                                | Cleared by                                              |
| ------------- | ---------------------------------------------------- | ------------------------------------------------------- |
| **TIME'S UP** | A done timer                                         | Button 1/2, **Dismiss** on the website                  |
| **FEED TIME** | The last feed is older than the Baby feed alert time | Button 1/2, **Got it** on the Baby page, logging a feed |

Served by `GET /api/system/display-overlay`. A set overlay (factory reset) wins, then a
done timer, then an overdue feed.

---

## Web UI

|            Desktop             |                Mobile                 |
| :----------------------------: | :-----------------------------------: |
| ![Desktop](Images/website.png) | ![Mobile](Images/mobile_website.jpeg) |

### System page

The **Home** page links to every page. Each browser can star pages for the bottom bar.
The **Cycle** page runs a list of views, 5 to 60 minutes each, as a quick cycle or a saved one.

The **System** page manages the device itself, in five tabs:

| Tab          | What's on it                                                                   |
| ------------ | ------------------------------------------------------------------------------ |
| **Display**  | Status, Turn On/Off, **Time Zone**, Switch Mode, **Brightness**                |
| **Schedule** | Time-of-day rules                                                              |
| **Health**   | Live temp, CPU, memory, storage, uptime and slowdown stats, with 24h/7d charts |
| **Updates**  | Check for and install updates, beta channel switch                             |
| **Advanced** | Device Name, restarts, log level, logs, User Manual, Danger Zone               |

- **Update & Reboot** — pulls the latest code, re-runs `setup.sh --update`, and
  reboots. When an update is available, expand **"What's included"** to see the
  commit messages that will be applied before you install. During the update a
  modal streams live progress from the Pi (and detects the mid-update reboot,
  showing a "reconnecting" state until the device returns).
- **Restart Services** — restart the API, display, or website service
  individually without rebooting the whole Pi.
- **Brightness** — a universal Full / Medium / Low control that dims every
  display mode at once (100 / 60 / 25%). The preset values are owned by the
  API; changing it restarts the display to apply.
- **Time Zone** — runs `timedatectl set-timezone` on the Pi (the only command
  `setup.sh` grants for it), makes the zone the clock's default and restarts the
  display. Baby log times, sports start times, schedules and the weather clock follow it.
- **Schedule** — run an action automatically at a set time and on chosen days of
  the week, in the device's time zone. Each rule is a time plus one action:
  **switch mode** (with an option such as the sports league or transit agency),
  start a **cycle**, **power** the display off/on, or set **brightness**. Rules
  are edge-triggered — a rule fires when its time arrives, turning the schedule
  on never moves the display on its own, and a manual switch is left alone until
  the next rule. Backed by `GET/PUT /api/system/schedule`.
- **Device Name** — sets the hostname and `<name>.local` address right away, with no reboot.
- **Restart Pi** — full reboot.
- **Danger Zone** — reset settings, or a full factory reset + WiFi wipe. The full
  reset also wipes logs, the baby log and caches, and sets the name back to `nuggies-<xxxx>`.

### First-time setup

With no saved WiFi, the Pi starts a hotspot named `Nuggies-<last 4 of MAC>` (password
in `wifi_ap.yaml`) with a captive portal at `http://10.42.0.1`. The user names the
display there, and the name becomes `<name>.local` once the WiFi join is verified.

---

## Hardware

- Adafruit 64×32 RGB LED matrix (single panel)
- Adafruit RGB Matrix HAT/Bonnet
- Raspberry Pi (tested on Pi 4)
- 2× Adafruit STEMMA tactile buttons (3-wire: signal/3.3V/GND)
- Adafruit Rugged Metal Pushbutton, 16mm 6V RGB momentary (#3350) — power button

### Button Wiring

|                    | Button 1 (cycle left) | Button 2 (cycle right) |
| ------------------ | --------------------- | ---------------------- |
| **White** (signal) | Pin 22 / GPIO 25      | Pin 35 / GPIO 19       |
| **Red** (3.3V)     | Pin 17                | Pin 1                  |
| **Black** (GND)    | Pin 20                | Pin 34                 |

**Power button** (switch and RGB LED are separate circuits):

| Tab              | Pin / GPIO       | Role                             |
| ---------------- | ---------------- | -------------------------------- |
| Gold (switch)    | Pin 5 / GPIO 3   | Power switch (tap / hold / wake) |
| Gold (switch)    | Pin 6 / GND      | Switch ground                    |
| `C+` (LED anode) | Pin 18 / GPIO 24 | Driven HIGH to power the LED     |
| `R`              | Pin 19 / GPIO 10 | LOW = red on                     |
| `G`              | Pin 21 / GPIO 9  | LOW = green on                   |
| `B`              | Pin 23 / GPIO 11 | LOW = blue on                    |

See [display/BUTTON_WIRING.md](display/BUTTON_WIRING.md) for the full header map.

### Physical Controls

**Single button:**

- **Button 1 tap** — previous display mode. **Button 1 held 2s** — previous item in the mode.
- **Button 2 tap** — next display mode. **Button 2 held 2s** — next item in the mode.

Items today are the sports leagues in Sports mode (Favorites → MLB → NBA → WNBA →
NFL → NCAAF → NHL → PWHL → …). Other modes have no items yet, so a hold does nothing.

**Both buttons held together** — factory reset, with on-screen feedback:

| Hold duration  | Action                                                                                                                  |
| -------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Released < 10s | Nothing                                                                                                                 |
| Held ≥ 5s      | Display shows a **"FACTORY RESET — Hold Ns"** countdown                                                                 |
| Held ≥ 10s     | Display shows **"FACTORY RESET"** and performs a full factory reset (settings wiped, WiFi forgotten, reboot into setup) |

While both buttons are held, single-button cycling is suppressed so the display
doesn't change underneath you mid-hold.

**Power button:**

- **Tap** — turn the display on/off. The Pi and website stay up.
- **Hold 5s, then let go** — clean shutdown of the Pi. The LED pulses red from 5s.
- **Hold 10s** — restart the Pi. The LED pulses blue at 10s.
- **Tap while the Pi is off** — boots it (GPIO 3 to GND, built into the Pi).

The power button's LED ring shows status:

| Color          | Meaning                                             |
| -------------- | --------------------------------------------------- |
| Green          | Display on                                          |
| Blue           | Display on, and an update is ready (checked hourly) |
| Blue, pulsing  | Update, update reboot or factory reset in progress  |
| Red            | Display off (Pi still on), or a failed start        |
| Red, pulsing   | Shutting down                                       |
| Green, pulsing | Booting, or WiFi setup mode                         |
| Dark           | Pi fully off                                        |

A Button 1 or 2 tap while an alert shows clears the alert instead of changing
mode. Any button press ends a running cycle.

---

## Setup

```bash
git clone <repo-url> nuggies_pi_displays
cd nuggies_pi_displays
chmod +x setup.sh
./setup.sh
```

`setup.sh` installs system packages, Node.js 22, Python dependencies, builds the RGB matrix library, and configures sudoers for the display processes, the device rename and `timedatectl set-timezone`. On Pis under 1 GB of RAM it builds the LED library one job at a time with a temporary 1 GB swap file.

```bash
./setup.sh --update             # what Update & Reboot runs
./setup.sh --branch NAME        # install or update from a test branch, not the beta/prod tag
```

---

## Running

### Option 1 — Development (screen sessions)

Runs the API with hot-reload and the website dev server in named `screen` windows. Good for active development.

```bash
# Start API in a screen session
screen -S nuggies-api -dm bash -c 'cd /home/pi/nuggies_pi_displays/api && python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload'

# Start website dev server in a screen session
screen -S nuggies-web -dm bash -c 'cd /home/pi/nuggies_pi_displays/website && npm start'
```

Attach to a session to see logs:

```bash
screen -r nuggies-api   # Ctrl+A then D to detach
screen -r nuggies-web
```

List all sessions:

```bash
screen -ls
```

Kill a session:

```bash
screen -S nuggies-api -X quit
screen -S nuggies-web -X quit
```

---

### Option 2 — Production (systemd services)

Registers the API and website as systemd services that start on boot and automatically restart on failure.

**1. Create the API service:**

```bash
sudo tee /etc/systemd/system/nuggies-api.service > /dev/null <<EOF
[Unit]
Description=Nuggies Display API
After=network.target

[Service]
User=pi
WorkingDirectory=/home/pi/nuggies_pi_displays/api
ExecStart=python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

**2. Create the website service:**

```bash
sudo tee /etc/systemd/system/nuggies-web.service > /dev/null <<EOF
[Unit]
Description=Nuggies Display Website
After=network.target nuggies-api.service

[Service]
User=pi
WorkingDirectory=/home/pi/nuggies_pi_displays/website
ExecStart=npm run build && npx serve -s dist -l 8080
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

**3. Enable and start:**

```bash
sudo systemctl daemon-reload
sudo systemctl enable nuggies-api nuggies-web
sudo systemctl start nuggies-api nuggies-web
```

**Check status / logs:**

```bash
sudo systemctl status nuggies-api
sudo systemctl status nuggies-web

sudo journalctl -u nuggies-api -f
sudo journalctl -u nuggies-web -f
```

**Stop / disable:**

```bash
sudo systemctl stop nuggies-api nuggies-web
sudo systemctl disable nuggies-api nuggies-web
```

### Option 3 — Emulator on a Mac (no Pi)

Runs the API, website and display in a Raspberry Pi OS (arm64) container, with
a live LED panel page and emulated buttons. Needs Docker Desktop.

```bash
./emulator/run.sh            # build on first run, start, open the panel page
./emulator/run.sh --rebuild  # after changing requirements or package-lock
./emulator/run.sh --shell    # shell inside the running emulator
```

Ports are bound to 127.0.0.1 only. See [emulator/README.md](emulator/README.md).

---

## Project Structure

```
nuggies_pi_displays/
├── setup.sh                  # Full install script
├── requirements-api.txt
├── requirements-display.txt
├── wifi_ap.yaml              # Setup hotspot password and address
├── api/                      # FastAPI backend (port 8000)
│   ├── main.py
│   ├── run_api.sh
│   ├── helpers/              # Settings, buttons, timers, schedule, baby log, process management
│   └── endpoints/            # baby/, clock/, device_info/, flight/, mta/ (transit),
│                             # sports/, stonks/, system/, text/, timers/, weather/
├── display/                  # LED matrix display processes
│   ├── overlay.py            # TIME'S UP / FEED TIME / factory reset takeovers
│   └── baby/ clock/ device/ flight/ mta/ sports/ stocks/ text/ weather/ setup/
├── wifi_setup/               # Setup hotspot, captive portal, device naming
├── scripts/                  # Boot LED, WiFi checks, railroad station builder
├── emulator/                 # Mac emulator (Docker, Pi OS arm64)
└── website/                  # React web UI (port 8080)
    └── src/
        ├── hooks/            # useQuery data hooks
        ├── pages/            # home, clock, flight, mta (transit), sports, stocks,
        │                     # text, weather, baby, device, cycle, system, wifi-setup
        ├── components/       # Maps, game cards, transit views, system sections
        ├── navigation/       # Top bar and starred bottom bar
        └── services/         # Axios API client
```

---

## API

See [api/README.md](api/README.md) for the full endpoint reference.

Interactive docs available at `http://<hostname>.local:8000/docs` (replace `<hostname>` with the
device's hostname — whatever the image was flashed with; use the device's IP address if your client
can't resolve `.local`).
