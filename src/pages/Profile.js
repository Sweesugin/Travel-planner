import React from "react";
import { useNavigate } from "react-router-dom";

function parseJwt(token){
  try {
    const base64Url = token.split(".")[1];
    if (!base64Url) return null;
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split("")
        .map(c => "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2))
        .join("")
    );
    return JSON.parse(jsonPayload);
  } catch {
    return null;
  }
}

export default function Profile(){
  const navigate = useNavigate();
  const token = localStorage.getItem("token") || "";
  const user = parseJwt(token);

  function logout(){
    localStorage.removeItem("token");
    navigate("/login", { replace: true });
  }

  return (
    <div>
      <h2>Profile</h2>
      {user ? (
        <div>
          <p><strong>Email:</strong> {user.email}</p>
          <p><strong>User ID:</strong> {user.sub}</p>
          <p><strong>Role:</strong> {user.role || "user"}</p>
        </div>
      ) : (
        <div>Unable to read user info.</div>
      )}
      <button onClick={logout}>Logout</button>
    </div>
  );
}