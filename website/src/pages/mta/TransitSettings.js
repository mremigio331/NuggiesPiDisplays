import * as React from "react";
import SettingsHeader from "../../components/shared/SettingsHeader";
import LoadingSpinner from "../../components/shared/LoadingSpinner";
import AgencyPicker from "../../components/transit/AgencyPicker";
import RailroadSettings from "../../components/transit/RailroadSettings";
import { RAILROADS } from "../../components/transit/railroads";
import FerrySettings from "../../components/transit/FerrySettings";
import SoundTransitSettings from "../../components/transit/SoundTransitSettings";
import { useTransitSettings } from "../../hooks/useTransit";
import MTASettings from "./MTASettings";

export default function TransitSettings() {
  const { data, isLoading, isError } = useTransitSettings();
  const agency = data?.agency ?? "mta";

  return (
    <div>
      <SettingsHeader title="Transit Settings" backTo="/mta" />
      <div className="m-section-sub" style={{ marginBottom: 12 }}>
        Pick what the display shows, then set it up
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
            <RailroadSettings key={agency} railroad={RAILROADS[agency]} settings={data[agency]} />
          ) : agency === "ferry" ? (
            <FerrySettings ferry={data.ferry} />
          ) : agency === "soundtransit" ? (
            <SoundTransitSettings sound={data.soundtransit} />
          ) : (
            <MTASettings />
          )}
        </>
      )}
    </div>
  );
}
