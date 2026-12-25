# Nuggies Display API

FastAPI backend serving the RGB LED matrix display system. Manages display processes, settings, timers, schedules and the baby log, and proxies data from ESPN, HockeyTech, Yahoo Finance, MTA GTFS feeds, Washington State Ferries, Sound Transit, ADS-B feeds and Open-Meteo.

**Base URL:** `http://<hostname>.local:8000/api` — `<hostname>` is the device name (picked at first
setup or under System → Advanced → Device Name); use the device's IP address if your client can't
resolve `.local`.

---

## Endpoints

### System

| Method   | Path                              | Description                                                                                   |
| -------- | --------------------------------- | --------------------------------------------------------------------------------------------- |
| `GET`    | `/system/status`                  | Display state, active mode and running cycle                                                  |
| `POST`   | `/system/display`                 | Switch display mode                                                                           |
| `POST`   | `/system/display/start`           | Start the active display                                                                      |
| `POST`   | `/system/display/stop`            | Stop the active display                                                                       |
| `GET`    | `/system/display-overlay`         | Current full-screen overlay: a set overlay, else a done timer, else an overdue feed (or null) |
| `POST`   | `/system/display-overlay`         | Set or clear the full-screen overlay                                                          |
| `GET`    | `/system/brightness`              | Universal brightness plus the named presets                                                   |
| `PUT`    | `/system/brightness`              | Set brightness by preset name or raw value                                                    |
| `GET`    | `/system/schedule`                | Schedule rules and on/off state                                                               |
| `PUT`    | `/system/schedule`                | Replace the schedule                                                                          |
| `GET`    | `/system/cycles`                  | Saved cycles                                                                                  |
| `POST`   | `/system/cycles`                  | Create a cycle                                                                                |
| `PUT`    | `/system/cycles/{cycle_id}`       | Update a cycle                                                                                |
| `DELETE` | `/system/cycles/{cycle_id}`       | Delete a cycle                                                                                |
| `POST`   | `/system/cycles/{cycle_id}/start` | Start a saved cycle                                                                           |
| `POST`   | `/system/cycles/quick/start`      | Start an unsaved cycle (replaces the last quick cycle)                                        |
| `POST`   | `/system/cycles/stop`             | Stop the running cycle                                                                        |
| `GET`    | `/system/timezone`                | Device time zone                                                                              |
| `PUT`    | `/system/timezone`                | Set the device time zone (`timedatectl`), make it the clock default, restart the display      |
| `GET`    | `/system/device-name`             | Device name (also its `<name>.local` address)                                                 |
| `PUT`    | `/system/device-name`             | Rename the device; the new `.local` works right away                                          |
| `GET`    | `/system/health`                  | Live device stats plus logged history (query: `?hours=24`)                                    |
| `GET`    | `/system/geolocate`               | Suggest location + timezone from IP                                                           |
| `POST`   | `/system/restart`                 | Reboot the Pi                                                                                 |
| `POST`   | `/system/restart-api`             | Restart the API process                                                                       |
| `POST`   | `/system/restart-display`         | Restart the active display process                                                            |
| `POST`   | `/system/restart-website`         | Rebuild (prod) or restart (dev) the website                                                   |
| `POST`   | `/system/update-app`              | Pull latest code, re-run the updater, reboot                                                  |
| `WS`     | `/system/update`                  | Stream `setup.sh --update` output                                                             |
| `GET`    | `/system/update-log`              | Update log bytes from an offset, for polling                                                  |
| `GET`    | `/system/update-status`           | Cached update check result                                                                    |
| `POST`   | `/system/check-update`            | Trigger an update check                                                                       |
| `GET`    | `/system/update-stage`            | Release stage this device tracks (`beta` or `prod`)                                           |
| `PUT`    | `/system/update-stage`            | Switch between `beta` and `prod`                                                              |
| `POST`   | `/system/factory-reset`           | Reset settings + pull latest + re-setup                                                       |
| `POST`   | `/system/factory-reset-wifi`      | Full reset + wipe WiFi + reboot                                                               |
| `POST`   | `/system/forget-wifi`             | Clear saved WiFi connections                                                                  |
| `POST`   | `/system/force-wifi-portal`       | Bring up the WiFi setup portal                                                                |
| `POST`   | `/system/restart-wifi-service`    | Restart captive portal service                                                                |
| `GET`    | `/system/log-level`               | Current log level                                                                             |
| `PUT`    | `/system/log-level`               | Set log level (DEBUG/INFO/WARNING/ERROR)                                                      |
| `GET`    | `/system/logs`                    | List available log files                                                                      |
| `GET`    | `/system/logs/{log_key}`          | Tail a log file (query: `?lines=100`)                                                         |
| `GET`    | `/system/dev-mode`                | Check if dev mode is active                                                                   |
| `GET`    | `/system/user-guide`              | `USER_GUIDE.md` for the website's User Manual page                                            |

