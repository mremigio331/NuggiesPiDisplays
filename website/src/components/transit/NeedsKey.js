import * as React from "react";
import { useNavigate } from "react-router-dom";

export default function NeedsKey({ what }) {
  const navigate = useNavigate();
  return (
    <div className="m-card" style={{ textAlign: "center", padding: "24px 16px" }}>
      <div style={{ fontSize: "1.6rem", marginBottom: 6 }}>🔑</div>
      <div style={{ fontWeight: 600, marginBottom: 4 }}>Add your {what} in Settings</div>
      <div className="m-form-desc" style={{ marginBottom: 12 }}>
        Nothing loads until a key is saved.
      </div>
      <button className="m-btn m-btn-primary" onClick={() => navigate("/mta/settings")}>
        Open Settings
      </button>
    </div>
  );
}
