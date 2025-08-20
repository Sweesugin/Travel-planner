import { API_URL } from "./App";

export async function fetchStates() {
  const r = await fetch(`${API_URL}/locations/states`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchCities(state) {
  const r = await fetch(`${API_URL}/locations/cities?state=${encodeURIComponent(state)}`);
  if (!r.ok) throw new Error(await r.text());
  return r.json(); // [{city, district}]
}

export async function getRecommendations(payload) {
  const r = await fetch(`${API_URL}/plans/recommend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchSubcategories({ moods = [], state = "", city = "" } = {}) {
  const r = await fetch(`${API_URL}/moods/subcategories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ moods, state, city })
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

// Get full list of dataset categories (e.g., Beach, Temple, Fort, Church...)
export async function fetchCategories() {
  const r = await fetch(`${API_URL}/moods/subcategories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({})
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchMoodTags() {
  const r = await fetch(`${API_URL}/moods/tags`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchUsersAdmin() {
  const token = localStorage.getItem("token") || "";
  const r = await fetch(`${API_URL}/admin/users`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}