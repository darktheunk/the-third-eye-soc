# Dashboard API access

Set `SUPABASE_URL` and `SUPABASE_ANON_KEY` on the FastAPI server to the same HTTPS project and publishable key used by the frontend. Set `CORS_ORIGINS` to the comma-separated frontend origins, including the scheme and port. Keep the project invite-only with anonymous sign-in disabled. Review registered users before deploying. Every signed-in, non-anonymous account can read telemetry.

Set `VITE_API_BASE_URL` to the trusted FastAPI address ending in `/api` and rebuild the frontend. Use HTTPS in production. The browser sends its Supabase access token in the Authorization header on each API call. The API validates the token with Supabase Auth on each request. When a session expires, sign in again.

| Endpoint | Required access |
| --- | --- |
| GET /health | Public |
| Telemetry reads, blockchain verification, mode reads, chat | Signed-in user |
| Alert and flow changes, blockchain submissions, mode switches | Operator or admin |
| All notification routes, including reads | Operator or admin |
| /ws/flows | Signed-in user |

New accounts are viewers by default. To promote a trusted account, use the Supabase Admin API from a trusted server to set its app_metadata.role to `operator` or `admin`. Preserve any other app metadata. Both roles have the same permissions in this backend. User-editable profile metadata has no effect. Sign out and back in to refresh the displayed role. Never place an admin key in the browser.

For the flow WebSocket, use WSS in production. Send the raw access token as the first text frame within five seconds. The server checks the token before reading flows and again every minute. Do not put tokens in URLs.

Verify that /health returns 200, an unauthenticated GET /api/alerts returns 401, and an authenticated viewer can read /api/alerts but receives 403 on /api/notifications/logs. A 503 from authentication indicates a configuration issue or unavailable Auth service.

These controls apply to FastAPI. Direct Supabase reads still use database grants and row-level security. The standalone AI service has separate access controls.
