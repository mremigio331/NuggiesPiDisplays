# Nuggies Pi Displays

A unified Raspberry Pi RGB LED matrix display system. Switch between an MTA subway departure board and a live stock ticker — all controlled from a responsive web app on your phone or desktop.

---

## Displays

### MTA Subway
Real-time departure times for your chosen NYC subway station, with station cycling and an interactive map to switch stations from the web UI.

| Penn Station | Yankee Stadium |
|:---:|:---:|
| ![Penn Station](Images/Penn_station.jpg) | ![Yankee Stadium](Images/Yankee_stadium.jpg) |

### Stocks
*(photos coming soon)*

---

## Web UI

| Desktop | Mobile |
|:---:|:---:|
| ![Desktop](Images/website.png) | ![Mobile](Images/mobile_website.jpeg) |

### System page

The **System** page manages the device itself:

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
- **Schedule** — run an action automatically at a set time in the device's
  local timezone. Each rule is a time plus one action: **switch mode** (with the
  sports league when the mode is Sports), **power** the display off/on, or set
  **brightness**. Rules are edge-triggered — a rule fires when its time arrives,
  turning the schedule on never moves the display on its own, and a manual
  switch is left alone until the next rule. Backed by `GET/PUT /api/system/schedule`.
- **Restart Pi** — full reboot.
- **Danger Zone** — reset settings, or a full factory reset + WiFi wipe.

---

## Hardware

- Adafruit 64×32 RGB LED matrix (single panel)
- Adafruit RGB Matrix HAT/Bonnet
- Raspberry Pi (tested on Pi 4)
- 2× Adafruit STEMMA tactile buttons (3-wire: signal/3.3V/GND)
- Adafruit Rugged Metal Pushbutton, 16mm 6V RGB momentary (#3350) — power button

### Button Wiring

| | Button 1 (cycle left) | Button 2 (cycle right) |
|---|---|---|
| **White** (signal) | Pin 22 / GPIO 25 | Pin 35 / GPIO 19 |
| **Red** (3.3V) | Pin 17 | Pin 1 |
| **Black** (GND) | Pin 20 | Pin 34 |

**Power button** (switch and RGB LED are separate circuits):

| Tab | Pin / GPIO | Role |
|---|---|---|
| Gold (switch) | Pin 5 / GPIO 3 | Power switch (tap / hold / wake) |
| Gold (switch) | Pin 6 / GND | Switch ground |
| `C+` (LED anode) | Pin 18 / GPIO 24 | Driven HIGH to power the LED |
| `R` | Pin 19 / GPIO 10 | LOW = red on |
| `G` | Pin 21 / GPIO 9 | LOW = green on |
| `B` | Pin 23 / GPIO 11 | LOW = blue on |

See [display/BUTTON_WIRING.md](display/BUTTON_WIRING.md) for the full header map.

### Physical Controls

**Single button:**
- **Button 1 tap** — previous display mode. **Button 1 held 2s** — previous item in the mode.
- **Button 2 tap** — next display mode. **Button 2 held 2s** — next item in the mode.

Items today are the sports leagues in Sports mode (Favorites → MLB → NBA → WNBA →
NFL → NCAAF → NHL → PWHL → …). Other modes have no items yet, so a hold does nothing.

**Both buttons held together** — factory reset, with on-screen feedback:

| Hold duration | Action |
|---|---|
| Released < 10s | Nothing |
| Held ≥ 5s | Display shows a **"FACTORY RESET — Hold Ns"** countdown |
| Held ≥ 10s | Display shows **"FACTORY RESET"** and performs a full factory reset (settings wiped, WiFi forgotten, reboot into setup) |

While both buttons are held, single-button cycling is suppressed so the display
doesn't change underneath you mid-hold.

**Power button:**
- **Tap** — turn the display on/off. The Pi and website stay up.
- **Hold 5s, then let go** — clean shutdown of the Pi. The LED pulses red from 5s.
- **Hold 10s** — restart the Pi. The LED pulses blue at 10s.
- **Tap while the Pi is off** — boots it (GPIO 3 to GND, built into the Pi).

The power button's LED ring shows status:

| Color | Meaning |
|---|---|
| Green | Display on |
| Blue | Display on, and an update is ready (checked hourly) |
| Blue, pulsing | Update or factory reset in progress |
| Red | Display off (Pi still on), or rebooting |
| Red, pulsing | Shutting down |
| White, pulsing | Booting |
| Green, pulsing | WiFi setup mode |
| Dark | Pi fully off |

---

## Setup

```bash
git clone <repo-url> nuggies_pi_displays
cd nuggies_pi_displays
chmod +x setup.sh
./setup.sh
```

`setup.sh` installs system packages, Node.js 22, Python dependencies, builds the RGB matrix library, and configures sudoers for the display processes.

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
├── api/                      # FastAPI backend (port 8000)
│   ├── main.py
│   ├── run_api.sh
│   ├── helpers/              # Settings, logging, process management
│   └── endpoints/            # system/, mta/, stocks/
├── display/                  # LED matrix display processes
│   ├── mta/                  # MTA subway display
│   └── stocks/               # Stock ticker display
└── website/                  # React + Cloudscape web UI (port 8080)
    └── src/
        ├── hooks/            # useQuery data hooks
        ├── pages/            # home, mta, stocks, system
        ├── components/       # Map, train cards, etc.
        └── services/         # Axios API client
```

---

## API

See [api/README.md](api/README.md) for the full endpoint reference.

Interactive docs available at `http://<hostname>.local:8000/docs` (replace `<hostname>` with the
device's hostname — whatever the image was flashed with; use the device's IP address if your client
can't resolve `.local`).
