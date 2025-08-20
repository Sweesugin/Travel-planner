import React, { useState } from "react";
import axios from "axios";
import { API_URL } from "../App";
import { useNavigate } from "react-router-dom";

export default function Register(){
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [msg, setMsg] = useState("");
  const navigate = useNavigate();

  async function submit(e){ 
    e.preventDefault(); 
    try{
      await axios.post(API_URL+"/auth/register", {email,password,name});
      setMsg("Registered! You can now log in.");
    }catch(err){ 
      setMsg("Error registering"); 
    }
  }

  return (
    <div>
      <h2>Register</h2>
      <form onSubmit={submit}>
        <input 
          placeholder="name" 
          value={name} 
          onChange={e=>setName(e.target.value)} 
        />
        <br/>
        <input 
          placeholder="email" 
          value={email} 
          onChange={e=>setEmail(e.target.value)} 
        />
        <br/>
        <input 
          placeholder="password" 
          type="password" 
          value={password} 
          onChange={e=>setPassword(e.target.value)} 
        />
        <br/>
        <button type="submit">Register</button>
        {" "}
        <button type="button" onClick={() => navigate("/login")}>Login</button>
      </form>
      <div>{msg}</div>
    </div>
  );
}
