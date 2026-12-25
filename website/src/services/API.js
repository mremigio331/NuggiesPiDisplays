import axios from "axios";
import { apiEndpoint } from "../configs/apiConfig";

const api = axios.create({ baseURL: `${apiEndpoint}/api` });

const handle = async (promise) => {
  const res = await promise;
  return res.data;
};

// System
export const getSystemStatus = () => handle(api.get("/system/status"));
// Live stats (temp, CPU, memory, disk, uptime, throttling) + the temp log for
// the last `hours` (the Pi saves a reading every 10 minutes, kept 7 days).
export const getSystemHealth = (hours = 24) =>
  handle(api.get("/system/health", { params: { hours } }));
export const startDisplay = () => handle(api.post("/system/display/start"));
export const stopDisplay = () => handle(api.post("/system/display/stop"));
export const switchDisplay = (mode) => handle(api.post("/system/display", { mode }));
export const restartPi = () => handle(api.post("/system/restart"));
export const restartApi = () => handle(api.post("/system/restart-api"));
export const restartDisplay = () => handle(api.post("/system/restart-display"));
export const restartWebsite = () => handle(api.post("/system/restart-website"));
export const factoryReset = () => handle(api.post("/system/factory-reset"));
export const factoryResetWifi = () => handle(api.post("/system/factory-reset-wifi"));
export const getDevMode = () => handle(api.get("/system/dev-mode"));
export const forgetWifi = () => handle(api.post("/system/forget-wifi"));
export const restartWifiService = () => handle(api.post("/system/restart-wifi-service"));
// Force the setup portal to come up on a device that currently reports a
// connection: writes the .force_portal marker and restarts the wifi service
// detached so the setup AP reappears. This is how a connected device is
// reconfigured. See POST /api/system/force-wifi-portal (task 5.1).
export const forceWifiPortal = () => handle(api.post("/system/force-wifi-portal"));
// Trigger an update. With no component (or "all") this is the classic full
// update + reboot. A component ("api"|"display"|"website"|"system") scopes it
// to that part (restarts only the affected service). force=true reinstalls even
// if that part did not change in the pulled range.
export const updateApp = (runSetup = true, component = null, force = false) =>
  api
    .post("/system/update-app", {
      run_setup: runSetup,
      component,
      force,
    })
    .then((res) => res.data)
    .catch((err) => {
      // 409 = an update is already running. That isn't an error for the UI —
      // the body carries the in-flight run_id so we can attach to that run.
      if (err.response && err.response.status === 409) {
        return { ...err.response.data, already_running: true };
      }
      throw err;
    });
// Display schedule: time-of-day mode automation. GET returns
// { enabled, rules:[{time,mode}], modes:[...] }; PUT persists { enabled, rules }.
export const getCycles = () => handle(api.get("/system/cycles"));
export const createCycle = (body) => handle(api.post("/system/cycles", body));
export const updateCycle = (id, body) => handle(api.put(`/system/cycles/${id}`, body));
export const deleteCycle = (id) => handle(api.delete(`/system/cycles/${id}`));
export const startCycle = (id) => handle(api.post(`/system/cycles/${id}/start`));
export const startQuickCycle = (body) => handle(api.post("/system/cycles/quick/start", body));
export const stopCycle = () => handle(api.post("/system/cycles/stop"));
// Timers. Every call returns { now, timers:[{id,label,ends_at,created_at,done}],
// max_count, max_label, max_seconds, snooze_seconds }. ends_at is epoch seconds.
export const getTimers = () => handle(api.get("/timers"));
// body: { label, seconds } counts down; { label, at: "HH:MM" } ends at that clock time.
export const createTimer = (body) => handle(api.post("/timers", body));
export const deleteTimer = (id) => handle(api.delete(`/timers/${id}`));
export const snoozeTimer = (id) => handle(api.post(`/timers/${id}/snooze`));
export const dismissDoneTimers = () => handle(api.post("/timers/dismiss-done"));
export const getSchedule = () => handle(api.get("/system/schedule"));
export const setSchedule = (schedule) => handle(api.put("/system/schedule", schedule));
export const getLogLevel = () => handle(api.get("/system/log-level"));
export const setLogLevel = (log_level) => handle(api.put("/system/log-level", { log_level }));
export const getUpdateStatus = () => handle(api.get("/system/update-status"));
// Release stage this device tracks: { stage: "beta"|"prod", valid: [...] }.
export const getUpdateStage = () => handle(api.get("/system/update-stage"));
export const setUpdateStage = (stage) => handle(api.put("/system/update-stage", { stage }));
export const getDeviceName = () => handle(api.get("/system/device-name"));
export const setDeviceName = (name) => handle(api.put("/system/device-name", { name }));
export const getSystemTimezone = () => handle(api.get("/system/timezone"));
export const setSystemTimezone = (timezone) => handle(api.put("/system/timezone", { timezone }));
// Universal LED brightness (1-100) applied to every display mode.
export const getBrightness = () => handle(api.get("/system/brightness"));
// Accepts a preset name ("full"|"medium"|"low") or a raw 1-100 number.
export const setBrightness = (arg) =>
  handle(
    api.put("/system/brightness", typeof arg === "string" ? { preset: arg } : { brightness: arg })
  );
