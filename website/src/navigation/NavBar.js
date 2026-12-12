import * as React from "react";
import { StatusIndicator, TopNavigation } from "@cloudscape-design/components";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { useApiCheck } from "../providers/APICheckProvider";
import { useSystemStatus } from "../hooks/useSystemStatus";
import { getUpdateStatus } from "../services/API";

export default function NavBar() {
  const navigate = useNavigate();
  const { apiCheckState } = useApiCheck();
  const { data: updateStatus } = useQuery({
    queryKey: ["updateStatus"],
    queryFn: getUpdateStatus,
    staleTime: 3600000,
    retry: false,
  });
  const updateAvailable = updateStatus?.update_available ?? false;
  const { data: status } = useSystemStatus({ refetchInterval: 10000 });

  return (
    <TopNavigation
      identity={{
        href: "/",
        title: status?.cycle_name ? "Nuggies Display · Cycle" : "Nuggies Display",
        onFollow: (e) => {
          e.preventDefault();
          navigate("/");
        },
      }}
      utilities={[
        {
          type: "menu-dropdown",
          text: "Pages",
          iconName: "menu",
          items: [
            { id: "mta", text: "Transit" },
            { id: "sports", text: "Sports" },
            { id: "stocks", text: "Stocks" },
            { id: "weather", text: "Weather" },
            { id: "flight", text: "Flights" },
            { id: "clock", text: "Clock" },
            { id: "text", text: "Text" },
          ],
          onItemClick: ({ detail }) => {
            const routes = {
              mta: "/mta",
              sports: "/sports",
              stocks: "/stocks",
              weather: "/weather",
              flight: "/flight",
              clock: "/clock",
              text: "/text",
            };
            if (routes[detail.id]) navigate(routes[detail.id]);
          },
        },
        {
          type: "menu-dropdown",
          iconName: "status-info",
          ariaLabel: "API status",
          title: "API",
          items: [{ id: "api-status", text: <ApiStatus retries={apiCheckState.apiRetries} /> }],
        },
        {
          type: "button",
          iconName: "settings",
          ariaLabel: "System",
          title: "System",
          badge: updateAvailable,
          onClick: () => navigate("/system"),
        },
      ]}
    />
  );
}

function ApiStatus({ retries }) {
  if (retries === 0) return <StatusIndicator>Connected</StatusIndicator>;
  if (retries < 5) return <StatusIndicator type="warning">Degraded</StatusIndicator>;
  return <StatusIndicator type="error">Unreachable</StatusIndicator>;
}
