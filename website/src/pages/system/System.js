import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useSystemStatus } from "../../hooks/useSystemStatus";
import { DISPLAY_MODES, LOG_LEVELS } from "../../constants/display";
import HealthSection from "../../components/system/HealthSection";
import DeviceNameSection from "../../components/system/DeviceNameSection";
import TimezoneSection from "../../components/system/TimezoneSection";
import {
  startDisplay,
  stopDisplay,
  switchDisplay,
  restartPi,
  restartApi,
  restartDisplay,
  restartWebsite,
  factoryReset,
  factoryResetWifi,
  getDevMode,
  forgetWifi,
  updateApp,
  getLogLevel,
  setLogLevel,
  getUpdateStatus,
  checkUpdate,
  getUpdateLog,
  getUpdateStage,
  setUpdateStage,
  getBrightness,
  setBrightness,
  getSchedule,
  setSchedule,
  getWifiStatus,
} from "../../services/API";
import Modal from "../../components/shared/Modal";

const SETUP_AP_PASSWORD = "SetUpNuggies";
// The address a client uses to reach this device WHILE the setup AP/portal is
// up. DNS is hijacked by the portal in that mode, so the .local name will not
// resolve to the setup page — only the fixed portal IP works. This matches the
// address discipline used on the WiFi setup page.
const PORTAL_ADDRESS = "10.42.0.1";

// Pinned brightness presets. The backend accepts any 1-100; the UI offers
// just these three so the control is a simple pick, not a finicky slider.
const BRIGHTNESS_PRESETS = [
  { name: "full", value: 100 },
  { name: "medium", value: 60 },
  { name: "low", value: 25 },
];
// Display labels for preset names (backend sends names; UI titles them).
const PRESET_LABELS = { full: "Full", medium: "Medium", low: "Low" };

// System page tabs. The open tab lives in the URL (?tab=health) so a refresh or
// a shared link lands on the same tab.
const TABS = [
  { key: "display", label: "Display" },
  { key: "schedule", label: "Schedule" },
  { key: "health", label: "Health" },
  { key: "updates", label: "Updates" },
  { key: "advanced", label: "Advanced" },
];

function TabBar({ tab, onChange }) {
  return (
    <div className="m-tabs" role="tablist">
      {TABS.map(({ key, label }) => (
        <button
          key={key}
          role="tab"
          aria-selected={tab === key}
          className={`m-tab ${tab === key ? "m-tab-active" : ""}`}
          onClick={() => onChange(key)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function useSystem() {
  const qc = useQueryClient();
  const { data: status, isLoading } = useSystemStatus();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["systemStatus"] });
  const startMut = useMutation({ mutationFn: startDisplay, onSuccess: invalidate });
  const stopMut = useMutation({ mutationFn: stopDisplay, onSuccess: invalidate });
  const switchMut = useMutation({ mutationFn: (m) => switchDisplay(m), onSuccess: invalidate });
  const restartMut = useMutation({ mutationFn: restartPi });
  const restartApiMut = useMutation({ mutationFn: restartApi });
  const restartDisplayMut = useMutation({ mutationFn: restartDisplay, onSuccess: invalidate });
  const restartWebsiteMut = useMutation({ mutationFn: restartWebsite });
  const factoryResetMut = useMutation({ mutationFn: factoryReset, onSuccess: invalidate });
  const factoryResetWifiMut = useMutation({ mutationFn: factoryResetWifi });
  const forgetWifiMut = useMutation({ mutationFn: forgetWifi });
  // Accepts an optional { component, force }. No args => full update + reboot
  // (classic behaviour). component scopes to one part; force reinstalls anyway.
  const updateAppMut = useMutation({
    mutationFn: (opts = {}) => updateApp(true, opts.component ?? null, opts.force ?? false),
  });
  const { data: updateStatus, isFetching: updateChecking } = useQuery({
    queryKey: ["updateStatus"],
    queryFn: getUpdateStatus,
    staleTime: 3600000,
    retry: false,
  });
  const checkUpdateMut = useMutation({
    mutationFn: checkUpdate,
    onSuccess: (data) => qc.setQueryData(["updateStatus"], data),
  });
  // Release stage (beta/prod) this device tracks. Changing it re-checks updates
  // so the per-component "behind" counts reflect the newly selected stream.
  const { data: stageData } = useQuery({ queryKey: ["updateStage"], queryFn: getUpdateStage });
  const updateStage = stageData?.stage ?? "prod";
  const setStageMut = useMutation({
    mutationFn: (stage) => setUpdateStage(stage),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["updateStage"] });
      checkUpdateMut.mutate();
    },
  });
  // Universal LED brightness (1-100). Applied by the matrix at build time,
  // so saving a new value restarts the display to make it take effect.
  const { data: brightnessData } = useQuery({
    queryKey: ["brightness"],
    queryFn: getBrightness,
  });
  const brightness = brightnessData?.brightness ?? 100;
  const activePreset = brightnessData?.preset ?? null;
  const presets = brightnessData?.presets ?? BRIGHTNESS_PRESETS;
  const setBrightnessMut = useMutation({
    mutationFn: (preset) => setBrightness(preset),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["brightness"] });
      restartDisplayMut.mutate();
    },
  });
  const { data: devConfig } = useQuery({ queryKey: ["devMode"], queryFn: getDevMode });
  const devMode = devConfig?.dev_mode ?? false;
  // Derived device address for the post-reboot "your device is on your network"
  // instruction. mdns_name is "<hostname>.local"; ip is the IPv4 fallback for
  // clients that can't resolve .local. Nothing is hardcoded — a device whose
  // hostname is "nuggies" naturally yields that same .local name (preservation
  // 3.9), because the address comes straight from the API.
  const { data: wifiStatus } = useQuery({ queryKey: ["wifiStatus"], queryFn: getWifiStatus });
  const { data: logLevelData, refetch: refetchLogLevel } = useQuery({
    queryKey: ["logLevel"],
    queryFn: getLogLevel,
  });
  const currentLogLevel = logLevelData?.log_level ?? "INFO";
  const setLogLevelMut = useMutation({
    mutationFn: (level) => setLogLevel(level),
    onSuccess: refetchLogLevel,
  });
  const busy = startMut.isPending || stopMut.isPending || switchMut.isPending;
  const running = status?.running ?? false;
  const mode = status?.active_display ?? "—";
  return {
    isLoading,
    running,
    mode,
    busy,
    startMut,
    stopMut,
    switchMut,
    restartMut,
    restartApiMut,
    restartDisplayMut,
    restartWebsiteMut,
    factoryResetMut,
    factoryResetWifiMut,
    forgetWifiMut,
    updateAppMut,
    updateStatus,
    updateChecking,
    checkUpdateMut,
    updateStage,
    setStageMut,
    brightness,
    activePreset,
    presets,
    setBrightnessMut,
    devMode,
    currentLogLevel,
    setLogLevelMut,
    mdnsName: wifiStatus?.mdns_name ?? null,
    deviceIp: wifiStatus?.ip ?? null,
    // Visible setup-AP SSID, derived server-side from the hostname (never hardcoded).
    setupSsid: wifiStatus?.setup_ssid ?? "NuggiesDisplay",
  };
}

