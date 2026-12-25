import { sessionToken } from "./supabase";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000/api";

export function backendFetch(path, options = {}) {
  const token = sessionToken();
  if (!token) throw new Error("Sign in to access the backend.");
  return fetch(`${API_BASE_URL.replace(/\/$/, "")}${path}`, {
    ...options,
    headers: { ...options.headers, Authorization: `Bearer ${token}` },
  });
}

export async function switchMode(mode) {
  const response = await backendFetch(`/mode/switch`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ mode }),
  });
  if (!response.ok) {
    throw new Error("Failed to switch mode");
  }
  return response.json();
}

export async function getMode() {
  const response = await backendFetch(`/mode/`);
  if (!response.ok) {
    throw new Error("Failed to get mode");
  }
  return response.json();
}

export async function logAlertToBlockchain(alertId) {
  const response = await backendFetch(`/blockchain/log/${alertId}`, {
    method: "POST",
  });
  if (!response.ok) {
    throw new Error("Failed to log alert to blockchain");
  }
  return response.json();
}

export async function verifyAlertOnBlockchain(alertId) {
  const response = await backendFetch(`/blockchain/verify/${alertId}`);
  if (!response.ok) {
    throw new Error("Failed to verify alert on blockchain");
  }
  return response.json();
}