### WiFi Setup

| Method | Path             | Description                            |
| ------ | ---------------- | -------------------------------------- |
| `GET`  | `/wifi/status`   | WiFi status plus this device's address |
| `GET`  | `/wifi/networks` | Nearby networks for the setup flow     |

### Timers

| Method   | Path                        | Description                                                   |
| -------- | --------------------------- | ------------------------------------------------------------- |
| `GET`    | `/timers`                   | All timers (running and done)                                 |
| `POST`   | `/timers`                   | Start a timer by length or clock time (up to 10)              |
| `DELETE` | `/timers/{timer_id}`        | Cancel or dismiss a timer                                     |
| `POST`   | `/timers/{timer_id}/snooze` | Start a done timer again (default 5 minutes, body: `seconds`) |
| `POST`   | `/timers/dismiss-done`      | Dismiss every done timer                                      |

### Clock

| Method | Path               | Description              |
| ------ | ------------------ | ------------------------ |
| `GET`  | `/clock/settings`  | Clock display settings   |
| `PUT`  | `/clock/settings`  | Update clock settings    |
| `GET`  | `/clock/timezones` | Searchable timezone list |
| `WS`   | `/clock/ws`        | Real-time clock updates  |

### Flights

| Method | Path                      | Description                                                            |
| ------ | ------------------------- | ---------------------------------------------------------------------- |
| `GET`  | `/flight/settings`        | Spot, radius, units, airlines only                                     |
| `PUT`  | `/flight/settings`        | Update flight settings                                                 |
| `GET`  | `/flight/nearby`          | Planes around the saved spot, nearest first                            |
| `GET`  | `/flight/route`           | From/to airports for a plane in the last `/nearby` answer, by ICAO hex |
| `GET`  | `/flight/logo/{code}.png` | Airline logo by IATA code (query: `?size=16`, 32 or 64)                |

### Transit — NYC Subway

| Method | Path                                 | Description                         |
| ------ | ------------------------------------ | ----------------------------------- |
| `GET`  | `/mta/trains/next_four`              | Next 4 trains at current station    |
| `GET`  | `/mta/trains/all_data`               | Full train data for current station |
| `GET`  | `/mta/configs`                       | MTA display settings                |
| `PUT`  | `/mta/configs`                       | Update an MTA config key            |
| `GET`  | `/mta/stations`                      | All available stations              |
| `GET`  | `/mta/stations/current`              | Currently displayed station         |
| `PUT`  | `/mta/stations/current`              | Set current station                 |
| `GET`  | `/mta/stations/enabled`              | Stations enabled for cycling        |
| `PUT`  | `/mta/stations/{station_id}/enabled` | Toggle station enabled              |
| `PUT`  | `/mta/stations/force_change`         | Force immediate station change      |

### Transit — Agencies

`{railroad}` is `metronorth` or `lirr`. Both use the MTA's live feed with no key.