export const checkUpdate = () => handle(api.post("/system/check-update"));
export const getUpdateLog = (offset = 0, runId = "") =>
  handle(api.get("/system/update-log", { params: { offset, run_id: runId } }));
export const getUserGuide = () => handle(api.get("/system/user-guide"));
export const getLogsList = () => handle(api.get("/system/logs"));
// IP-based geolocation suggestion: { latitude, longitude, city_label, timezone }
export const getGeolocation = () => handle(api.get("/system/geolocate"));

// WiFi — derived device address for the post-reboot / reconnect instructions.
// Returns { configured, connected, ssid, portal_active, hostname, mdns_name, ip }.
// mdns_name is "<hostname>.local"; ip is the device IPv4 (or null). Nothing is
// hardcoded to nuggies — the address follows the device's own hostname.
export const getWifiStatus = () => handle(api.get("/wifi/status"));
export const getLogContent = (key, lines = 200) =>
  api.get(`/system/logs/${key}`, { params: { lines } }).then((r) => r.data);

// MTA — trains
export const getNextFourTrains = () => handle(api.get("/mta/trains/next_four"));

// MTA — configs
export const getMTAConfigs = () => handle(api.get("/mta/configs"));
export const updateMTAConfig = (key, value) => handle(api.put("/mta/configs", { key, value }));

// Transit (one display mode, three agencies). Keys are write-only: the API
// returns has_key and the last 4 characters, never the key itself.
export const getTransitSettings = () => handle(api.get("/mta/transit/settings"));
export const updateTransitAgency = (agency) => handle(api.put("/mta/transit/settings", { agency }));

// Commuter railroads: rr is "metronorth" or "lirr".
export const getRailroadLines = (rr) => handle(api.get(`/mta/transit/${rr}/lines`));
export const getRailroadStations = (rr) => handle(api.get(`/mta/transit/${rr}/stations`));
export const updateRailroadSettings = (rr, body) =>
  handle(api.put(`/mta/transit/${rr}/settings`, body));
export const setRailroadEnabled = (rr, station_id, enabled) =>
  handle(api.put(`/mta/transit/${rr}/enabled`, { station_id, enabled }));
// station_ids omitted = every station.
export const setRailroadEnabledBulk = (rr, enabled, station_ids) =>
  handle(api.put(`/mta/transit/${rr}/enabled/bulk`, { enabled, station_ids }));
export const setRailroadCurrent = (rr, station_id) =>
  handle(api.put(`/mta/transit/${rr}/current`, { station_id }));
export const getRailroadNext = (rr) => handle(api.get(`/mta/transit/${rr}/next`));
export const updateSoundTransitSettings = (body) =>
  handle(api.put("/mta/transit/soundtransit/settings", body));
export const testSoundTransitKey = () => handle(api.post("/mta/transit/soundtransit/test"));
export const getSoundTransitRoutes = () => handle(api.get("/mta/transit/soundtransit/routes"));
export const getSoundTransitRouteStops = (routeId) =>
  handle(api.get(`/mta/transit/soundtransit/routes/${encodeURIComponent(routeId)}/stops`));
export const setSoundTransitStops = (stops) =>
  handle(api.put("/mta/transit/soundtransit/stops", { stops }));
export const setSoundTransitCurrent = (stop_id) =>
  handle(api.put("/mta/transit/soundtransit/current", { stop_id }));
export const getSoundTransitNext = () => handle(api.get("/mta/transit/soundtransit/next"));

