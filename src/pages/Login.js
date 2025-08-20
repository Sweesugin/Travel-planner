import React, { useState } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";
import { API_URL } from "../App";

export default function Login(){ 
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState("");
  const navigate = useNavigate();

  async function submit(e){
    e.preventDefault();
    try {
      const params = new URLSearchParams();
      params.append("username", email);
      params.append("password", password);
      const res = await axios.post(
        API_URL + "/auth/token",
        params,
        { headers: { "Content-Type": "application/x-www-form-urlencoded" } }
      );
      localStorage.setItem("token", res.data.access_token);
      setMsg("Logged in");
      navigate("/", { replace: true });
    } catch(err) {
      if (err?.response?.status === 401) {
        setMsg("Not registered or wrong password. Please register, then login.");
      } else {
        setMsg("Login failed. Please try again.");
      }
    }
  }

  return (
    <div>
      <h2>Login</h2>
      <p>Only registered users can log in.</p>
      <form onSubmit={submit}>
        <input
          placeholder="email"
          value={email}
          onChange={e => setEmail(e.target.value)}
        />
        <br/>
        <input
          placeholder="password"
          type="password"
          value={password}
          onChange={e => setPassword(e.target.value)}
        />
        <br/>
        <button type="submit">Login</button>
        {" "}
        <button type="button" onClick={() => navigate("/register")}>Register</button>
      </form>
      <div>{msg}</div>
    </div>
  );
}
