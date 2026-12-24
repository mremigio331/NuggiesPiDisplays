import * as React from "react";
import { useNavigate } from "react-router-dom";
import SwitchDisplayButton from "../../components/shared/SwitchDisplayButton";
import LoadingSpinner from "../../components/shared/LoadingSpinner";
import AgencyPicker from "../../components/transit/AgencyPicker";
import RailroadView from "../../components/transit/RailroadView";
import { RAILROADS } from "../../components/transit/railroads";
import FerryView from "../../components/transit/FerryView";
import SoundTransitView from "../../components/transit/SoundTransitView";
import { useTransitSettings } from "../../hooks/useTransit";
import MTA from "./MTA";

const ICON_BTN = {
  background: "none",
  border: "none",
  cursor: "pointer",
  fontSize: "1.2rem",
  color: "#5a7a9a",
  padding: "4px 2px",
  lineHeight: 1,
};

// The display mode stays "mta" so saved settings and schedules keep working;
// only the label says Transit.
export default function Transit() {
  const navigate = useNavigate();
  const { data, isLoading, isError } = useTransitSettings();
  const agency = data?.agency ?? "mta";

  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 8,
        }}
      >
        <div className="m-section-title" style={{ margin: 0 }}>
          Transit
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <SwitchDisplayButton mode="mta" />
          <button style={ICON_BTN} aria-label="Settings" onClick={() => navigate("/mta/settings")}>
            ⚙
          </button>
        </div>
      </div>

      {isLoading ? (
        <LoadingSpinner />
      ) : isError ? (
        <div className="m-card" style={{ color: "#e05050" }}>
          Could not load Transit settings.
        </div>
      ) : (
        <>
          <AgencyPicker agency={agency} />
          {RAILROADS[agency] ? (
            <RailroadView key={agency} railroad={RAILROADS[agency]} settings={data[agency]} />
          ) : agency === "ferry" ? (
            <FerryView ferry={data.ferry} />
          ) : agency === "soundtransit" ? (
            <SoundTransitView sound={data.soundtransit} />
          ) : (
            <MTA />
          )}
        </>
      )}
    </div>
  );
}
