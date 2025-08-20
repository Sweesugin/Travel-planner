import React, { useEffect, useState } from "react";
import axios from "axios";
import { API_URL } from "../App";

export default function Experiences() {
  const [files, setFiles] = useState([]);
  const [destination, setDestination] = useState("");
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  const [myExperiences, setMyExperiences] = useState([]);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    loadMine();
    // eslint-disable-next-line
  }, []);

  async function loadMine() {
    const token = localStorage.getItem("token");
    if (!token) return;
    try {
      const res = await axios.get(API_URL + "/experiences/user", {
        headers: { Authorization: `Bearer ${token}` },
      });
      const list = Array.isArray(res.data) ? res.data : [];
      // Strong de-duplication by user_id + destination_id + normalized text
      const map = new Map();
      for (const x of list) {
        const key = [
          String(x.user_id || "").trim().toLowerCase(),
          String(x.destination_id || "").trim().toLowerCase(),
          String(x.text || "").trim().toLowerCase(),
        ].join("|");
        const prev = map.get(key);
        const dt = (v) => (v?.created_at ? new Date(v.created_at).getTime() : 0);
        if (!prev || dt(x) > dt(prev)) map.set(key, x);
      }
      const uniq = Array.from(map.values());
      setMyExperiences(uniq);
    } catch (e) {
      // ignore
    }
  }

  async function submit(e) {
    e.preventDefault();
    const token = localStorage.getItem("token");
    if (!token) {
      setMsg("Login required");
      return;
    }
    if (!destination.trim()) {
      setMsg("Destination ID required");
      return;
    }
    if (!text.trim()) {
      setMsg("Story required");
      return;
    }

    const form = new FormData();
    form.append("destination_id", destination.trim());
    form.append("text", text.trim());
    if (Array.isArray(files)) {
      for (let i = 0; i < files.length; i++) form.append("files", files[i]);
    }

    try {
      setUploading(true);
      await axios.post(API_URL + "/experiences", form, {
        headers: { Authorization: `Bearer ${token}` },
      });
      setMsg("Saved");
      setDestination("");
      setText("");
      setFiles([]);
      await loadMine();
    } catch (e) {
      const resp = e?.response;
      setMsg(`Upload failed${resp ? `: ${resp.status} ${resp.statusText}` : ""}`);
    } finally {
      setUploading(false);
    }
  }

  const API_BASE = API_URL.replace("/api", "");

  return (
    <div className="page">
      <h2>Share My Experience</h2>

      <form onSubmit={submit} className="left-pane" style={{ maxWidth: 680 }}>
        <div className="field">
          <label className="label">Destination ID</label>
          <input
            className="input"
            placeholder="e.g. 102"
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
          />
        </div>

        <div className="field">
          <label className="label">Story</label>
          <textarea
            className="input"
            rows={4}
            placeholder="Tell about your trip"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </div>

        <div className="field">
          <label className="label">Photos</label>
          <input
            type="file"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
          />
        </div>

        <button type="submit" className="btn-primary" disabled={uploading}>
          {uploading ? "Uploading..." : "Upload"}
        </button>
        {!!msg && <div className="subtext" style={{ marginTop: 8 }}>{msg}</div>}
      </form>

      <h3 style={{ marginTop: 20 }}>My Experiences</h3>
      <div className="rec-list" style={{display:'flex',flexDirection:'column',gap:18,maxHeight:'70vh',overflowY:'auto',paddingRight:8}}>
        {myExperiences.length === 0 ? (
          <div>No experiences found.</div>
        ) : (
          myExperiences.map((ex) => (
            <div key={ex.id || ex._id} className="experience-card" style={{borderRadius:20,boxShadow:'0 8px 22px rgba(74,144,226,0.10)',background:'#fff',padding:24,marginBottom:0,display:'flex',flexDirection:'column',gap:10,fontFamily:'Poppins,Roboto,Arial,sans-serif',borderLeft:'6px solid #4A90E2'}}>
              <div style={{display:'flex',gap:8,flexWrap:'wrap',marginBottom:8}}>
                {(Array.isArray(ex.files) ? ex.files : []).slice(0, 3).map((f, idx) => (
                  <img
                    key={(f.file_id || f.id || idx) + "-img"}
                    src={`${API_BASE}/api/files/${f.file_id || f.id}`}
                    alt={f.filename || "photo"}
                    style={{width:120,height:90,objectFit:'cover',borderRadius:8,boxShadow:'0 2px 8px rgba(74,144,226,0.10)'}} 
                    onError={(ev) => {ev.currentTarget.style.display = "none";}}
                  />
                ))}
              </div>
              <div style={{fontSize:18,fontWeight:700,color:'#4A90E2'}}>{ex.destination_id}</div>
              <div style={{margin:'6px 0',fontSize:15}}>{ex.text}</div>
              <div className="subtext" style={{fontSize:13,color:'#6c757d'}}>By: {ex.user_id || "Me"}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
