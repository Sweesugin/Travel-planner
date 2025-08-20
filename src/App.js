import React from "react";
import { BrowserRouter, Routes, Route, NavLink, Navigate, useNavigate } from "react-router-dom";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Planner from "./pages/Planner";
import Admin from "./pages/Admin";
import Experiences from "./pages/Experiences";
import Profile from "./pages/Profile";

// Prefer env override; fallback to same host with port 8000 to avoid mixed-content/CORS issues
export const API_URL = (process.env.REACT_APP_API_URL || `${window.location.protocol}//${window.location.hostname}:8000/api`);

function isAuthed(){
  return Boolean(localStorage.getItem("token"));
}

function RequireAuth({ children }){
  if (!isAuthed()) return <Navigate to="/login" replace />;
  return children;
}

function App(){
  const navigate = useNavigate();
  const authed = isAuthed();

  function logout(){
    localStorage.removeItem("token");
    navigate("/login", { replace: true });
  }

  return (
    <div className="app-frame">
      <nav className="navbar">
        <div className="brand">✈️ Travel Planner</div>
        <div className="nav">
          {authed && (
            <>
              <NavLink to="/" className={({isActive}) => "nav-link" + (isActive?" active":"")}>🗺️ Planner</NavLink>
              <NavLink to="/experiences" className={({isActive}) => "nav-link" + (isActive?" active":"")}>📸 Experiences</NavLink>
              <NavLink to="/profile" className={({isActive}) => "nav-link" + (isActive?" active":"")}>👤 Profile</NavLink>
              <button style={{marginLeft: 8}} onClick={logout}>Logout</button>
            </>
          )}
          {!authed && (
            <>
              <NavLink to="/login" className={({isActive}) => "nav-link" + (isActive?" active":"")}>🔐 Login</NavLink>
            </>
          )}
        </div>
      </nav>
      <div className="page">
        <Routes>
          {/* Default: show Login when app starts (if not authed). If authed, show Planner. */}
          <Route path="/" element={ authed ? <RequireAuth><Planner/></RequireAuth> : <Navigate to="/login" replace /> } />

          {/* Public routes */}
          <Route path="/login" element={<Login/>} />
          <Route path="/register" element={<Register/>} />

          {/* Protected routes */}
          <Route path="/experiences" element={<RequireAuth><Experiences/></RequireAuth>} />
          <Route path="/profile" element={<RequireAuth><Profile/></RequireAuth>} />
          {/* Admin route stays but is not linked in navbar */}
          <Route path="/admin" element={<RequireAuth><Admin/></RequireAuth>} />

          {/* Fallback */}
          <Route path="*" element={<Navigate to={authed?"/":"/login"} replace />} />
        </Routes>
      </div>
    </div>
  );
}

function Root(){
  return (
    <BrowserRouter>
      <App />
    </BrowserRouter>
  );
}

export default Root;