| Method | Path                                                  | Description                                                                  |
| ------ | ----------------------------------------------------- | ---------------------------------------------------------------------------- |
| `GET`  | `/mta/transit/settings`                               | Active agency and each agency's settings (keys and codes are never returned) |
| `PUT`  | `/mta/transit/settings`                               | Set the active agency                                                        |
| `GET`  | `/mta/transit/{railroad}/stations`                    | Every station with its lines and location                                    |
| `GET`  | `/mta/transit/{railroad}/lines`                       | Each line's path, for the map                                                |
| `GET`  | `/mta/transit/{railroad}/next`                        | Next trains at the current stop (`status`: ok / no_station / unreachable)    |
| `PUT`  | `/mta/transit/{railroad}/current`                     | Set the current stop                                                         |
| `PUT`  | `/mta/transit/{railroad}/enabled`                     | Turn one station on or off for random cycling                                |
| `PUT`  | `/mta/transit/{railroad}/settings`                    | Update display options                                                       |
| `GET`  | `/mta/transit/ferry/terminals`                        | Washington State Ferries terminals                                           |
| `GET`  | `/mta/transit/ferry/terminals/{terminal_id}/sailings` | Next sailings at a terminal                                                  |
| `GET`  | `/mta/transit/ferry/vessels`                          | Live boat positions                                                          |
| `GET`  | `/mta/transit/ferry/now`                              | What the display shows right now                                             |
| `PUT`  | `/mta/transit/ferry/current`                          | Set the current terminal or boat                                             |
| `PUT`  | `/mta/transit/ferry/settings`                         | Update ferry settings (and WSDOT access code)                                |
| `POST` | `/mta/transit/ferry/test`                             | Test the WSDOT access code                                                   |
| `GET`  | `/mta/transit/soundtransit/routes`                    | Sound Transit routes                                                         |
| `GET`  | `/mta/transit/soundtransit/routes/{route_id}/stops`   | Stops on a route                                                             |
| `PUT`  | `/mta/transit/soundtransit/stops`                     | Set the saved stations                                                       |
| `PUT`  | `/mta/transit/soundtransit/current`                   | Set the current stop                                                         |
| `GET`  | `/mta/transit/soundtransit/next`                      | Next arrivals (`status`: ok / no_key / no_stop / bad_key / unreachable)      |
| `PUT`  | `/mta/transit/soundtransit/settings`                  | Update Sound Transit settings (and API key)                                  |
| `POST` | `/mta/transit/soundtransit/test`                      | Test the Sound Transit API key                                               |

### Sports

`{league}` is one of `nba`, `wnba`, `mlb`, `nhl`, `pwhl`, `nfl`, `ncaaf`, `nwsl`, `epl`, `laliga`, `bundesliga`.

| Method   | Path                                  | Description                                                                             |
| -------- | ------------------------------------- | --------------------------------------------------------------------------------------- |
| `GET`    | `/sports/settings`                    | Sports display settings                                                                 |
| `PUT`    | `/sports/settings`                    | Update sport, league, display mode, etc.                                                |
| `GET`    | `/sports/now`                         | Currently displayed game(s) or leader board on matrix                                   |
| `GET`    | `/sports/teams`                       | Teams in a league (query: `?sport=nfl`)                                                 |
| `GET`    | `/sports/{league}/scoreboard`         | Today's games                                                                           |
| `GET`    | `/sports/{league}/game/{event_id}`    | Game details (box score, stats, scoring)                                                |
| `GET`    | `/sports/upcoming/{sport}/{event_id}` | Records and season leaders for an upcoming game                                         |
| `GET`    | `/sports/football/leagues`            | Available football leagues (NFL, NCAAF, …)                                              |
| `GET`    | `/sports/soccer/leagues`              | Available soccer leagues                                                                |
| `GET`    | `/sports/favorites`                   | Favourite team ids, keyed by sport                                                      |
| `PUT`    | `/sports/favorites`                   | Replace one sport's favourites                                                          |
| `PUT`    | `/sports/favorites/{team_id}`         | Favourite a team (query/body: `sport`)                                                  |
| `DELETE` | `/sports/favorites/{team_id}`         | Unfavourite a team                                                                      |
| `GET`    | `/sports/favorites/scoreboard`        | Games involving favourited teams across all leagues (each game tagged with its `sport`) |
| `GET`    | `/sports/locks`                       | Locked games (expired locks excluded)                                                   |
| `PUT`    | `/sports/locks/{event_id}`            | Lock a game to the matrix for 24h                                                       |
| `DELETE` | `/sports/locks/{event_id}`            | Unlock a game                                                                           |
| `DELETE` | `/sports/locks`                       | Unlock all games                                                                        |
| `GET`    | `/sports/leaders`                     | League leader boards (query: `?sport=nfl`)                                              |
| `GET`    | `/sports/leaders/options`             | Leader board choices per league                                                         |
| `PUT`    | `/sports/leaders/settings`            | Per-league switch, rows per board, switch per board                                     |
| `PUT`    | `/sports/leaders/show`                | Show one board on the matrix now (body: `sport`, `key`)                                 |
| `PUT`    | `/sports/leaders/lock`                | Lock or unlock one board (body: `sport`, `key`, `locked`)                               |
| `DELETE` | `/sports/leaders/lock`                | Clear a league's board locks (query: `?sport=nfl`)                                      |