// Renders this device's post-reboot address: <hostname>.local with the IPv4 as
// an explicit fallback for clients that cannot resolve .local. Falls back to
// generic wording while the wifi-status query hasn't resolved or returned null.
function DerivedAddress({ mdnsName, deviceIp }) {
  if (!mdnsName && !deviceIp) {
    return <strong style={{ color: "#fff" }}>your device&apos;s address</strong>;
  }
  return (
    <>
      {mdnsName && <strong style={{ color: "#fff" }}>{mdnsName}</strong>}
      {mdnsName && deviceIp && " "}
      {deviceIp && (
        <span style={{ color: "#aaa" }}>
          (or <strong style={{ color: "#fff" }}>{deviceIp}</strong> if{" "}
          {mdnsName ? mdnsName : "the .local name"} doesn&apos;t resolve)
        </span>
      )}
    </>
  );
}

function formatChecked(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// Order + labels for the per-component update rows. Keys match the API's
// updateStatus.components and setup.sh's --update-<component> flags.
const UPDATE_COMPONENTS = [
  { key: "website", label: "Website" },
  { key: "api", label: "API" },
  { key: "display", label: "Display" },
  { key: "system", label: "System" },
];

// Per-component update controls. Reads updateStatus.components (added by the API)
// and renders one row per component: a badge (up to date / N behind) and, when
// behind, a scoped "Update" button that updates only that part. Always offers a
// "Force full reinstall" that reinstalls everything regardless of the diff.
function ComponentUpdates({ updateStatus, updateAppMut }) {
  const components = updateStatus?.components ?? null;
  const pending = updateAppMut.isPending || updateAppMut.isSuccess;
  // Older API with no per-component data: render nothing (the full button above
  // still works). This keeps the UI functional mid-deploy before the API ships.
  if (!components) return null;

  const behindKeys = UPDATE_COMPONENTS.filter((c) => (components[c.key]?.behind ?? 0) > 0).map(
    (c) => c.key
  );
  const multiple = behindKeys.length > 1;

  return (
    <div
      style={{
        border: "1px solid #333",
        borderRadius: 8,
        padding: "0.5rem 0.65rem",
        margin: "0.25rem 0 0.6rem",
        background: "#161616",
      }}
    >
      <div style={{ color: "#aaa", fontSize: "0.75rem", marginBottom: 6, fontWeight: 600 }}>
        By component
      </div>
      {UPDATE_COMPONENTS.map(({ key, label }) => {
        const behind = components[key]?.behind ?? 0;
        const isBehind = behind > 0;
        return (
          <div
            key={key}
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
              padding: "3px 0",
            }}
          >
            <span style={{ color: "#ddd", fontSize: "0.82rem" }}>
              {label}{" "}
              <span style={{ color: isBehind ? "#f0a800" : "#6a6a6a", fontSize: "0.75rem" }}>
                {isBehind ? `· ${behind} behind` : "· up to date"}
              </span>
            </span>
            <button
              className={isBehind ? "m-btn m-btn-primary" : "m-btn m-btn-neutral"}
              style={{
                padding: "2px 10px",
                fontSize: "0.75rem",
                opacity: isBehind ? 1 : 0.5,
                ...(isBehind ? { background: "#c47d00", borderColor: "#c47d00" } : {}),
              }}
              disabled={!isBehind || pending}
              onClick={() => updateAppMut.mutate({ component: key })}
            >
              Update
            </button>
          </div>
        );
      })}

      {multiple && (
        <div style={{ color: "#f0a800", fontSize: "0.72rem", marginTop: 6, lineHeight: 1.4 }}>
          ⚠️ {behindKeys.length} components changed in this release. Updating one alone can leave
          parts out of sync (e.g. the website calling an API endpoint that isn&apos;t updated yet).
          Updating together is recommended.
        </div>
      )}

      <button
        className="m-btn m-btn-neutral"
        style={{ width: "100%", marginTop: 8, padding: "4px 10px", fontSize: "0.75rem" }}
        disabled={pending}
        onClick={() => updateAppMut.mutate({ component: "all", force: true })}
        title="Pull latest and reinstall every component, even ones that did not change."
      >
        ♻️ Force full reinstall
      </button>
    </div>
  );
}

