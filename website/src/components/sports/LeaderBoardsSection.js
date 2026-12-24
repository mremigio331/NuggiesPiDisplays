import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  clearLeaderBoardLocks,
  getLeagueLeaders,
  lockLeaderBoard,
  showLeaderBoard,
} from "../../services/API";
import GameControls from "./GameControls";

// The league's season leader boards, each with Show (jump the matrix to it for
// 30 s) and Lock (keep it on the matrix, in place of games, until unlocked).
export default function LeaderBoardsSection({ sport, settings, onSettingsSaved }) {
  const qc = useQueryClient();
  const enabled = Boolean(settings?.leaders?.[sport]?.enabled);
  const { data, isLoading } = useQuery({
    queryKey: ["leagueLeaders", sport],
    queryFn: () => getLeagueLeaders(sport),
    enabled,
    staleTime: 5 * 60 * 1000,
    refetchInterval: 5 * 60 * 1000,
  });
  const [open, setOpen] = React.useState(null); // null: open while a board is locked

  const mut = useMutation({
    mutationFn: ({ action, key }) => {
      if (action === "show") return showLeaderBoard(sport, key);
      if (action === "lock") return lockLeaderBoard(sport, key, true);
      if (action === "unlock") return lockLeaderBoard(sport, key, false);
      return clearLeaderBoardLocks(sport);
    },
    onSuccess: (next) => {
      onSettingsSaved(next);
      qc.invalidateQueries({ queryKey: ["sportsSettings"] });
    },
  });

  if (!settings?.leaders?.[sport]) return null; // league without leader boards
  const locked = new Set(
    (settings.locked_leaders ?? []).filter((l) => l.sport === sport).map((l) => l.key)
  );
  const boards = data?.boards ?? [];
  const isOpen = open ?? locked.size > 0;

  return (
    <div style={{ marginBottom: 14 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 6,
        }}
      >
        <div className="m-section-sub" style={{ margin: 0 }}>
          League leaders
          {locked.size > 0 && (
            <span style={{ color: "#2196f3" }}> · {locked.size} locked on the matrix</span>
          )}
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          {locked.size > 0 && (
            <button
              className="m-btn m-btn-neutral"
              style={{ padding: "2px 10px", fontSize: "0.72rem", height: "auto" }}
              disabled={mut.isPending}
              onClick={() => mut.mutate({ action: "clear" })}
            >
              Unlock all
            </button>
          )}
          {enabled && (
            <button
              className="m-btn m-btn-neutral"
              style={{ padding: "2px 10px", fontSize: "0.72rem", height: "auto" }}
              onClick={() => setOpen(!isOpen)}
            >
              {isOpen ? "Hide boards" : "View boards"}
            </button>
          )}
        </div>
      </div>

      {!enabled && (
        <div className="m-card" style={{ color: "#888", fontSize: "0.8rem" }}>
          League leaders are off for this league. Turn them on in Settings.
        </div>
      )}
      {enabled && isOpen && isLoading && (
        <div style={{ color: "#888", fontSize: "0.85rem" }}>Loading…</div>
      )}
      {enabled &&
        isOpen &&
        boards.map((b) => (
          <div key={b.key} className="m-card" style={{ marginBottom: 8, padding: "10px 12px" }}>
            <div className="m-card-title" style={{ marginBottom: 6 }}>
              {b.title}
            </div>
            <GameControls
              isLocked={locked.has(b.key)}
              isOnMatrix={false}
              isPending={mut.isPending}
              onShow={() => mut.mutate({ action: "show", key: b.key })}
              onLock={() => mut.mutate({ action: "lock", key: b.key })}
              onUnlock={() => mut.mutate({ action: "unlock", key: b.key })}
            />
            {b.rows.map((r) => (
              <div
                key={r.rank}
                style={{
                  display: "flex",
                  gap: 8,
                  fontSize: "0.85rem",
                  padding: "2px 0",
                  color: "#c8d8e8",
                }}
              >
                <span style={{ width: 14, color: "#6a7a8a" }}>{r.rank}</span>
                <span style={{ flex: 1 }}>{r.name}</span>
                {r.team && <span style={{ color: "#8ab0e0" }}>{r.team}</span>}
                <span
                  style={{ color: "#ffc800", fontWeight: 700, minWidth: 44, textAlign: "right" }}
                >
                  {r.value}
                </span>
              </div>
            ))}
          </div>
        ))}
    </div>
  );
}