### Stocks

| Method | Path                           | Description                            |
| ------ | ------------------------------ | -------------------------------------- |
| `GET`  | `/stonks/settings`             | Stock display settings                 |
| `PUT`  | `/stonks/settings`             | Update stock settings                  |
| `GET`  | `/stonks/search`               | Search tickers (query: `?q=AAPL`)      |
| `GET`  | `/stonks/{symbol}/info`        | Stock info (name, price, change)       |
| `GET`  | `/stonks/{symbol}/{cycle_key}` | Chart data (intraday/6month/ytd/1year) |
| `GET`  | `/stonks/now`                  | Currently displayed stock/cycle        |
| `PUT`  | `/stonks/now`                  | Set current stock/cycle on matrix      |

### Text

| Method | Path             | Description                           |
| ------ | ---------------- | ------------------------------------- |
| `GET`  | `/text/settings` | Rows, colors, alignment, scroll speed |
| `PUT`  | `/text/settings` | Update text settings                  |
| `WS`   | `/text/ws`       | Live text updates                     |

### Weather

| Method | Path                | Description                                           |
| ------ | ------------------- | ----------------------------------------------------- |
| `GET`  | `/weather/settings` | Weather display settings (including screen show/lock) |
| `PUT`  | `/weather/settings` | Update weather settings                               |
| `GET`  | `/weather/data`     | Current + forecast weather data                       |
| `GET`  | `/weather/geocode`  | Geocode a city name                                   |

### Baby

| Method   | Path                   | Description                                                                                                                    |
| -------- | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `GET`    | `/baby/log`            | Recent events, last feed and diaper, today's totals (query: `?limit=50`)                                                       |
| `POST`   | `/baby/log`            | Log `{type: "feed" \| "diaper", at?, ounces?, show_seconds?}`. A feed with no `ounces` uses the default; `null` logs no amount |
| `PATCH`  | `/baby/log/{event_id}` | Change `at` and/or a feed's `ounces`; only fields sent change                                                                  |
| `DELETE` | `/baby/log/{event_id}` | Delete an event                                                                                                                |
| `GET`    | `/baby/settings`       | `default_ounces`, `feed_alert_seconds`                                                                                         |
| `PUT`    | `/baby/settings`       | Update only the keys sent; `null` clears one. `feed_alert_seconds` is 1 to 86400                                               |
| `GET`    | `/baby/alert`          | The overdue feed (with `acked`), or null                                                                                       |
| `POST`   | `/baby/alert/ack`      | Clear the overdue-feed alert from the LED panel                                                                                |

### Device Info

| Method | Path                    | Description                                                        |
| ------ | ----------------------- | ------------------------------------------------------------------ |
| `GET`  | `/device-info`          | Name, `.local` address, IP and live stats, plus the panel settings |
| `GET`  | `/device-info/settings` | The two stats shown on the panel                                   |
| `PUT`  | `/device-info/settings` | Update the panel stats                                             |

### Health

| Method | Path      | Description      |
| ------ | --------- | ---------------- |
| `GET`  | `/health` | API health check |

---

## Running

```bash
cd api
python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive docs at `http://localhost:8000/docs`.
