// The MTA commuter railroads. Each uses the same pages, keyed by `key`, which
// is also the agency key and the API path (/mta/transit/<key>/...).
export const RAILROADS = {
  metronorth: {
    key: "metronorth",
    label: "Metro-North",
    center: { lat: 40.752998, lon: -73.977056 }, // Grand Central
  },
  lirr: {
    key: "lirr",
    label: "LIRR",
    center: { lat: 40.750638, lon: -73.993899 }, // Penn Station
  },
};