export const updateFerrySettings = (body) => handle(api.put("/mta/transit/ferry/settings", body));
export const testFerryKey = () => handle(api.post("/mta/transit/ferry/test"));
export const getFerryVessels = () => handle(api.get("/mta/transit/ferry/vessels"));
export const getFerryTerminals = () => handle(api.get("/mta/transit/ferry/terminals"));
export const getFerrySailings = (terminalId) =>
  handle(api.get(`/mta/transit/ferry/terminals/${encodeURIComponent(terminalId)}/sailings`));

// MTA — stations
export const getAllStations = () => handle(api.get("/mta/stations"));
export const getCurrentStation = () => handle(api.get("/mta/stations/current"));
export const setCurrentStation = (station) => handle(api.put("/mta/stations/current", { station }));
export const getEnabledStations = () => handle(api.get("/mta/stations/enabled"));
export const setStationEnabled = (id, enabled) =>
  handle(api.put(`/mta/stations/${encodeURIComponent(id)}/enabled`, { enabled }));
// station_ids omitted = every station.
export const setStationsEnabled = (enabled, station_ids) =>
  handle(api.put("/mta/stations/enabled", { enabled, station_ids }));

// Stocks
export const getStocksSettings = () => handle(api.get("/stonks/settings"));
export const updateStocksSettings = (body) => handle(api.put("/stonks/settings", body));
export const searchStocks = (q) => handle(api.get("/stonks/search", { params: { q } }));
export const getStockInfo = (symbol) => handle(api.get(`/stonks/${symbol}/info`));
export const getStockChart = (symbol, cycleKey) => handle(api.get(`/stonks/${symbol}/${cycleKey}`));
export const getStockNow = () => handle(api.get("/stonks/now"));
// Jump the display to a specific ticker + chart view once, then resume rotation
export const showStockView = (symbol, cycleKey) =>
  updateStocksSettings({ force_view: `${symbol}:${cycleKey}` });

// Sports
export const getNBAScoreboard = () => handle(api.get("/sports/nba/scoreboard"));
export const getWNBAScoreboard = () => handle(api.get("/sports/wnba/scoreboard"));
export const getMLBScoreboard = () => handle(api.get("/sports/mlb/scoreboard"));
export const getNHLScoreboard = () => handle(api.get("/sports/nhl/scoreboard"));
export const getPWHLScoreboard = () => handle(api.get("/sports/pwhl/scoreboard"));
// Football — one sport per league (nfl, ncaaf, …), same payload shape
export const getFootballScoreboard = (sport = "nfl") =>
  handle(api.get(`/sports/${sport}/scoreboard`));
export const getFootballLeagues = () => handle(api.get("/sports/football/leagues"));
export const getNFLScoreboard = () => getFootballScoreboard("nfl");
export const getNCAAFScoreboard = () => getFootballScoreboard("ncaaf");
// Soccer — one sport per league (nwsl, …), same payload shape
export const getSoccerScoreboard = (sport = "nwsl") =>
  handle(api.get(`/sports/${sport}/scoreboard`));
export const getSoccerLeagues = () => handle(api.get("/sports/soccer/leagues"));
export const getNWSLScoreboard = () => getSoccerScoreboard("nwsl");
export const getEPLScoreboard = () => getSoccerScoreboard("epl");
export const getLaLigaScoreboard = () => getSoccerScoreboard("laliga");
export const getBundesligaScoreboard = () => getSoccerScoreboard("bundesliga");
// Favourites feed — games involving favourited teams across every league.
// Each game carries a `sport` key naming its league.
export const getFavoritesScoreboard = () => handle(api.get("/sports/favorites/scoreboard"));
export const getSportsSettings = () => handle(api.get("/sports/settings"));
export const updateSportsSettings = (body) => handle(api.put("/sports/settings", body));
export const getSportsNow = () => handle(api.get("/sports/now"));
export const getLeagueLeaders = (sport) =>
  handle(api.get("/sports/leaders", { params: { sport } }));
export const showLeaderBoard = (sport, key) =>
  handle(api.put("/sports/leaders/show", { sport, key }));
export const lockLeaderBoard = (sport, key, locked) =>
  handle(api.put("/sports/leaders/lock", { sport, key, locked }));
export const clearLeaderBoardLocks = (sport) =>
  handle(api.delete("/sports/leaders/lock", { params: { sport } }));
export const getLeagueLeaderOptions = () => handle(api.get("/sports/leaders/options"));
export const updateLeagueLeaderSettings = (body) =>
  handle(api.put("/sports/leaders/settings", body));
