import React, {useState, useEffect} from "react";
import { fetchUsersAdmin } from "../api";

export default function Admin(){
  const [users, setUsers] = useState([]);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => { loadUsers(); }, []);

  async function loadUsers(){
    setLoading(true);
    setMsg("");
    try {
      const list = await fetchUsersAdmin();
      setUsers(Array.isArray(list) ? list : []);
      if (!list?.length) setMsg("No users found.");
    } catch (e) {
      console.error(e);
      try {
        const detail = typeof e?.message === "string" ? JSON.parse(e.message) : null;
        if (detail?.detail === "Admin only") {
          setMsg("Insufficient permissions.");
        } else {
          setMsg("Failed to load users.");
        }
      } catch {
        setMsg("Failed to load users.");
      }
    } finally {
      setLoading(false);
    }
  }



  return (
    <div className="page">
      <h2>Admin</h2>

      {msg && <div className="subtext" style={{ marginBottom: 12 }}>{msg}</div>}

      <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
        <button className="btn-primary" onClick={loadUsers} disabled={loading}>Reload Users</button>
      </div>

      <div className="rec-list">
        {users.map(u => (
          <div key={u.id} className="rec-card">
            <div className="rec-body">
              <h4 className="rec-title">{u.name || "(No name)"}</h4>
              <div className="subtext">{u.email}</div>
              <div className="kpis">
                <span className="kpi">Role: {u.role}</span>
                {u.created_at ? (<span className="kpi">Joined: {new Date(u.created_at).toLocaleDateString()}</span>) : null}
              </div>
            </div>
          </div>
        ))}
        {!users.length && <div className="subtext">No users or insufficient permissions.</div>}
      </div>
    </div>
  );
}
