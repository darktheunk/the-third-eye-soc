export function readOAuthCallback(href) {
  const url = new URL(href);
  const hash = new URLSearchParams(url.hash.slice(1));
  const isCallback = params => ["access_token", "error", "error_code", "error_description"]
    .some(key => params.has(key));
  const params = isCallback(hash) ? hash : url.searchParams;
  if (!isCallback(params)) return null;

  const code = new URLSearchParams(params);
  if (params === hash) url.hash = "";
  else for (const key of ["error", "error_code", "error_description", "access_token", "refresh_token", "provider_token", "provider_refresh_token", "expires_in", "expires_at", "token_type"]) {
    params.delete(key);
  }
  const cleanPath = url.pathname + url.search + url.hash;
  const reason = [code.get("error"), code.get("error_code"), code.get("error_description")].filter(Boolean).join(" ");
  if (reason) {
    let error = "Sign-in failed. Please retry or contact your administrator.";
    if (/signup_disabled|sign.?ups?.*(disabled|not allowed)|new users?.*not allowed/i.test(reason)) {
      error = "New accounts are disabled. Ask your administrator to invite your email address, then sign in again.";
    } else if (/access_denied/i.test(reason)) {
      error = "Sign-in was cancelled or access was denied.";
    }
    return { cleanPath, error };
  }
  const access_token = hash.get("access_token");
  if (!access_token) return { cleanPath, error: "Sign-in returned no session. Please try again." };
  return { cleanPath, session: { access_token, refresh_token: hash.get("refresh_token") } };
}
