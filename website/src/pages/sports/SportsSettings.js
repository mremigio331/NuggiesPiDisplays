import React from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  getSportsSettings,
  updateSportsSettings,
  getSportsTeams,
  addFavoriteTeam,
  removeFavoriteTeam,
} from "../../services/API";
import { favoritesForSport } from "../../utility/favorites";
import LeagueLeadersSection from "../../components/sports/LeagueLeadersSection";

// Leagues — sorted alphabetically at render
const SPORTS = [
  { key: "mlb", label: "MLB" },
  { key: "nba", label: "NBA" },
  { key: "wnba", label: "WNBA" },
  { key: "nfl", label: "NFL" },
  { key: "ncaaf", label: "NCAA Football" },
  { key: "nhl", label: "NHL" },
  { key: "pwhl", label: "PWHL" },
  { key: "nwsl", label: "NWSL" },
  { key: "epl", label: "Premier League" },
  { key: "laliga", label: "La Liga" },
  { key: "bundesliga", label: "Bundesliga" },
];

export default function SportsSettings() {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: settings, isLoading } = useQuery({
    queryKey: ["sportsSettings"],
    queryFn: getSportsSettings,
    staleTime: 5 * 60 * 1000,
  });

  const mut = useMutation({
    mutationFn: updateSportsSettings,
    onSuccess: (data) => qc.setQueryData(["sportsSettings"], data),
  });

  const displayMode = settings?.display_mode ?? "focus";
  const gameSeconds = settings?.game_seconds ?? 60;
  const sport = settings?.sport ?? "nba";
  const favTeams = favoritesForSport(settings, sport);

  // Real teams for the selected league, with the ESPN ids favourites are keyed by
  const { data: teamsData, isLoading: teamsLoading } = useQuery({
    queryKey: ["sportsTeams", sport],
    queryFn: () => getSportsTeams(sport),
    staleTime: 24 * 60 * 60 * 1000, // rosters of teams change once a season
  });
  const teamOptions = teamsData?.teams ?? [];

  // Team search — some leagues have hundreds of teams (college football returns
  // ~760), so the picker is searchable. Reset the query when the league changes.
  const [teamSearch, setTeamSearch] = React.useState("");
  React.useEffect(() => setTeamSearch(""), [sport]);

  // How many teams to show before asking the user to search. Favourites are
  // always shown on top of this, so you can still unselect them.
  const TEAM_LIST_CAP = 60;

  const query = teamSearch.trim().toLowerCase();
  const matchesQuery = (team) =>
    !query ||
    [team.name, team.short_name, team.abbreviation]
      .filter(Boolean)
      .some((v) => v.toLowerCase().includes(query));

  const isFav = (team) => favTeams.includes(String(team.id));
  // Favourites first (always visible), then everything matching the search.
  const matchedTeams = teamOptions.filter((t) => matchesQuery(t) && !isFav(t));
  const favoritedTeams = teamOptions.filter(isFav);
  const shownTeams = [...favoritedTeams, ...matchedTeams.slice(0, TEAM_LIST_CAP)];
  const hiddenCount = Math.max(matchedTeams.length - TEAM_LIST_CAP, 0);

  // Favourites are stored per sport, so toggling always writes into this league
  const favMut = useMutation({
    mutationFn: ({ teamId, favorited }) =>
      favorited ? removeFavoriteTeam(teamId, sport) : addFavoriteTeam(teamId, sport),
    onSuccess: (data) => qc.setQueryData(["sportsSettings"], data),
  });

  function toggleTeam(teamId) {
    favMut.mutate({ teamId, favorited: favTeams.includes(String(teamId)) });
  }

  if (isLoading) {
    return (
      <div>
        <div className="m-section-title">Sports Settings</div>
        <div className="m-card" style={{ color: "#aaa" }}>
          Loading…
        </div>
      </div>
    );
  }

  return (
    <div>
      <div
        className="m-section-title"
        style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}
      >
        Sports Settings
        <button
          className="m-btn m-btn-neutral"
          style={{ fontSize: "0.8rem", padding: "2px 10px" }}
          onClick={() => navigate("/sports")}
        >
          ← Back
        </button>
      </div>

      {/* Sport selection — a dropdown keeps all ten leagues from overflowing */}
      <div className="m-card">
        <div className="m-card-title">Sport</div>
        <select
          value={sport}
          disabled={mut.isPending}
          onChange={(e) => mut.mutate({ sport: e.target.value })}
          style={{
            width: "100%",
            boxSizing: "border-box",
            background: "#1a1a1a",
            color: "#fff",
            border: "1px solid #444",
            borderRadius: 6,
            padding: "7px 10px",
            fontSize: "0.9rem",
            fontWeight: 700,
            cursor: "pointer",
            marginBottom: 8,
          }}
        >
          {[...SPORTS]
            .sort((a, b) => a.label.localeCompare(b.label))
            .map(({ key, label }) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
        </select>
        <div className="m-form-desc">
          Switches the matrix display and scoreboard between sports.
        </div>
      </div>

      {/* Display mode */}
      <div className="m-card">
        <div className="m-card-title">Matrix Display Mode</div>
        <div className="m-btn-row" style={{ marginBottom: 10 }}>
          <button
            className={`m-btn ${displayMode === "focus" ? "m-btn-active" : "m-btn-neutral"}`}
            disabled={mut.isPending}
            onClick={() => mut.mutate({ display_mode: "focus" })}
          >
            Focus
          </button>
          <button
            className={`m-btn ${displayMode === "overview" ? "m-btn-active" : "m-btn-neutral"}`}
            disabled={mut.isPending}
            onClick={() => mut.mutate({ display_mode: "overview" })}
          >
            Overview
          </button>
        </div>
        <div className="m-form-desc">
          <strong style={{ color: "#ccc" }}>Focus</strong> — one game at a time with its stat
          screens (like points, assists, rebounds and fouls). Each screen shows once, then the next
          game comes up.
        </div>
        <div className="m-form-desc" style={{ marginTop: 6 }}>
          <strong style={{ color: "#ccc" }}>Overview</strong> — two games at a time, 20 seconds each
          pair, showing just the score and game status. Good for nights with many games.
        </div>
        <div className="m-toggle-row" style={{ marginTop: 10 }}>
          <div className="m-toggle-label">Time per game (Focus)</div>
          <div style={{ display: "flex", gap: 8 }}>
            {[30, 60].map((s) => (
              <button
                key={s}
                className={`m-btn ${gameSeconds === s ? "m-btn-active" : "m-btn-neutral"}`}
                style={{ padding: "3px 12px" }}
                disabled={mut.isPending}
                onClick={() => mut.mutate({ game_seconds: s })}
              >
                {s === 60 ? "1 min" : "30 s"}
              </button>
            ))}
          </div>
        </div>
        <div className="m-form-desc" style={{ marginTop: 6 }}>
          Locking a game from the scoreboard overrides both: the matrix stays on that game, full
          screen, with its stat panels still cycling.
        </div>
      </div>

      {/* Favorite teams — kept per league, so switching sports shows its own picks */}
      <div className="m-card">
        <div className="m-card-title">
          Favorite Teams
          <span style={{ color: "#777", fontWeight: 400, fontSize: "0.75rem" }}>
            {" "}
            · {SPORTS.find((s) => s.key === sport)?.label ?? sport}
          </span>
        </div>
        <div className="m-form-desc" style={{ marginBottom: 10 }}>
          Highlighted on the scoreboard. Tap to toggle. Each league keeps its own list.
        </div>

        {teamsLoading && <div style={{ color: "#888", fontSize: "0.8rem" }}>Loading teams…</div>}
        {!teamsLoading && teamOptions.length === 0 && (
          <div style={{ color: "#888", fontSize: "0.8rem" }}>
            No teams available for this league.
          </div>
        )}

        {!teamsLoading && teamOptions.length > 0 && (
          <input
            type="text"
            value={teamSearch}
            onChange={(e) => setTeamSearch(e.target.value)}
            placeholder={`Search ${teamOptions.length} teams…`}
            style={{
              width: "100%",
              boxSizing: "border-box",
              background: "#1a1a1a",
              color: "#fff",
              border: "1px solid #444",
              borderRadius: 6,
              padding: "7px 10px",
              fontSize: "0.85rem",
              marginBottom: 8,
            }}
          />
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          {shownTeams.map((team) => {
            const selected = favTeams.includes(String(team.id));
            return (
              <button
                key={team.id}
                className={`m-btn ${selected ? "m-btn-active" : "m-btn-neutral"}`}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  textAlign: "left",
                  padding: "8px 12px",
                  fontSize: "0.85rem",
                }}
                disabled={favMut.isPending}
                onClick={() => toggleTeam(team.id)}
              >
                <span>{team.name || team.short_name || team.abbreviation}</span>
                <span style={{ opacity: 0.75, fontSize: "0.9em" }}>
                  {selected ? "★" : team.abbreviation}
                </span>
              </button>
            );
          })}
        </div>

        {!teamsLoading && query && matchedTeams.length === 0 && favoritedTeams.length === 0 && (
          <div style={{ color: "#888", fontSize: "0.8rem", marginTop: 6 }}>
            No teams match “{teamSearch.trim()}”.
          </div>
        )}
        {hiddenCount > 0 && (
          <div style={{ color: "#888", fontSize: "0.75rem", marginTop: 6 }}>
            {hiddenCount} more team{hiddenCount === 1 ? "" : "s"} — refine your search to narrow the
            list.
          </div>
        )}
      </div>

      <LeagueLeadersSection sport={sport} />

      {(mut.isError || favMut.isError) && (
        <div className="m-card" style={{ borderLeft: "3px solid #d9534f" }}>
          <div style={{ color: "#d9534f", fontSize: "0.85rem" }}>Failed to save settings.</div>
        </div>
      )}
    </div>
  );
}
