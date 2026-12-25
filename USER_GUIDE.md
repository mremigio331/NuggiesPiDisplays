# Nuggies Display — User Guide

A Raspberry Pi RGB LED matrix display that shows live information: transit departures, sports scores and league leaders, stocks, weather, nearby planes, a baby feed log, your own text, and a clock. You control it from your phone or browser.

---

## First-Time Setup (WiFi)

When the device has no saved WiFi connection, it starts a temporary hotspot so you can set it up.

1. **On your phone or laptop**, open your WiFi settings and connect to:

   | Field            | Value                                                                                                 |
   | ---------------- | ----------------------------------------------------------------------------------------------------- |
   | **Network name** | `Nuggies-XXXX` (the last 4 characters of the device's MAC address; the LED panel shows the real name) |
   | **Password**     | `SetUpNuggies`                                                                                        |

2. Your device may open the setup page by itself. If not, open a browser and go to **`http://10.42.0.1`** (the setup hotspot's address).

3. **Name your display**, for example `kitchen`. This becomes its address on your network: `kitchen.local`.

4. Pick your home network from the list, enter its password, and tap **Connect**.

5. The page confirms the join and the Pi reboots. After about 30 seconds, reconnect your phone or laptop to your normal WiFi.

6. Open **`<name>.local`** (or `http://<name>.local:8080`) to reach the website.

> **What's `<name>`?** It's the device name you picked in step 3. If you skipped it, the device
> keeps its default name, `nuggies-xxxx` (the same 4 characters as the setup network). You can
> change it later under **System → Advanced → Device Name**. If your phone (some Android devices)
> can't open `.local` names, use the Pi's IP address instead. Find it in your router's device list
> or on the **Device Info** screen.

---

## Connecting to the Website

Once the Pi is on your WiFi:

- Open a browser on any device on the same network.
- Go to **`<name>.local`** (for example `kitchen.local`).

The site works on phones, tablets and desktop browsers.

### Home page and bottom bar

The **Home** page links to every page. Tap the star on a page to add it to the bottom bar.
The bottom bar shows Home plus your starred pages, and scrolls sideways when it's full.
Stars are saved in that browser only, so each phone keeps its own.

---

## Display Modes

| Mode            | What it shows                                                                                 |
| --------------- | --------------------------------------------------------------------------------------------- |
| **Clock**       | The time in one or more time zones, plus any running timers                                   |
| **Flights**     | The closest plane to your spot: airline, flight number, from, to, aircraft and distance flown |
| **Transit**     | Next departures for NYC Subway, Metro-North, LIRR, Washington State Ferries or Sound Transit  |
| **Sports**      | Live, recent and upcoming games, plus league leader boards                                    |
| **Stocks**      | A ticker and chart for your watchlist                                                         |
| **Text**        | Your own message, up to five rows, with a color for each row                                  |
| **Weather**     | Now, Hourly, 5-Day and Sky screens                                                            |
| **Baby**        | Time since the last feed and diaper, and today's ounces                                       |
| **Device Info** | The device name, IP address and two stats you pick                                            |

---

## Switching Modes

### From the website

1. Open the website and go to **System → Display**.
2. Under **Switch Mode**, tap the mode you want.
3. The display switches within a few seconds.

You can also **Turn Off** the display and **Turn On** it again from the same page.

### From the physical buttons

The device has two buttons on the side and a power button:

| Action                                                  | Result                                                     |
| ------------------------------------------------------- | ---------------------------------------------------------- |
| Press **Button 1** (left)                               | Go to the previous display mode                            |
| Press **Button 2** (right)                              | Go to the next display mode                                |
| Hold **Button 1** for 2 seconds                         | Previous item in the mode (in Sports: the previous league) |
| Hold **Button 2** for 2 seconds                         | Next item in the mode (in Sports: the next league)         |
| Press **Button 1** or **Button 2** while an alert shows | Clear that alert (a done timer or an overdue feed)         |
| Tap the **power button**                                | Turn the display on or off                                 |
| Hold the **power button** 5 seconds, then let go        | Shut down (the light pulses red from 5 seconds)            |
| Hold the **power button** 10 seconds                    | Restart (the light pulses blue at 10 seconds)              |
| Tap the **power button** while the Pi is off            | Start the Pi                                               |
| Hold **both buttons** (see below)                       | Factory reset, with on-screen feedback                     |

Only Sports mode has items today. In other modes a 2-second hold does nothing.
A button press also ends a running cycle.

**Holding both buttons together** starts a factory reset, and the display tells
you what is happening:

| How long you hold            | What happens                                                                                              |
| ---------------------------- | --------------------------------------------------------------------------------------------------------- |
| Let go before 10 seconds     | Nothing                                                                                                   |
| Keep holding past ~5 seconds | The screen shows **"FACTORY RESET — Hold Ns"** counting down                                              |
| Keep holding to 10 seconds   | The screen shows **"FACTORY RESET"** and the device performs a full factory reset + WiFi wipe (see below) |

The countdown gives you time to let go if you did not mean to.

> **Note:** Button 1 and Button 2 do nothing while the device is in WiFi setup mode (showing the setup screen on the matrix). The power button still shuts down and restarts.

### The power button light

| Color          | Meaning                                             |
| -------------- | --------------------------------------------------- |
| Green          | Display on                                          |
| Blue           | Display on, and an update is ready                  |
| Blue, pulsing  | Update or factory reset in progress                 |
| Red            | Display off (the Pi is still on), or a failed start |
| Red, pulsing   | Shutting down                                       |
| Green, pulsing | Booting, or WiFi setup mode                         |
| Dark           | Pi fully off                                        |

---

## Clock

Set up the clock on **Clock → Settings**:

- **Timezones** — add as many as you like. The first one is the default. Tap **Make default** on another to move it to the top. Weather screens show the time in the default zone.
- **Display** — 12 or 24 hour, colors (or 🌈 Caitlin Mode) and what the bottom row shows.
- **Show running timers** — show timers in the clock's bottom row.

## Timers

Timers live on the **Clock** page of the website, under the clock preview.

1. Pick **Length** (for example 2 h 0 m) or **Clock time** (for example 4:00 PM).
   A clock time already past today means tomorrow.
2. Type a label, up to 20 characters. It's what the board shows.
3. Tap **Start Timer**. You can have up to 10 timers.

While a timer runs:

- **Clock** mode shows it in the bottom row, like `Tea 3:59`. With several
  running they take turns. Turn this off in Clock settings
  (**Show running timers**).
- **Cancel** on the Clock page removes it.

When a timer ends:

- The board shows **TIME'S UP**, the label and how long ago it ended, with a
  blinking red border. This shows in every mode, and turns the display on if
  it was off.
- It stays until you dismiss it. Press **Button 1** or **Button 2**, or tap
  **Dismiss** on the website (a red banner shows on every other page, and the
  Clock tab reads **Time's up**). Dismissing deletes the timer.
- If several end, the oldest shows first with a count like **1/3**. Each
  button press clears one.
- **+5 min** on the Clock page starts it again for 5 more minutes.
- The power button does not dismiss a timer; it still turns the display on and off.

---

## Baby

The **Baby** page is a feed and diaper log. The Baby screen on the panel switches every
5 seconds between the time and day, and the time since the last feed and diaper. Once a
feed with ounces is logged, a third screen shows today's ounces and diaper count.

### Log a feed or diaper

1. On the **Feed** or **Diaper** card, tap **Log Feed now** or **Log Diaper now**.
2. For a feed, type the ounces first if you like. Leave it empty to log no amount.
3. To log something that already happened, tap **Pick an earlier time**, set the time,
   then tap **Log Feed at this time**. Tap **Use now instead** to go back.

### Fix a log

Under **History**, tap **✎** on a row. Change the time, or a feed's ounces, then tap **Save**.
For example, change a 4 oz feed to 1.5 oz. Tap **✕** to delete a row.

### Baby Settings

| Setting                 | What it does                                                                                          |
| ----------------------- | ----------------------------------------------------------------------------------------------------- |
| **Default feed amount** | Fills in the ounces when you log a feed. Siri and shortcuts use it too. Leave it empty for no amount. |
| **Feed alert**          | Pick hours and minutes, up to 24 hours. Off by default.                                               |

### Feed alert

When the last feed is older than the feed alert time:

- The Baby page shows a red banner, and the Feed card turns red.
- The LED panel shows **FEED TIME** and how long it's been, in every mode, like a done timer. It turns the display on once if it was off.
- The panel alert stays until someone clears it: press **Button 1** or **Button 2**, tap **Got it** on the Baby page, or log a new feed.
- Clearing it only clears it from the panel. The website banner stays until the next feed.
- Each new overdue feed alerts again.

### Siri and shortcuts

Anything that can send a web request can log to the Baby page. Send a `POST` to
`http://<name>.local:8000/api/baby/log` with a body like `{"type": "feed"}` or
`{"type": "diaper"}`. A feed with no `ounces` uses your default feed amount.

---

## Sports

Pick a league on the **Sports** page: MLB, NBA, WNBA, NFL, NCAA Football, NHL, PWHL, NWSL,
Premier League, La Liga, Bundesliga, or **Favorites** (games for your starred teams across
every league).

- **Favorites** — star teams in **Sports → Settings**. Favorites mode shows their live and next games.
- **Show** on a game card puts that game on the panel now.
- **Lock** on a game card keeps that game on the panel. Locks end by themselves after 24 hours. Tap **Unlock**, or **Clear all** in the locked games banner, to end them sooner.
- Upcoming games show team records and season leaders, in your phone's local time, with an ESPN link.
- Live scores refresh every 5 seconds.

### League leader boards

Between games, the panel shows one leader board at a time for 8 seconds: a title plus the
top 3 or 4 teams or players. When there are no games, the boards take turns on their own.
Leader boards work for the NFL, MLB, NBA, WNBA, NHL and PWHL, and are on by default.

On the **Sports** page, under **League leaders**:

- Tap **Show** on a board to put it on the panel now.
- Tap **Lock** to keep the panel on the locked boards. Tap **Unlock all** to go back to normal.

In **Sports → Settings → League Leaders**, turn each league's boards on or off, pick how
many rows each board shows, and turn single boards on or off.

---

## Transit

The **Transit** page has one tab per agency. Pick which one the panel shows.

| Agency                       | Notes                                                                                                                     |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| **NYC Subway**               | Next trains at your station. Pick it from the map or the station list, and turn on station cycling.                       |
| **Metro-North**              | One train at a time, like the Grand Central boards. All stations are on; the panel picks one at random.                   |
| **LIRR**                     | Works like Metro-North. All stations are on; the panel picks one at random.                                               |
| **Washington State Ferries** | Off until you save a WSDOT access code in its settings. Then a live boat map, and boat and terminal screens on the panel. |
| **Sound Transit**            | Off until you save an API key in its settings. Then add the stations you want.                                            |

For Metro-North and LIRR, use **Current Stop → Change** to search for a station, or tap
one on the map. Turn single stations on or off in **Transit → Settings**.

Access codes and API keys are saved on the device only. The website never shows them again.

---

## Weather

The **Weather** page has **Now**, **Hourly**, **5-Day** and **Sky** tabs, one per panel screen.
The Sky screen shows the sun by day and the moon (with its phase) by night, moving over
Mount Rainier, with the current clouds, rain or snow.

- **Show now** jumps the panel to that screen once, then the screens keep rotating.
- **Lock** keeps the panel on that screen until you unlock it or pick a display by hand.

Set your location, units and how long each screen shows in **Weather → Settings**.

---

## Flights

The panel shows the closest plane to your spot, with its airline logo and flight number.
Every 5 seconds it switches between where it left from, where it's going, the aircraft and
the distance flown. Planes with no airline show a plane or helicopter icon.

The **Flights** page has a map of every plane in your radius. Tap a plane for details.

In **Flights → Settings**, set:

- **Your Spot** — by address, lat/lon, a tap on the map, or your detected location.
- **Search Radius** and **Distance Units**.
- **Which Planes** — all planes, or airlines only.

Until a spot is saved, the panel asks you to set one.

---

## Text, Stocks and Device Info

- **Text** — type up to five rows. Pick each row's color, alignment and scroll. The page shows a live preview.
- **Stocks** — set your watchlist and chart ranges.
- **Device Info** — the panel shows the device name, IP address and two stats you pick: temperature, CPU, memory, disk or uptime. The page shows live stats.

---

## Cycles

A cycle shows a list of views in turn, 5 to 60 minutes each. Use the **Cycle** page.

1. Under **Quick cycle**, pick features in order with their options (for example the league, the weather screen, or the stock), then start it.
2. Or save a named cycle under **Saved cycles** and start it any time.
3. A Sports view can pick several leagues. Each one shows for the full view time.

While a cycle runs, the top bar shows **Cycle**. A board button press ends it.
Schedules can start a saved cycle too.

---

## Brightness

You can dim the whole display from **System → Display**. This applies to every mode at once.

Under **Brightness**, pick one:

| Setting    | Brightness     |
| ---------- | -------------- |
| **Full**   | 100% (default) |
| **Medium** | 60%            |
| **Low**    | 25%            |

The display restarts when you change it, so it may go dark for a few seconds.

---

## Time Zone

Set the device's own time zone in **System → Display → Time Zone**. Baby log times, sports
start times, schedules and the weather clock all follow it. It also becomes the clock's
default zone. The display restarts to apply it.

---

## Schedule

The display can change itself at set times. For example: weather in the morning, sports in
the afternoon, and the screen off overnight. Set it up in **System → Schedule**.

Times use the **device's time zone** (see [Time Zone](#time-zone)).

Each rule is a **time**, the **days** it runs, and one **action**:

| Action         | What it does at that time                                                                            |
| -------------- | ---------------------------------------------------------------------------------------------------- |
| **Mode**       | Switches to a display mode. Some modes have an option, like the Sports league or the Transit agency. |
| **Cycle**      | Starts one of your saved cycles.                                                                     |
| **Power**      | Turns the display **Off** or **On**.                                                                 |
| **Brightness** | Sets the brightness (1–100).                                                                         |

To set it up:

1. Open the website and go to **System → Schedule**.
2. Tap **Edit Times**.
3. Tap **Add Time**, pick a time, pick the days (Every day, Weekdays, Weekends or single days), choose the action, and fill in its option.
4. Add as many rules as you like, then tap **Save**.
5. Tap **Schedule Off** to turn the schedule **On**.

How it behaves:

- A rule runs **only when its time arrives**. Turning the schedule on does **not**
  move the display right away. It waits for the next rule time.
- If a rule's time has already passed today, it runs at its next time.
- Rules can share a time on different days.
- You can still switch modes by hand (website or buttons) any time. A manual
  switch stays until the next rule time comes around.
- Turn the whole schedule off with the **Schedule On/Off** button. Your rules
  are kept for next time.

---

## Health

**System → Health** shows live temperature, CPU, memory, storage, uptime and slowdown
stats, and which Pi model it is. Charts show the last 24 hours or 7 days. Stats are saved
every 10 minutes and kept for 7 days.

---

## Settings

Each mode has its own settings page:

- **Clock** — Time zones, 12/24 hour, colors and timers
- **Flights** — Your spot, radius, units and which planes
- **Transit** — The agency, stations, display options and API keys
- **Sports** — League, favorite teams, display mode and leader boards
- **Stocks** — Watchlist and chart ranges
- **Text** — Up to five rows with color and alignment
- **Weather** — Location, units and screen time
- **Baby** — Default feed amount and feed alert
- **Device Info** — The two stats on the panel

---

## Device Name

Change the device's name in **System → Advanced → Device Name**. The new `<name>.local`
address works right away, with no reboot. Open the website at the new address afterward.

---

## Restarting the Pi

If the display freezes or stops responding:

1. Go to **System → Advanced**.
2. Tap **Restart Pi**.
3. Confirm in the dialog.
4. The Pi reboots in about 30 seconds. The display comes back on by itself.

### Restarting a single service

If you'd rather not reboot the whole Pi, restart one piece at a time in the same card:

- **Restart API Service** — the backend that the website and display talk to
  (the website briefly disconnects while it comes back)
- **Restart Display Service** — just the LED matrix process
- **Restart Website Service** — rebuilds or restarts the web UI

---

## Getting Updates

Updates download from the internet and install with no manual steps.

1. Go to **System → Updates**.
2. Tap **Check for Update**.
3. If an update is ready, an **Update Available — Install & Reboot** button appears.
4. (Optional) Expand **"What's included"** to see the changes before you install.
5. Tap the update button and confirm. A progress window shows what the Pi is doing:
   pulling code, installing, rebuilding, then rebooting. The Pi goes offline for
   about a minute. The window shows "reconnecting" until the device is back.

The power button light turns blue when an update is ready. It checks every hour.

> **If the update seems stuck:** the progress window shows the live log. If it
> reports a failure instead of rebooting, note the last few lines. They say which
> step failed.

### Beta updates

Most people should leave this off. Normal updates have been tested and approved for everyone.

To get new features early, turn on **Get beta updates**:

1. Go to **System → Updates**.
2. Turn on the **Get beta updates** switch.
3. Tap **Check for Update**. Your Pi now sees the newest beta build.

Beta builds are newer, so a problem can show up there first. Turn the switch off at any
time to go back to approved updates on your next check.

---

## Resetting Settings

To wipe your settings and start fresh, go to **System → Advanced → Danger Zone**.

### Reset Settings only

**Reset Settings** puts every display setting back to its default. WiFi stays connected and the display stays on.

### Full Factory Reset (wipes WiFi too)

**Factory Reset + WiFi Wipe**:

- Resets all settings
- Deletes the baby log, logs and saved WiFi networks
- Sets the device name back to `nuggies-xxxx`
- Reboots the Pi

After the reboot, set it up again from the `Nuggies-XXXX` hotspot (see [First-Time Setup](#first-time-setup-wifi)).

---

## Troubleshooting

### Can't reach `<name>.local`

- Make sure your phone or laptop is on the **same WiFi network** as the Pi.
- Try `http://<name>.local` (with `http://`, not `https://`).
- Some Android devices can't open `.local` names. Use the Pi's IP address instead. Find it in your router's device list, or switch the panel to **Device Info**.

### Display is blank / frozen

- Go to **System → Display → Turn On** to restart the display.
- Check the power button light (see [The power button light](#the-power-button-light)).
- If the site is also down, unplug the Pi and plug it back in.

### Display shows the wrong mode after reboot

- Go to **System → Display** and tap the mode you want. The Pi starts the last mode on boot.
- Check **System → Schedule**. A rule may have switched it.

### The board shows an alert I can't clear

- **TIME'S UP** is a done timer. **FEED TIME** is an overdue feed. Press **Button 1** or **Button 2**, or clear it on the Clock or Baby page.

### WiFi setup page didn't appear automatically

- After joining `Nuggies-XXXX`, open a browser and go to `http://10.42.0.1`.
- On iOS, you may need to dismiss a "No Internet" warning and type the address yourself.

### Need to move the Pi to a new WiFi network

- Go to **System → Advanced → Danger Zone → Factory Reset + WiFi Wipe**.
- After reboot, join `Nuggies-XXXX` and follow the [First-Time Setup](#first-time-setup-wifi) steps with your new network.