// Game locks — the matrix cycles through locked games only. Each lock expires
// 24h after it is set; all four calls return the updated sports settings.
// Teams in a league, for the favourite-team picker (sport key encodes the league)
export const getSportsTeams = (sport) => handle(api.get("/sports/teams", { params: { sport } }));
// Favourite teams — per sport, keyed by ESPN team id
export const getSportsFavorites = () => handle(api.get("/sports/favorites"));
export const addFavoriteTeam = (teamId, sport) =>
  handle(api.put(`/sports/favorites/${encodeURIComponent(teamId)}`, { sport }));
export const removeFavoriteTeam = (teamId, sport) =>
  handle(api.delete(`/sports/favorites/${encodeURIComponent(teamId)}`, { params: { sport } }));
export const setFavoriteTeams = (teamIds, sport) =>
  handle(api.put("/sports/favorites", { team_ids: teamIds, sport }));
export const getSportsLocks = () => handle(api.get("/sports/locks"));
export const lockSportsGame = (eventId, sport) =>
  handle(api.put(`/sports/locks/${encodeURIComponent(eventId)}`, { sport }));
export const unlockSportsGame = (eventId) =>
  handle(api.delete(`/sports/locks/${encodeURIComponent(eventId)}`));
export const clearSportsLocks = () => handle(api.delete("/sports/locks"));
// Jump to a game once, then resume the normal rotation
export const showSportsGame = (eventId) => updateSportsSettings({ force_event_id: eventId });

// Clock
export const getClockSettings = () => handle(api.get("/clock/settings"));
export const updateClockSettings = (body) => handle(api.put("/clock/settings", body));
export const getTextSettings = () => handle(api.get("/text/settings"));
export const updateTextSettings = (body) => handle(api.put("/text/settings", body));
export const getClockTimezones = (page = 1, search = "") =>
  handle(api.get("/clock/timezones", { params: { page, search } }));

// Flight: planes near the saved spot. The API calls the ADS-B feeds at most
// once a minute; this just reads its cached answer. A 503 still has a body.
export const getFlightSettings = () => handle(api.get("/flight/settings"));
export const updateFlightSettings = (body) => handle(api.put("/flight/settings", body));
// Airline logo by IATA code (DL, AS), served and cached by the device.
export const flightLogoUrl = (code, size = 64) =>
  `${apiEndpoint}/api/flight/logo/${encodeURIComponent(code)}.png?size=${size}`;
// From/to airports for one plane from the last /nearby answer (by ICAO hex).
export const getFlightRoute = (hex) => handle(api.get("/flight/route", { params: { hex } }));
export const getNearbyFlights = () =>
  api
    .get("/flight/nearby", { validateStatus: (s) => s === 200 || s === 503 })
    .then((res) => res.data);

// Weather
export const getWeatherData = () => handle(api.get("/weather/data"));
export const getWeatherSettings = () => handle(api.get("/weather/settings"));
export const updateWeatherSettings = (body) => handle(api.put("/weather/settings", body));
// Jump the display to one screen once ("current" | "hourly" | "forecast" | "sky"),
// then resume rotation
export const showWeatherView = (view) => updateWeatherSettings({ force_view: view });
// Keep the display on one screen until unlocked; "" unlocks
export const lockWeatherView = (view) => updateWeatherSettings({ locked_view: view });
export const geocodeLocation = (q) => handle(api.get("/weather/geocode", { params: { q } }));

// Baby log. GET returns { now, last:{feed,diaper}, events:[{id,type,at,ounces?}] } newest first.
// POST { type, at?, ounces? }: no `at` logs now; no `ounces` key uses the default.
export const getBabyLog = (limit = 50) => handle(api.get("/baby/log", { params: { limit } }));
export const addBabyLog = (body) => handle(api.post("/baby/log", body));
export const deleteBabyLog = (id) => handle(api.delete(`/baby/log/${id}`));
// PATCH { at?, ounces? }: only the fields sent change; ounces null clears it.
export const editBabyLog = (id, body) => handle(api.patch(`/baby/log/${id}`, body));
export const getBabySettings = () => handle(api.get("/baby/settings"));
export const getBabyAlert = () => handle(api.get("/baby/alert"));
export const ackBabyAlert = () => handle(api.post("/baby/alert/ack"));
export const updateBabySettings = (body) => handle(api.put("/baby/settings", body));

// Device Info: { hostname, mdns_name, ip, stats, settings:{stats,temp_unit} }.
export const getDeviceInfo = () => handle(api.get("/device-info"));
export const updateDeviceInfoSettings = (body) => handle(api.put("/device-info/settings", body));
