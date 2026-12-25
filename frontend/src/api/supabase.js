const supabaseUrl = import.meta.env.VITE_SUPABASE_URL?.replace(/\/$/, "");
const apiKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const sessionStorageKey = `thethirdeye_session:${supabaseUrl}`;

export const isSupabaseConfigured = Boolean(
  supabaseUrl &&
    apiKey &&
    !supabaseUrl.includes("your-project-id") &&
    !apiKey.includes("your-supabase-anon-key")
);

const configurationError = () =>
  new Error("Supabase is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY.");

export const sessionToken = () => {
  try {
    return JSON.parse(localStorage.getItem(sessionStorageKey) || "null")?.access_token;
  } catch {
    return null;
  }
};

export async function supabaseRequest(path, { useSession = true, ...options } = {}) {
  if (!isSupabaseConfigured) throw configurationError();
  const token = useSession && sessionToken();
  const response = await fetch(`${supabaseUrl}${path}`, {
    ...options,
    headers: {
      apikey: apiKey,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(detail?.msg || detail?.message || detail?.error_description || `Supabase request failed (${response.status})`);
  }
  return response.status === 204 ? null : response.json();
}

export const alertLimit = 250;

export function fetchAlerts(hours, signal) {
  const query = new URLSearchParams({
    select: "*", order: "created_at.desc,alert_id.desc", limit: String(alertLimit),
  });
  if (hours) query.set("created_at", "gte." + new Date(Date.now() - hours * 3600000).toISOString());
  return supabaseRequest("/rest/v1/threat_alerts?" + query, { signal });
}

export const fetchBotMetrics = signal =>
  supabaseRequest("/rest/v1/bot_metrics?select=*&order=last_heartbeat.desc", { signal });

export async function signInWithPassword(email, password) {
  return supabaseRequest("/auth/v1/token?grant_type=password", {
    useSession: false,
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function signUp(email, password, fullName) {
  return supabaseRequest("/auth/v1/signup", {
    useSession: false,
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, data: { full_name: fullName } }),
  });
}

export async function getUser(accessToken) {
  return supabaseRequest("/auth/v1/user", {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

export const signOut = () => supabaseRequest("/auth/v1/logout", { method: "POST" });

export function beginOAuth(provider) {
  if (!isSupabaseConfigured) throw configurationError();
  const redirectTo = `${window.location.origin}/login`;
  window.location.assign(
    `${supabaseUrl}/auth/v1/authorize?provider=${encodeURIComponent(provider)}&redirect_to=${encodeURIComponent(redirectTo)}`
  );
}