function UpdateSection({
  updateStatus,
  updateChecking,
  checkUpdateMut,
  updateAppMut,
  updateStage,
  setStageMut,
  onConfirmUpdate,
}) {
  const updateAvailable = updateStatus?.update_available ?? false;
  const commitsBehind = updateStatus?.commits_behind ?? 0;
  const commits = updateStatus?.commits ?? [];
  const lastChecked = formatChecked(updateStatus?.last_checked);
  const checking = updateChecking || checkUpdateMut.isPending;
  const [showCommits, setShowCommits] = React.useState(false);

  return (
    <div>
      {updateStage && (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            marginBottom: "0.6rem",
            padding: "0.4rem 0.55rem",
            border: "1px solid #333",
            borderRadius: 8,
            background: "#161616",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column" }}>
            <span style={{ color: "#ddd", fontSize: "0.78rem", fontWeight: 600 }}>
              Get beta updates
            </span>
            <span style={{ color: "#888", fontSize: "0.68rem" }}>
              Early builds, before they're approved for everyone.
            </span>
          </div>
          <label
            style={{
              marginLeft: "auto",
              display: "inline-flex",
              alignItems: "center",
              cursor: setStageMut.isPending ? "default" : "pointer",
            }}
            title="On = beta (early builds). Off = prod (approved updates only)."
          >
            <input
              type="checkbox"
              checked={updateStage === "beta"}
              disabled={setStageMut.isPending}
              onChange={(e) => setStageMut.mutate(e.target.checked ? "beta" : "prod")}
              style={{ width: 18, height: 18, cursor: "inherit", accentColor: "#2f6f3e" }}
            />
          </label>
        </div>
      )}
      {updateStage === "beta" && (
        <div
          style={{ color: "#f0a800", fontSize: "0.72rem", marginBottom: "0.5rem", lineHeight: 1.4 }}
        >
          You're on <strong>beta</strong> — you get each build right away, before it's approved for
          everyone. Turn this off for approved-only updates.
        </div>
      )}
      {updateAvailable ? (
        <>
          <button
            className="m-btn m-btn-primary"
            style={{
              width: "100%",
              marginBottom: "0.5rem",
              background: "#c47d00",
              borderColor: "#c47d00",
            }}
            onClick={onConfirmUpdate}
            disabled={updateAppMut.isPending || updateAppMut.isSuccess}
          >
            {updateAppMut.isSuccess ? "Rebooting…" : `⬆️ Update Available — Install & Reboot`}
          </button>
          <div style={{ color: "#f0a800", fontSize: "0.8rem", marginBottom: "0.5rem" }}>
            {commitsBehind} commit{commitsBehind !== 1 ? "s" : ""} behind •{" "}
            {updateStatus?.current_sha} → {updateStatus?.latest_sha}
          </div>
          {commits.length > 0 && (
            <div style={{ marginBottom: "0.5rem" }}>
              <button
                type="button"
                onClick={() => setShowCommits((v) => !v)}
                aria-expanded={showCommits}
                style={{
                  background: "none",
                  border: "none",
                  color: "#f0a800",
                  fontSize: "0.8rem",
                  cursor: "pointer",
                  padding: 0,
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                <span
                  style={{
                    display: "inline-block",
                    transform: showCommits ? "rotate(90deg)" : "rotate(0deg)",
                    transition: "transform 0.15s ease",
                  }}
                >
                  ▶
                </span>
                {showCommits ? "Hide" : "What's included"} ({commits.length})
              </button>
              {showCommits && (
                <ul
                  style={{
                    listStyle: "disc",
                    paddingLeft: 22,
                    margin: "0.4rem 0 0",
                    maxHeight: 180,
                    overflowY: "auto",
                    color: "#ddd",
                    fontSize: "0.8rem",
                    lineHeight: 1.6,
                    background: "#1a1a1a",
                    borderRadius: 6,
                    padding: "0.5rem 0.5rem 0.5rem 1.4rem",
                  }}
                >
                  {commits.map((msg, i) => (
                    <li key={i} style={{ wordBreak: "break-word" }}>
                      {msg}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </>
      ) : (
        <button
          className="m-btn m-btn-neutral"
          style={{ width: "100%", marginBottom: "0.5rem", opacity: updateStatus ? 0.6 : 1 }}
          onClick={onConfirmUpdate}
          disabled={updateAppMut.isPending || updateAppMut.isSuccess}
        >
          {updateAppMut.isSuccess ? "Rebooting…" : "⬆️ Update & Reboot"}
        </button>
      )}
      {updateAppMut.isSuccess && (
        <div style={{ color: "#5cb85c", fontSize: "0.8rem", marginBottom: "0.5rem" }}>
          Update started — Pi will reboot shortly.
        </div>
      )}
      <ComponentUpdates updateStatus={updateStatus} updateAppMut={updateAppMut} />
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: "0.25rem" }}>
        <button
          className="m-btn m-btn-neutral"
          style={{ padding: "4px 10px", fontSize: "0.8rem" }}
          disabled={checking}
          onClick={() => checkUpdateMut.mutate()}
        >
          {checking ? "Checking…" : "Check for Update"}
        </button>
        {lastChecked && !checking && (
          <span style={{ color: "#888", fontSize: "0.75rem" }}>
            {updateStatus?.error
              ? "Check failed"
              : updateAvailable
                ? "Update available"
                : "Up to date"}{" "}
            · checked {lastChecked}
          </span>
        )}
      </div>
      <div className="m-form-desc">Pulls latest code from git, re-runs setup, then reboots.</div>
    </div>
  );
}

const UPDATE_LOG_START = "=== NUGGIES UPDATE START ===";
// ---------------------------------------------------------------------------
// LED board mockup animation (shown while the Pi reboots after an update).
// Renders a stylised 64x32 LED matrix and cycles through fake mockups of each
// display mode — clock, MTA, sports, stocks, weather — drawing one in, holding
// ~5s, then picking another at random (never the same twice in a row).
// Pure presentation: no data, no network. It exists to make the reboot wait
// feel intentional instead of broken.
// ---------------------------------------------------------------------------

// The real panel is 64x32. We render each mockup as an SVG on that exact
// viewBox so proportions match the hardware; CSS scales it up crisply.
const LED_W = 64;
const LED_H = 32;

// A tiny 3x5 pixel font would be overkill here — each mockup is hand-placed
// SVG using blocky rects/text so it reads as "LED art" at a glance.
const MOCK_MODES = ["clock", "mta", "sports", "stocks", "weather"];
const MOCK_LABEL = {
  clock: "Clock",
  mta: "MTA",
  sports: "Sports",
  stocks: "Stocks",
  weather: "Weather",
};

function MockClock() {
  return (
    <g fontFamily="monospace" fontWeight="bold" textAnchor="middle">
      <text x="32" y="13" fontSize="11" fill="#ffffff">
        9:41
      </text>
      <text x="32" y="21" fontSize="6" fill="#4fc3f7">
        SUN OCT 25
      </text>
      <text x="32" y="29" fontSize="5" fill="#7cff7c">
        LOS ANGELES
      </text>
    </g>
  );
}

function MockMTA() {
  return (
    <g fontFamily="monospace" fontWeight="bold">
      <circle cx="9" cy="10" r="6" fill="#009e4f" />
      <text x="9" y="13" fontSize="7" fill="#000" textAnchor="middle">
        4
      </text>
      <text x="19" y="9" fontSize="5" fill="#fff">
        YANKEE ST
      </text>
      <text x="19" y="17" fontSize="7" fill="#ffd400">
        3 min
      </text>
      <text x="19" y="27" fontSize="6" fill="#aaa">
        8 min
      </text>
    </g>
  );
}

function MockSports() {
  return (
    <g fontFamily="monospace" fontWeight="bold" textAnchor="middle">
      <text x="16" y="9" fontSize="6" fill="#ff5252">
        LAL
      </text>
      <text x="48" y="9" fontSize="6" fill="#4fc3f7">
        BOS
      </text>
      <text x="32" y="22" fontSize="12" fill="#fff">
        98-95
      </text>
      <text x="32" y="30" fontSize="5" fill="#ffd400">
        Q4 2:11
      </text>
    </g>
  );
}

function MockStocks() {
  return (
    <g fontFamily="monospace" fontWeight="bold">
      <text x="3" y="10" fontSize="7" fill="#fff">
        AAPL
      </text>
      <text x="34" y="10" fontSize="7" fill="#7cff7c">
        +1.8%
      </text>
      {/* little upward chart */}
      <polyline
        points="3,28 14,24 24,26 34,18 44,20 54,12 61,9"
        fill="none"
        stroke="#7cff7c"
        strokeWidth="1.5"
      />
    </g>
  );
}

function MockWeather() {
  return (
    <g fontFamily="monospace" fontWeight="bold">
      {/* sun */}
      <circle cx="13" cy="13" r="6" fill="#ffd400" />
      <text x="30" y="16" fontSize="13" fill="#fff">
        72°
      </text>
      <text x="3" y="29" fontSize="6" fill="#4fc3f7">
        SUNNY · LA
      </text>
    </g>
  );
}

const MOCK_RENDER = {
  clock: MockClock,
  mta: MockMTA,
  sports: MockSports,
  stocks: MockStocks,
  weather: MockWeather,
};

function LedBoardMockup() {
  const [idx, setIdx] = React.useState(() => Math.floor(Math.random() * MOCK_MODES.length));
  // `drawKey` bumps on every switch so the draw-in animation restarts.
  const [drawKey, setDrawKey] = React.useState(0);

  React.useEffect(() => {
    const t = setInterval(() => {
      setIdx((cur) => {
        // Pick a different mode at random (no immediate repeat).
        let next = cur;
        while (next === cur) next = Math.floor(Math.random() * MOCK_MODES.length);
        return next;
      });
      setDrawKey((k) => k + 1);
    }, 5000);
    return () => clearInterval(t);
  }, []);

  const mode = MOCK_MODES[idx];
  const Render = MOCK_RENDER[mode];

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
      <div
        style={{
          // The bezel around the panel.
          background: "#111",
          padding: 10,
          borderRadius: 10,
          boxShadow: "0 0 0 2px #2a2a2a, 0 6px 18px rgba(0,0,0,0.6)",
        }}
      >
        <svg
          key={drawKey}
          viewBox={`0 0 ${LED_W} ${LED_H}`}
          width={256}
          height={128}
          style={{
            display: "block",
            background: "#050505",
            borderRadius: 4,
            imageRendering: "pixelated",
            animation: "ledDrawIn 0.6s ease-out",
          }}
        >
          {/* faint LED grid so it reads as a matrix */}
          <defs>
            <pattern id="ledgrid" width="2" height="2" patternUnits="userSpaceOnUse">
              <rect width="2" height="2" fill="#050505" />
              <circle cx="1" cy="1" r="0.35" fill="#111" />
            </pattern>
          </defs>
          <rect width={LED_W} height={LED_H} fill="url(#ledgrid)" />
          <g style={{ animation: "ledContentFade 0.5s ease-out 0.25s both" }}>
            <Render />
          </g>
        </svg>
      </div>
      <div style={{ color: "#888", fontSize: "0.72rem" }}>
        Preview: <span style={{ color: "#ccc" }}>{MOCK_LABEL[mode]}</span>
      </div>
    </div>
  );
}

const UPDATE_LOG_COMPLETE = "=== NUGGIES UPDATE COMPLETE ===";
const UPDATE_LOG_FAILED = "=== NUGGIES UPDATE FAILED ===";

// Live progress view for an in-flight update. Polls /system/update-log on an
// interval, appending each new chunk. It is reconnect-safe by design: the update
// restarts the API and reboots the Pi mid-run, so poll failures are expected —
// they are shown as "reconnecting" rather than errors, and polling continues
// until the content indicates completion/failure or the user closes the modal.
function UpdateProgressModal({ visible, onClose, runId = "", alreadyRunning = false }) {
  const [lines, setLines] = React.useState("");
  // starting | running | reconnecting | failed | rebooting | complete
  const [phase, setPhase] = React.useState("starting");
  const offsetRef = React.useRef(0);
  const textRef = React.useRef(""); // full accumulated log, for classification
  const matchedRef = React.useRef(false); // have we locked onto THIS run's log yet?
  const preRef = React.useRef(null);

  React.useEffect(() => {
    if (!visible) {
      // Reset for the next run.
      setLines("");
      setPhase("starting");
      offsetRef.current = 0;
      textRef.current = "";
      matchedRef.current = false;
      return undefined;
    }

    let cancelled = false;
    let timer = null;

    // Derive phase from the full accumulated log. A terminal phase
    // (complete/failed) is sticky — once reached we stop polling.
    const classify = (all) => {
      if (all.includes(UPDATE_LOG_FAILED) || all.includes("a password is required")) {
        return "failed";
      }
      if (all.includes(UPDATE_LOG_COMPLETE)) return "complete";
      if (/--reboot requested|Rebooting to apply update|Rebooting Pi/i.test(all)) {
        return "rebooting";
      }
      if (all.includes(UPDATE_LOG_START)) return "running";
      return "starting";
    };

    const poll = async () => {
      try {
        const res = await getUpdateLog(offsetRef.current, runId);
        if (cancelled) return;

        // Only show THIS run. Until the log on disk is our run_id, the file may
        // still hold a PREVIOUS update's output — ignore it and keep showing
        // "starting" so the user never sees the last run before their own.
        // (When runId is empty, res.match is true and we attach to whatever's
        // there — the legacy attach-to-latest behaviour.)
        if (res.exists && res.match) {
          if (!matchedRef.current) {
            // First poll that matched: start fresh from the top of this run.
            matchedRef.current = true;
            offsetRef.current = 0;
            textRef.current = "";
            const full = await getUpdateLog(0, runId);
            if (!cancelled && full.match) {
              textRef.current = full.content || "";
              offsetRef.current = full.offset;
              setLines(textRef.current);
            }
          } else if (res.content) {
            offsetRef.current = res.offset;
            textRef.current += res.content;
            setLines(textRef.current);
          } else {
            offsetRef.current = res.offset;
          }

          const next = classify(textRef.current);
          setPhase(next);
          if (next === "complete" || next === "failed") {
            return; // terminal — stop polling
          }
        } else {
          // Our run hasn't stamped the log yet (the detached setup.sh is still
          // spinning up) — stay in "starting".
          setPhase((p) => (p === "running" || p === "rebooting" ? p : "starting"));
        }
      } catch (e) {
        // Poll failed — the API is almost certainly restarting/rebooting as part
        // of the update. Treat as "reconnecting" unless we already saw a
        // terminal/rebooting state, and keep trying.
        if (!cancelled) {
          setPhase((p) =>
            p === "failed" || p === "complete" || p === "rebooting" ? p : "reconnecting"
          );
        }
      }
      if (!cancelled) timer = setTimeout(poll, 1200);
    };

    poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [visible, runId]);

  // Keep the log scrolled to the bottom as new lines arrive.
  React.useEffect(() => {
    if (preRef.current) preRef.current.scrollTop = preRef.current.scrollHeight;
  }, [lines]);

  const statusLine = {
    starting: { text: "Starting update…", color: "#f0a800" },
    running: { text: "Updating…", color: "#f0a800" },
    reconnecting: { text: "Pi is restarting — reconnecting…", color: "#f0a800" },
    rebooting: {
      text: "Update applied — Pi is rebooting. This page will reconnect shortly.",
      color: "#5cb85c",
    },
    complete: {
      text: "✓ Update complete — you can close this window.",
      color: "#5cb85c",
    },
    failed: { text: "Update failed. See the log below.", color: "#e05050" },
  }[phase];

  const done = phase === "complete" || phase === "failed";

  return (
    <Modal
      visible={visible}
      onDismiss={onClose}
      header={done ? (phase === "complete" ? "Update Complete" : "Update Failed") : "Updating"}
      footer={
        <div className="m-btn-row">
          <button className={`m-btn ${done ? "m-btn-primary" : "m-btn-neutral"}`} onClick={onClose}>
            Close
          </button>
        </div>
      }
    >
      <div style={{ color: statusLine.color, fontSize: "0.9rem", marginBottom: 8 }}>
        {statusLine.text}
      </div>

      {/* While the Pi reboots, fill the wait with the LED board animation. */}
      {(phase === "reconnecting" || phase === "rebooting") && (
        <div style={{ margin: "4px 0 12px" }}>
          <LedBoardMockup />
        </div>
      )}

      {/* On success, prompt a page refresh so the browser loads the new bundle. */}
      {phase === "complete" && (
        <div
          style={{
            margin: "4px 0 12px",
            padding: "0.8rem",
            borderRadius: 6,
            background: "#12301a",
            border: "1px solid #2f7a44",
            color: "#9be7a9",
            fontSize: "0.82rem",
          }}
        >
          The device updated successfully. Refresh this page so it loads the new version.
          <div className="m-btn-row" style={{ marginTop: "0.6rem" }}>
            <button className="m-btn m-btn-primary" onClick={() => window.location.reload()}>
              Refresh Now
            </button>
          </div>
        </div>
      )}

      <pre
        ref={preRef}
        style={{
          background: "#0e0e0e",
          color: "#cfe3cf",
          fontSize: "0.75rem",
          lineHeight: 1.5,
          padding: "0.6rem",
          borderRadius: 6,
          maxHeight: 300,
          overflowY: "auto",
          whiteSpace: "pre-wrap",
          wordBreak: "break-word",
          margin: 0,
        }}
      >
        {lines || "Waiting for output…"}
      </pre>
    </Modal>
  );
}

// Display schedule editor. Rules are { time, action, ... } run at their time in
// the device's OWN local timezone. Edge-triggered: a rule fires when its minute
// arrives; enabling the schedule moves nothing on its own and a manual switch
// is left alone until the next rule. Actions: mode (+ sports league), power
// on/off, brightness.
// Dev-only: preview the reboot loading screen (the LED board animation + the
// success state) without running a real update. Opened from the Dev Mode card.
// Purely visual — it never touches the device or triggers an update.
function LoadingPreviewModal({ visible, onClose }) {
  const [phase, setPhase] = React.useState("reconnecting");

  React.useEffect(() => {
    if (!visible) {
      setPhase("reconnecting");
      return;
    }
    // Demo the flow: ~12s of "rebooting" animation, then the success panel.
    const t = setTimeout(() => setPhase("complete"), 12000);
    return () => clearTimeout(t);
  }, [visible]);

  return (
    <Modal
      visible={visible}
      onDismiss={onClose}
      header="Preview: Loading Screen"
      footer={
        <div className="m-btn-row">
          <button className="m-btn m-btn-primary" onClick={onClose}>
            Close
          </button>
        </div>
      }
    >
      <div style={{ color: "#f0a800", fontSize: "0.9rem", marginBottom: 8 }}>
        {phase === "complete"
          ? "✓ Update complete — (preview)"
          : "Pi is restarting — reconnecting… (preview)"}
      </div>
      {phase !== "complete" ? (
        <div style={{ margin: "4px 0 12px" }}>
          <LedBoardMockup />
        </div>
      ) : (
        <div
          style={{
            margin: "4px 0 12px",
            padding: "0.8rem",
            borderRadius: 6,
            background: "#12301a",
            border: "1px solid #2f7a44",
            color: "#9be7a9",
            fontSize: "0.82rem",
          }}
        >
          This is the success state the real update shows. On a real update a
          <strong> Refresh Now </strong> button appears here to load the new version.
        </div>
      )}
      <div style={{ color: "#666", fontSize: "0.72rem" }}>Preview only — no update is running.</div>
    </Modal>
  );
}

function ScheduleSection() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["schedule"], queryFn: getSchedule });
  const saveMut = useMutation({
    mutationFn: (payload) => setSchedule(payload),
    onSuccess: (saved) => qc.setQueryData(["schedule"], saved),
  });

  const modes = data?.modes ?? ["clock", "flight", "mta", "sports", "stocks", "text", "weather"];
  // mode -> [{key,label}] of that mode's sub-options (e.g. sports leagues),
  // supplied by the backend so the UI never redefines the league list.
  const modeOptions = data?.mode_options ?? {};
  const actions = data?.actions ?? ["mode", "power", "brightness"];
  const powerOptions = data?.power_options ?? ["on", "off"];
  const brightnessCfg = data?.brightness ?? { min: 1, max: 100, presets: [] };
  const enabled = data?.enabled ?? false;
  const rules = data?.rules ?? [];
  const cycles = data?.cycles ?? [];
  // [{key: weekday() number (Mon = 0), label}]. A rule with no `days` runs
  // every day.
  const dayOptions = data?.days ?? [];
  const allDays = dayOptions.map((d) => d.key);
  const daysOf = (r) => (r.days?.length ? r.days : allDays);

  const [draft, setDraft] = React.useState(null);
  // Local editing copy of the rules; seeded from the server, flushed on save.
  const rows = draft ?? rules;

  const beginEdit = () => setDraft(rules.map((r) => ({ ...r })));
  const cancelEdit = () => setDraft(null);
  const editing = draft !== null;

  const addRow = () => {
    const m = modes[0];
    const opts = modeOptions[m] || [];
    setDraft([
      ...(draft ?? []),
      { time: "08:00", action: "mode", mode: m, option: opts.length ? opts[0].key : undefined },
    ]);
  };
  const removeRow = (i) => setDraft(draft.filter((_, idx) => idx !== i));
  const setRow = (i, patch) =>
    setDraft(draft.map((r, idx) => (idx === i ? { ...r, ...patch } : r)));
  // Tap a day to add or drop it. The last day can't be dropped — a rule with no
  // days would never run. All 7 picked is saved as "every day" (no days key).
  const toggleDay = (i, day) => {
    const current = daysOf(draft[i]);
    const next = current.includes(day)
      ? current.filter((d) => d !== day)
      : [...current, day].sort((a, b) => a - b);
    if (next.length === 0) return;
    setRow(i, { days: next.length === allDays.length ? undefined : next });
  };

  // Switching a row's ACTION resets it to that action's sensible defaults, so a
  // stale mode/league/power/brightness can't ride along into the new shape.
  const setRowAction = (i, action) => {
    if (action === "mode") {
      const m = modes[0];
      const opts = modeOptions[m] || [];
      setRow(i, {
        action,
        mode: m,
        option: opts.length ? opts[0].key : undefined,
        power: undefined,
        brightness: undefined,
      });
    } else if (action === "power") {
      setRow(i, {
        action,
        power: "off",
        mode: undefined,
        option: undefined,
        brightness: undefined,
      });
    } else if (action === "cycle") {
      setRow(i, {
        action,
        cycle: cycles[0]?.id,
        mode: undefined,
        option: undefined,
        power: undefined,
        brightness: undefined,
      });
    } else {
      setRow(i, { action, brightness: 25, mode: undefined, option: undefined, power: undefined });
    }
  };
  // Changing a mode row's mode: adopt the new mode's first sub-option if any.
  const setRowMode = (i, mode) => {
    const opts = modeOptions[mode] || [];
    setRow(i, { mode, option: opts.length ? opts[0].key : undefined });
  };

  const saveRules = () => {
    saveMut.mutate({ enabled, rules: draft }, { onSuccess: () => setDraft(null) });
  };
  const toggleEnabled = () => saveMut.mutate({ enabled: !enabled, rules });

  const labelFor = (m) => (DISPLAY_MODES.find((d) => d.key === m) || {}).label || m.toUpperCase();
  const optionLabelFor = (mode, opt) =>
    ((modeOptions[mode] || []).find((o) => o.key === opt) || {}).label || opt;
  const actionLabel = { mode: "Mode", power: "Power", brightness: "Brightness", cycle: "Cycle" };

  // Human summary of a rule for the read-only list.
  const summarize = (r) => {
    const a = r.action || "mode";
    if (a === "power") return `Power ${r.power === "off" ? "Off" : "On"}`;
    if (a === "brightness") return `Brightness ${r.brightness}`;
    if (a === "cycle") return `Cycle · ${cycles.find((c) => c.id === r.cycle)?.name ?? "?"}`;
    return labelFor(r.mode) + (r.option ? ` · ${optionLabelFor(r.mode, r.option)}` : "");
  };
  const summarizeDays = (r) => {
    const days = daysOf(r).join(",");
    if (days === allDays.join(",")) return "Every day";
    if (days === "0,1,2,3,4") return "Weekdays";
    if (days === "5,6") return "Weekends";
    return daysOf(r)
      .map((d) => dayOptions.find((o) => o.key === d)?.label ?? d)
      .join(", ");
  };

  return (
    <div className="m-card">
      <div className="m-card-title">Schedule</div>
      <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: "0.6rem" }}>
        Run an action automatically at a set time on the days you pick, in this device&apos;s local
        time: switch mode, turn the display off/on, or set brightness. Rules fire at their time;
        turning the schedule on does not move anything until the next rule time.
      </div>

      <div className="m-btn-row" style={{ marginBottom: "0.6rem" }}>
        <button
          className={`m-btn ${enabled ? "m-btn-active" : "m-btn-neutral"}`}
          disabled={isLoading || saveMut.isPending || editing}
          onClick={toggleEnabled}
        >
          {enabled ? "Schedule On" : "Schedule Off"}
        </button>
      </div>

      {rows.length === 0 && !editing && (
        <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: "0.6rem" }}>
          No times set yet.
        </div>
      )}

      {rows.map((r, i) =>
        editing ? (
          <div
            key={i}
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 8,
              alignItems: "center",
              marginBottom: 10,
            }}
          >
            <input
              type="time"
              className="m-input"
              value={r.time}
              onChange={(e) => setRow(i, { time: e.target.value })}
              style={{ flex: "0 0 7.5rem" }}
            />
            <select
              className="m-input"
              value={r.action || "mode"}
              onChange={(e) => setRowAction(i, e.target.value)}
              style={{ flex: "0 0 8rem" }}
            >
              {actions
                .filter((a) => a !== "cycle" || cycles.length > 0)
                .map((a) => (
                  <option key={a} value={a}>
                    {actionLabel[a] || a}
                  </option>
                ))}
            </select>

            {(r.action || "mode") === "mode" && (
              <>
                <select
                  className="m-input"
                  value={r.mode}
                  onChange={(e) => setRowMode(i, e.target.value)}
                  style={{ flex: "1 1 8rem" }}
                >
                  {modes.map((m) => (
                    <option key={m} value={m}>
                      {labelFor(m)}
                    </option>
                  ))}
                </select>
                {(modeOptions[r.mode] || []).length > 0 && (
                  <select
                    className="m-input"
                    value={r.option ?? (modeOptions[r.mode][0] || {}).key}
                    onChange={(e) => setRow(i, { option: e.target.value })}
                    style={{ flex: "1 1 8rem" }}
                  >
                    {modeOptions[r.mode].map((o) => (
                      <option key={o.key} value={o.key}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                )}
              </>
            )}

            {r.action === "power" && (
              <select
                className="m-input"
                value={r.power || "off"}
                onChange={(e) => setRow(i, { power: e.target.value })}
                style={{ flex: "1 1 8rem" }}
              >
                {powerOptions.map((p) => (
                  <option key={p} value={p}>
                    {p === "off" ? "Off" : "On"}
                  </option>
                ))}
              </select>
            )}

            {r.action === "cycle" && (
              <select
                className="m-input"
                value={r.cycle}
                onChange={(e) => setRow(i, { cycle: e.target.value })}
                style={{ flex: "1 1 8rem" }}
              >
                {cycles.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            )}

            {r.action === "brightness" && (
              <input
                type="number"
                className="m-input"
                min={brightnessCfg.min}
                max={brightnessCfg.max}
                value={r.brightness ?? 25}
                onChange={(e) => setRow(i, { brightness: Number(e.target.value) })}
                style={{ flex: "1 1 8rem" }}
              />
            )}

            <button
              className="m-btn m-btn-danger"
              onClick={() => removeRow(i)}
              style={{ flex: "0 0 auto" }}
            >
              Remove
            </button>

            {dayOptions.length > 0 && (
              <div style={{ flex: "1 1 100%", display: "flex", flexWrap: "wrap", gap: 6 }}>
                {dayOptions.map((d) => {
                  const on = daysOf(r).includes(d.key);
                  return (
                    <button
                      key={d.key}
                      className={`m-btn ${on ? "m-btn-active" : "m-btn-neutral"}`}
                      style={{
                        flex: "0 0 auto",
                        height: 32,
                        padding: "0 10px",
                        fontSize: "0.72rem",
                      }}
                      aria-pressed={on}
                      onClick={() => toggleDay(i, d.key)}
                    >
                      {d.label}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ) : (
          <div key={i} className="m-status-row" style={{ marginBottom: 4 }}>
            <span className="m-badge m-badge-gray">{r.time}</span>
            <span className="m-badge m-badge-blue">{summarize(r)}</span>
            {dayOptions.length > 0 && (
              <span className="m-badge m-badge-gray">{summarizeDays(r)}</span>
            )}
          </div>
        )
      )}

      <div className="m-btn-row" style={{ marginTop: "0.6rem" }}>
        {editing ? (
          <>
            <button className="m-btn m-btn-neutral" onClick={addRow}>
              Add Time
            </button>
            <button
              className="m-btn m-btn-primary"
              disabled={saveMut.isPending}
              onClick={saveRules}
            >
              Save
            </button>
            <button className="m-btn m-btn-neutral" onClick={cancelEdit}>
              Cancel
            </button>
          </>
        ) : (
          <button className="m-btn m-btn-neutral" disabled={isLoading} onClick={beginEdit}>
            Edit Times
          </button>
        )}
      </div>
    </div>
  );
}

export default function System() {
  const {
    running,
    mode,
    busy,
    isLoading,
    startMut,
    stopMut,
    switchMut,
    restartMut,
    restartApiMut,
    restartDisplayMut,
    restartWebsiteMut,
    factoryResetMut,
    factoryResetWifiMut,
    forgetWifiMut,
    updateAppMut,
    updateStatus,
    updateChecking,
    checkUpdateMut,
    updateStage,
    setStageMut,
    brightness,
    activePreset,
    presets,
    setBrightnessMut,
    devMode,
    currentLogLevel,
    setLogLevelMut,
    mdnsName,
    deviceIp,
    setupSsid,
  } = useSystem();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = TABS.some((t) => t.key === searchParams.get("tab"))
    ? searchParams.get("tab")
    : "display";
  const setTab = (key) => setSearchParams({ tab: key }, { replace: true });
  const [confirmRestart, setConfirmRestart] = React.useState(false);
  const [confirmReset, setConfirmReset] = React.useState(false);
  const [confirmResetWifi, setConfirmResetWifi] = React.useState(false);
  const [confirmForgetWifi, setConfirmForgetWifi] = React.useState(false);
  const [confirmUpdate, setConfirmUpdate] = React.useState(false);
  const [showUpdateProgress, setShowUpdateProgress] = React.useState(false);
  const [showLoadingPreview, setShowLoadingPreview] = React.useState(false);
  const [showResetWifiInstructions, setShowResetWifiInstructions] = React.useState(false);

  return (
    <div>
      <div className="m-section-title">System</div>
      <div className="m-section-sub">Display power and Pi management</div>

      <TabBar tab={tab} onChange={setTab} />

      {tab === "display" && (
        <>
          <div className="m-card">
            <div className="m-card-title">Status</div>
            <div className="m-status-row">
              <span className="m-label">Display</span>
              {isLoading ? (
                <span className="m-badge m-badge-gray">Checking…</span>
              ) : running ? (
                <span className="m-badge m-badge-green">Running</span>
              ) : (
                <span className="m-badge m-badge-red">Stopped</span>
              )}
            </div>
            <div className="m-status-row">
              <span className="m-label">Mode</span>
              <span className="m-badge m-badge-blue">{mode.toUpperCase()}</span>
            </div>
          </div>

          <div className="m-card">
            <div className="m-card-title">Power</div>
            <div className="m-btn-row">
              <button
                className="m-btn m-btn-primary"
                disabled={busy || running}
                onClick={() => startMut.mutate()}
              >
                Turn On
              </button>
              <button
                className="m-btn m-btn-danger"
                disabled={busy || !running}
                onClick={() => stopMut.mutate()}
              >
                Turn Off
              </button>
            </div>
          </div>

          <TimezoneSection />

          <div className="m-card">
            <div className="m-card-title">Switch Mode</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              {DISPLAY_MODES.map(({ key, label }) => (
                <button
                  key={key}
                  className={`m-btn ${mode === key ? "m-btn-active" : "m-btn-neutral"}`}
                  disabled={busy}
                  onClick={() => switchMut.mutate(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="m-card">
            <div className="m-card-title">Brightness</div>
            <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: "0.6rem" }}>
              Dims every display mode. Changing it restarts the display to apply.
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
              {presets.map((preset) => (
                <button
                  key={preset.name}
                  className={`m-btn ${activePreset === preset.name ? "m-btn-active" : "m-btn-neutral"}`}
                  disabled={setBrightnessMut.isPending}
                  onClick={() => setBrightnessMut.mutate(preset.name)}
                >
                  {preset.label ?? PRESET_LABELS[preset.name] ?? preset.name}
                </button>
              ))}
            </div>
            {setBrightnessMut.isPending && (
              <div style={{ color: "#f0a800", fontSize: "0.7rem", marginTop: "0.5rem" }}>
                Applying… the display will restart.
              </div>
            )}
          </div>
        </>
      )}

      {tab === "schedule" && (
        <>
          <ScheduleSection />
        </>
      )}

      {tab === "health" && <HealthSection />}

      {tab === "updates" && (
        <div className="m-card">
          <div className="m-card-title">Updates</div>

          <UpdateSection
            updateStatus={updateStatus}
            updateChecking={updateChecking}
            checkUpdateMut={checkUpdateMut}
            updateAppMut={updateAppMut}
            updateStage={updateStage}
            setStageMut={setStageMut}
            onConfirmUpdate={() => setConfirmUpdate(true)}
          />
        </div>
      )}

      {tab === "advanced" && (
        <>
          <DeviceNameSection />
          <div className="m-card">
            <div className="m-card-title">Restart</div>
            <button
              className="m-btn m-btn-neutral"
              style={{ width: "100%" }}
              onClick={() => setConfirmRestart(true)}
            >
              🔄 Restart Pi
            </button>
            <div className="m-form-desc" style={{ margin: "0.75rem 0" }}>
              Or restart one service without rebooting the whole Pi.
            </div>
            <button
              className="m-btn m-btn-neutral"
              style={{ width: "100%" }}
              disabled={restartApiMut.isPending}
              onClick={() => restartApiMut.mutate()}
            >
              {restartApiMut.isPending ? "Restarting…" : "Restart API Service"}
            </button>
            <button
              className="m-btn m-btn-neutral"
              style={{ width: "100%", marginTop: 8 }}
              disabled={restartDisplayMut.isPending}
              onClick={() => restartDisplayMut.mutate()}
            >
              {restartDisplayMut.isPending ? "Restarting…" : "Restart Display Service"}
            </button>
            <button
              className="m-btn m-btn-neutral"
              style={{ width: "100%", marginTop: 8 }}
              disabled={restartWebsiteMut.isPending}
              onClick={() => restartWebsiteMut.mutate()}
            >
              {restartWebsiteMut.isPending ? "Restarting…" : "Restart Website Service"}
            </button>
            {(restartApiMut.isSuccess ||
              restartDisplayMut.isSuccess ||
              restartWebsiteMut.isSuccess) && (
              <div style={{ color: "#5cb85c", fontSize: "0.8rem", marginTop: 8 }}>
                Restart triggered.
              </div>
            )}
            {(restartApiMut.isError || restartDisplayMut.isError || restartWebsiteMut.isError) && (
              <div style={{ color: "#e05050", fontSize: "0.8rem", marginTop: 8 }}>
                Restart failed. Check the service logs.
              </div>
            )}
          </div>

          <div className="m-card">
            <div className="m-card-title">Log Level</div>
            <div className="m-form-desc" style={{ marginBottom: "0.75rem" }}>
              Controls verbosity for API and display logs. DEBUG logs every request and API call.
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 8 }}>
              {LOG_LEVELS.map((level) => (
                <button
                  key={level}
                  className={`m-btn ${currentLogLevel === level ? "m-btn-active" : "m-btn-neutral"}`}
                  disabled={setLogLevelMut.isPending}
                  onClick={() => setLogLevelMut.mutate(level)}
                >
                  {level}
                </button>
              ))}
            </div>
            <button
              className="m-btn m-btn-neutral"
              style={{ width: "100%", marginTop: "0.75rem" }}
              onClick={() => navigate("/system/logs")}
            >
              📋 View Logs
            </button>
          </div>

          <div className="m-card">
            <div className="m-card-title">Help</div>
            <button
              className="m-btn m-btn-neutral"
              style={{ width: "100%" }}
              onClick={() => navigate("/system/user-guide")}
            >
              📖 User Manual
            </button>
          </div>

          {devMode && (
            <div className="m-card" style={{ borderColor: "#4a3000" }}>
              <div className="m-card-title" style={{ color: "#f0a800" }}>
                Dev Mode
              </div>
              <button
                className="m-btn m-btn-neutral"
                style={{ width: "100%" }}
                disabled={forgetWifiMut.isPending}
                onClick={() => setConfirmForgetWifi(true)}
              >
                {forgetWifiMut.isPending ? "Clearing…" : "Forget WiFi"}
              </button>
              {forgetWifiMut.isSuccess && (
                <div style={{ color: "#5cb85c", fontSize: "0.8rem", marginTop: 8 }}>
                  WiFi cleared. Use Restart Pi to re-run setup.
                </div>
              )}
              <div className="m-form-desc" style={{ marginTop: 8 }}>
                Removes saved WiFi connections and resets the setup flag. Settings untouched. Reboot
                to trigger the captive portal.
              </div>

              <button
                className="m-btn m-btn-neutral"
                style={{ width: "100%", marginTop: 10 }}
                onClick={() => setShowLoadingPreview(true)}
              >
                Preview Loading Screen
              </button>
              <div className="m-form-desc" style={{ marginTop: 8 }}>
                Shows the post-update reboot animation (the LED board cycling through each display)
                without running a real update.
              </div>
            </div>
          )}

          <div className="m-card" style={{ borderColor: "#4a1a1a" }}>
            <div className="m-card-title" style={{ color: "#e05050" }}>
              Danger Zone
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div>
                <button
                  className="m-btn m-btn-danger"
                  style={{ width: "100%" }}
                  onClick={() => setConfirmReset(true)}
                >
                  Reset Settings
                </button>
                <div className="m-form-desc" style={{ marginTop: 6 }}>
                  Restores all settings to factory defaults. WiFi and display stay on.
                </div>
              </div>
              <div>
                <button
                  className="m-btn m-btn-danger"
                  style={{ width: "100%", background: "#5a0a0a" }}
                  onClick={() => setConfirmResetWifi(true)}
                >
                  Factory Reset + WiFi Wipe
                </button>
                <div className="m-form-desc" style={{ marginTop: 6 }}>
                  Resets all settings, removes all saved WiFi networks, and reboots. You'll need to
                  reconnect via the {setupSsid} network.
                </div>
              </div>
            </div>
          </div>
        </>
      )}

      {factoryResetWifiMut.isSuccess && (
        <div
          className="m-card"
          style={{ borderColor: "#4a3000", background: "#1f1a10", marginTop: "0.75rem" }}
        >
          <div className="m-card-title" style={{ color: "#f0a800" }}>
            Reboot in progress
          </div>
          <div style={{ color: "#ddd", fontSize: "0.88rem", lineHeight: 1.7 }}>
            This page will disconnect shortly. Reconnect to <strong>{setupSsid}</strong> and open{" "}
            <strong>http://{PORTAL_ADDRESS}</strong> to continue setup. Once it&apos;s back on your
            network, reach it at <DerivedAddress mdnsName={mdnsName} deviceIp={deviceIp} />.
          </div>
        </div>
      )}

      <Modal
        visible={confirmUpdate}
        onDismiss={() => setConfirmUpdate(false)}
        header="Update & Reboot?"
        footer={
          <div className="m-btn-row">
            <button className="m-btn m-btn-neutral" onClick={() => setConfirmUpdate(false)}>
              Cancel
            </button>
            <button
              className="m-btn m-btn-primary"
              onClick={() => {
                updateAppMut.mutate();
                setConfirmUpdate(false);
                setShowUpdateProgress(true);
              }}
            >
              Update & Reboot
            </button>
          </div>
        }
      >
        <div style={{ color: "#f0a800", fontSize: "0.9rem" }}>
          Pulls the latest code from git, re-runs <strong>setup.sh --update</strong> (reinstall
          deps, rebuild the frontend, reapply permissions), then reboots. The Pi will be offline for
          ~60 seconds.
        </div>
      </Modal>

      <UpdateProgressModal
        visible={showUpdateProgress}
        runId={updateAppMut.data?.run_id ?? ""}
        alreadyRunning={updateAppMut.data?.already_running ?? false}
        onClose={() => setShowUpdateProgress(false)}
      />

      <LoadingPreviewModal
        visible={showLoadingPreview}
        onClose={() => setShowLoadingPreview(false)}
      />

      <Modal
        visible={confirmRestart}
        onDismiss={() => setConfirmRestart(false)}
        header="Restart Raspberry Pi?"
        footer={
          <div className="m-btn-row">
            <button className="m-btn m-btn-neutral" onClick={() => setConfirmRestart(false)}>
              Cancel
            </button>
            <button
              className="m-btn m-btn-danger"
              disabled={restartMut.isPending}
              onClick={() => {
                restartMut.mutate();
                setConfirmRestart(false);
              }}
            >
              {restartMut.isPending ? "Restarting…" : "Restart"}
            </button>
          </div>
        }
      >
        <div style={{ color: "#f0a800", fontSize: "0.9rem" }}>
          The Pi will reboot. Display and API will be offline for ~30 seconds.
        </div>
      </Modal>

      <Modal
        visible={confirmReset}
        onDismiss={() => setConfirmReset(false)}
        header="Reset Settings to Factory Defaults?"
        footer={
          <div className="m-btn-row">
            <button className="m-btn m-btn-neutral" onClick={() => setConfirmReset(false)}>
              Cancel
            </button>
            <button
              className="m-btn m-btn-danger"
              disabled={factoryResetMut.isPending}
              onClick={() => {
                factoryResetMut.mutate();
                setConfirmReset(false);
              }}
            >
              {factoryResetMut.isPending ? "Resetting…" : "Reset Settings"}
            </button>
          </div>
        }
      >
        <div style={{ color: "#f0a800", fontSize: "0.9rem" }}>
          All settings (stocks, weather, clock, MTA) will be wiped and restored to defaults. WiFi
          and the display connection are not affected.
        </div>
      </Modal>

      <Modal
        visible={confirmForgetWifi}
        onDismiss={() => setConfirmForgetWifi(false)}
        header="Forget WiFi?"
        footer={
          <div className="m-btn-row">
            <button className="m-btn m-btn-neutral" onClick={() => setConfirmForgetWifi(false)}>
              Cancel
            </button>
            <button
              className="m-btn m-btn-danger"
              disabled={forgetWifiMut.isPending}
              onClick={() => {
                forgetWifiMut.mutate();
                setConfirmForgetWifi(false);
              }}
            >
              Forget WiFi
            </button>
          </div>
        }
      >
        <div style={{ color: "#f0a800", fontSize: "0.9rem" }}>
          Saved WiFi connections will be removed and the setup flag cleared. Your settings stay
          intact. Use Restart Pi afterward to re-run the captive portal.
        </div>
      </Modal>

      <Modal
        visible={confirmResetWifi}
        onDismiss={() => setConfirmResetWifi(false)}
        header="Full Factory Reset?"
        footer={
          <div className="m-btn-row">
            <button className="m-btn m-btn-neutral" onClick={() => setConfirmResetWifi(false)}>
              Cancel
            </button>
            <button
              className="m-btn m-btn-danger"
              style={{ background: "#5a0a0a" }}
              disabled={factoryResetWifiMut.isPending}
              onClick={() => {
                factoryResetWifiMut.mutate(undefined, {
                  onSuccess: () => {
                    setConfirmResetWifi(false);
                    setShowResetWifiInstructions(true);
                  },
                  onError: () => {
                    setConfirmResetWifi(false);
                  },
                });
              }}
            >
              {factoryResetWifiMut.isPending ? "Wiping…" : "Factory Reset"}
            </button>
          </div>
        }
      >
        <div style={{ color: "#e05050", fontSize: "0.9rem", marginBottom: 8 }}>This will:</div>
        <ul
          style={{
            color: "#f0a800",
            fontSize: "0.85rem",
            paddingLeft: 18,
            margin: 0,
            lineHeight: 1.8,
          }}
        >
          <li>Reset all settings to factory defaults</li>
          <li>Remove all saved WiFi networks</li>
          <li>Reboot the Pi</li>
        </ul>
        <div style={{ color: "#aaa", fontSize: "0.8rem", marginTop: 10 }}>
          After reboot, connect to the <strong style={{ color: "#fff" }}>{setupSsid}</strong> WiFi
          network to reconfigure.
        </div>
      </Modal>

      <Modal
        visible={showResetWifiInstructions}
        onDismiss={() => setShowResetWifiInstructions(false)}
        header="Factory Reset Started"
        footer={
          <div className="m-btn-row">
            <button
              className="m-btn m-btn-primary"
              onClick={() => setShowResetWifiInstructions(false)}
            >
              Got It
            </button>
          </div>
        }
      >
        <div style={{ color: "#e05050", fontSize: "0.9rem", marginBottom: 8 }}>
          The Pi is rebooting now. This page will lose connection.
        </div>
        <ol
          style={{
            color: "#f0a800",
            fontSize: "0.85rem",
            paddingLeft: 18,
            margin: 0,
            lineHeight: 1.8,
          }}
        >
          <li>Open your phone/laptop WiFi list</li>
          <li>
            Join <strong style={{ color: "#fff" }}>{setupSsid}</strong>
          </li>
          <li>
            Password: <strong style={{ color: "#fff" }}>{SETUP_AP_PASSWORD}</strong>
          </li>
          <li>
            Open <strong style={{ color: "#fff" }}>http://{PORTAL_ADDRESS}</strong> to reconfigure
            WiFi
          </li>
        </ol>
        <div style={{ color: "#aaa", fontSize: "0.8rem", marginTop: 10, lineHeight: 1.7 }}>
          Once it&apos;s back on your network, reach it at{" "}
          <DerivedAddress mdnsName={mdnsName} deviceIp={deviceIp} />.
        </div>
      </Modal>
    </div>
  );
}
