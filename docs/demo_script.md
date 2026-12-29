# Demonstrate flow intake and inference

Complete [local setup](../README.md#local-setup) with SQL intake and a test project. This walkthrough writes one synthetic flow and makes a separate inference request. It generates no network traffic beyond requests to the local services.

## 1. Check access

In a new Bash terminal, run the following commands. Expect HTTP 200 for health and 401 for the unauthenticated telemetry request. A 503 can indicate missing Supabase configuration or an unavailable authentication service.

```bash
api=http://127.0.0.1:8000
curl -i "$api/health"
curl -i "$api/api/flows"
```

Sign in to the dashboard with a test [operator account](backend-auth.md). Obtain its current Supabase access token from the Authorization header of a local authenticated API request in browser developer tools. Enter only the token, omitting the Bearer prefix. Keep the terminal private and use the same shell throughout.

## 2. Submit and read back a flow

```bash
read -rsp 'Test operator access token: ' token
echo
id="demo-$(date +%s)"
flow=$(printf '{"flow_id":"%s","src_ip":"192.0.2.10","dst_ip":"198.51.100.20","src_port":50000,"dst_port":443,"protocol":"TCP","duration":2,"bytes_in":900,"bytes_out":450,"pkts_in":5,"pkts_out":4}' "$id")
curl -fsS -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
  --data "$flow" "$api/api/flows"
curl -fsS -H "Authorization: Bearer $token" "$api/api/flows/$id"
unset token
```

Compare the returned flow IDs with `echo "$id"`. A 403 on submission means the account lacks write access. With [Redis intake](redis-intake.md), wait for the consumer after a 202 before reading the record.

## 3. Inspect inference separately

```bash
curl -fsS http://127.0.0.1:8001/health
curl -fsS -H 'Content-Type: application/json' --data "$flow" \
  http://127.0.0.1:8001/predict/all
```

Compare the returned predictions with the active bot list. This direct request checks inference independently of the backend worker. Inspect worker logs for processing errors and refresh the dashboard. A benign record may produce no alert. Do not present a stored flow as proof of detection or [on-chain logging](blockchain_design.md).
