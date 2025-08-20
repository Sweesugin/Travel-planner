import React, {useState, useEffect} from "react";
import { fetchStates, fetchCities, getRecommendations } from "../api";

// Simple icon components
const Icon = { Calendar: () => <span>📅</span>, Clock: () => <span>⏱️</span>, Star: () => <span>⭐</span>, Shield: () => <span>🛡️</span> };

// Helper to coerce various truthy strings/numbers to boolean
function isTruthy(v){
  if (typeof v === "boolean") return v;
  const s = String(v ?? "").trim().toLowerCase();
  return ["true","yes","y","1","available"].includes(s);
}

export default function Planner(){
  const [state,setState]=useState("");
  const [city,setCity]=useState("");
  const [month,setMonth]=useState("");
  const [nights,setNights]=useState(3);
  const [traveler,setTraveler]=useState("Solo");
  const [moods,setMoods]=useState({Adventure:false,Cultural:false,Romantic:false,Spiritual:false,Family:false});

  const [loading,setLoading]=useState(false);
  const [error,setError]=useState("");
  const [result,setResult]=useState(null);
  const [collapsed, setCollapsed] = useState(false); // mobile collapsible form

  // New: locations for dropdowns
  const [states, setStates] = useState([]);
  const [citiesByState, setCitiesByState] = useState({});

  // Subcategory removed per request

  useEffect(()=>{ loadStates(); },[]);
  async function loadStates(){
    try{
      const s = await fetchStates();
      setStates(s || []);
    } catch(e){ console.error(e); setError(`States load failed: ${e.message||e}`); }
  }


  async function loadCities(selected){
    try{
      const list = await fetchCities(selected);
      // API returns [{city, district}]
      setCitiesByState(prev => ({...prev, [selected]: list.map(x=>x.city)}));
    } catch(e){ console.error(e); setError(`Cities load failed: ${e.message||e}`); }
  }
  function toggleMood(k){
    const next = {...moods, [k]: !moods[k]};
    setMoods(next);
  }
  async function onChangeState(e){ const v = e.target.value; setState(v); setCity(""); if(v) await loadCities(v); }
  function onChangeCity(e){
    const v = e.target.value;
    setCity(v);
  }
  async function submit(e){ e.preventDefault(); setError(""); setLoading(true); setResult(null);
    const moodList = Object.keys(moods).filter(k=>moods[k]);
    const payload = {
      state, city, month,
      nights: parseInt(nights||3),
      traveler_type: traveler,
      moods: moodList,
    };
    try{
      const res = await getRecommendations(payload);
      // Use response as-is; keep all fields for display
      const list = Array.isArray(res) ? res : [];
      setResult({ list });
    }catch(err){
      console.error(err);
      setError((err && err.message) || "Failed to get recommendation");
    }finally{ setLoading(false); }
  }

  const months = ["January","February","March","April","May","June","July","August","September","October","November","December"];
  const availableCities = state && citiesByState[state] ? citiesByState[state] : [];

  // Render helpers
  const moodDefs = [
    { key:"Adventure", icon:"🌄" },
    { key:"Cultural", icon:"🏛️" },
    { key:"Calm", icon:"✨" },
    { key:"Spiritual", icon:"🧘" },
    { key:"Family", icon:"👨‍👩‍👧" },
  ];

  return (
    <div className="split">
      {/* Left: Form */}
      <div className={`left-pane ${collapsed ? 'collapsed' : ''}`}>
        <div className="section-head" style={{marginBottom:8}}>
          <h2 className="form-title" style={{margin:0}}>Plan a Trip</h2>
          <button type="button" className="btn-secondary filters-toggle" onClick={()=>setCollapsed(!collapsed)}>
            {collapsed ? 'Show Filters' : 'Hide Filters'}
          </button>
        </div>
        <form onSubmit={submit}>
          {/* Travel Details */}
          <div className="field">
            <div className="label">Travel Details</div>
          </div>
          <div className="field">
            <label className="label">🏞️ State</label>
            <select className="select" value={state} onChange={onChangeState}>
              <option value="">Select state</option>
              {states.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          <div className="field">
            <label className="label">🏙️ City / District</label>
            <select className="select" value={city} onChange={onChangeCity} disabled={!state}>
              <option value="">{state?"Select city/district":"Select state first"}</option>
              {availableCities.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="field">
            <label className="label">🗓️ Month to Visit</label>
            <select className="select" value={month} onChange={e=>setMonth(e.target.value)}>
              <option value="">Select month</option>
              {months.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
          <div className="field">
            <label className="label">⏱️ No. of Nights</label>
            <input className="input" type="number" min="1" max="30" value={nights} onChange={e=>setNights(e.target.value)} />
          </div>

          {/* Preferences */}
          <div className="field">
            <div className="label">Preferences</div>
          </div>
          <div className="field">
            <label className="label">Traveler Type</label>
            <div className="segments">
              {["Solo","Family","Women","Couple","Friends"].map(t => (
                <span key={t} className={`segment ${traveler===t? 'active':''}`} onClick={()=>setTraveler(t)}>{t}</span>
              ))}
            </div>
          </div>

          <div className="field">
            <label className="label">Preferred Moods</label>
            <div className="moods">
              {moodDefs.map(m => (
                <span key={m.key} className={"mood-btn" + (moods[m.key]?" active":"")} onClick={()=>toggleMood(m.key)}>
                  <span className="mood-icon">{m.icon}</span>
                  {m.key}
                </span>
              ))}
            </div>
          </div>

          {loading && (
            <div className="progress"><div className="bar"/></div>
          )}

          <div className="field" style={{marginTop: 12}}>
            <button className="btn-primary" type="submit" disabled={loading}>{loading?"Getting...":"Get Recommendation"}</button>
          </div>

          {error && <div className="error">{error}</div>}
        </form>
        <div className="info">Tips: Try selecting a month to boost “Good” matches.</div>
      </div>

      {/* Right: Recommendations */}
      <div className="right-pane">
        <div className="section-head">
          <h3 className="section-title">Recommendations</h3>
        </div>
        <div className="rec-list" style={{display:'flex',flexDirection:'column',gap:18,maxHeight:'70vh',overflowY:'auto',paddingRight:8}}>
          {result?.list?.map((r, idx) => {
            const img = `https://source.unsplash.com/600x400/?${encodeURIComponent(r.poi_name||r.city||'india travel')}`;
            const mapsUrl = r.Google_Place_ID
              ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(String(r.poi_name||''))}&query_place_id=${encodeURIComponent(String(r.Google_Place_ID))}`
              : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(String(r.poi_name||''))}`;
            return (
              <div key={idx} className="destination-card" style={{borderRadius:20,boxShadow:'0 8px 22px rgba(74,144,226,0.10)',background:'#fff',padding:24,marginBottom:0,display:'flex',flexDirection:'column',gap:10,fontFamily:'Poppins,Roboto,Arial,sans-serif',borderLeft:'6px solid #4A90E2'}}>
                <div style={{display:'flex',alignItems:'center',justifyContent:'space-between'}}>
                  <div style={{display:'flex',alignItems:'center',gap:8}}>
                    <span style={{fontSize:22,fontWeight:700,color:'#4A90E2'}}>{r.poi_name}</span>
                    <span style={{background:'#4A90E2',color:'#fff',borderRadius:12,padding:'2px 10px',fontSize:15,fontWeight:600,marginLeft:8}}>
                      ⭐ {r.Rating_Avg || '-'}
                    </span>
                  </div>
                  <div style={{display:'flex',gap:8}}>
                    <span style={{background:'#eaf6ee',color:'#28A745',borderRadius:999,padding:'4px 14px',fontWeight:600,fontSize:14}}>🛡️ Safety: {r.safety_score || '-'}</span>
                    <span style={{background:'#eef5fe',color:'#4A90E2',borderRadius:999,padding:'4px 14px',fontWeight:600,fontSize:14}}>🌤️ Weather: {r.predicted_weather || r.weather_score || '-'}</span>
                  </div>
                </div>
                <div style={{display:'flex',gap:18,fontSize:15,marginBottom:4}}>
                  <span>📅 Best Time: {r.Best_Time_To_Visit || '-'}</span>
                  <span>⏳ Duration: {r.recommended_duration_nights || '-'} nights</span>
                </div>
                {r.month_suitability === 'Bad' && (
                  <div style={{fontSize:15,marginBottom:4}}>
                    This is a bad time to visit.
                  </div>
                )}
                <div style={{display:'flex',gap:18,fontSize:15,marginBottom:4}}>
                  <span>💰 Cost: ₹{r.per_night_total_cost || '-'} / night</span>
                  <span>📊 Total Budget: ₹{r.total_budget || '-'}</span>
                </div>
                <div style={{fontSize:14,color:'#6c757d',marginBottom:4}}>🎭 Moods: {r.mood_tags || '-'}</div>
                <div style={{display:'flex',gap:12,marginTop:8}}>
                  <a className="rec-btn primary" href={mapsUrl} target="_blank" rel="noreferrer">📍 View on Map</a>
                </div>
              </div>
            );
          })}
          {!result?.list?.length && <div className="subtext">Use the form to get recommendations.</div>}
        </div>
      </div>
    </div>
  );
}
