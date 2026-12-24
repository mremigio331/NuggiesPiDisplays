import React from "react";
import { Routes, Route } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";

import Home from "./pages/home/Home";
import Transit from "./pages/mta/Transit";
import TransitSettings from "./pages/mta/TransitSettings";
import Stocks from "./pages/stocks/Stocks";
import StocksSettings from "./pages/stocks/StocksSettings";
import Clock from "./pages/clock/Clock";
import Cycle from "./pages/cycle/Cycle";
import ClockSettings from "./pages/clock/ClockSettings";
import Flight from "./pages/flight/Flight";
import FlightSettings from "./pages/flight/FlightSettings";
import Text from "./pages/text/Text";
import Baby from "./pages/baby/Baby";
import BabySettings from "./pages/baby/BabySettings";
import DeviceInfo from "./pages/device/DeviceInfo";
import TextSettings from "./pages/text/TextSettings";
import System from "./pages/system/System";
import Logs from "./pages/system/Logs";
import UserGuide from "./pages/system/UserGuide";
import Sports from "./pages/sports/Sports";
import SportsSettings from "./pages/sports/SportsSettings";
import Weather from "./pages/weather/Weather";
import WeatherSettings from "./pages/weather/WeatherSettings";
import WifiSetup from "./pages/wifi-setup/WifiSetup";
import PageNotFound from "./pages/PageNotFound";

export default function NuggiesDisplay() {
  document.title = "Nuggies Display";
  return (
    <AppLayout>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/mta" element={<Transit />} />
        <Route path="/mta/settings" element={<TransitSettings />} />
        <Route path="/stocks" element={<Stocks />} />
        <Route path="/stocks/settings" element={<StocksSettings />} />
        <Route path="/clock" element={<Clock />} />
        <Route path="/cycle" element={<Cycle />} />
        <Route path="/clock/settings" element={<ClockSettings />} />
        <Route path="/flight" element={<Flight />} />
        <Route path="/flight/settings" element={<FlightSettings />} />
        <Route path="/text" element={<Text />} />
        <Route path="/baby" element={<Baby />} />
        <Route path="/baby/settings" element={<BabySettings />} />
        <Route path="/device" element={<DeviceInfo />} />
        <Route path="/text/settings" element={<TextSettings />} />
        <Route path="/sports" element={<Sports />} />
        <Route path="/sports/settings" element={<SportsSettings />} />
        <Route path="/system" element={<System />} />
        <Route path="/system/logs" element={<Logs />} />
        <Route path="/system/user-guide" element={<UserGuide />} />
        <Route path="/weather" element={<Weather />} />
        <Route path="/weather/settings" element={<WeatherSettings />} />
        <Route path="/wifi-setup" element={<WifiSetup />} />
        <Route path="*" element={<PageNotFound />} />
      </Routes>
    </AppLayout>
  );
}
