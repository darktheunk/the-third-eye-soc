# Local laptop map

Run this standalone page on Linux from the project root. The hosted dashboard and its Live/Replay setting are independent of this page.

1. Install the backend Python dependencies in .venv, install the frontend dependencies with npm ci in frontend, and make sure ss and mmdblookup are available.
2. Download and decompress the [DB-IP City Lite MMDB](https://db-ip.com/db/download/ip-to-city-lite) to `.venv/geo/city.mmdb`. Leave the database out of Git. Update the file and restart the server to refresh locations. Without it the table and network paths still work.
3. Start the page with your approximate local site. For example, run the following for Delhi NCR.

```sh
.venv/bin/python scripts/local_map.py --site "Delhi NCR" --lat 28.61 --lon 77.21
```

Open http://127.0.0.1:8765/ in a modern browser. Pause stops polling. Closing all tabs stops sampling. Ctrl+C stops the local server. Use on a trusted single-user machine only. The service is loopback-only and checks the browser's same-origin request headers, but other local programs can access the endpoint. Avoid sharing screenshots with identifiable addresses.

Every three seconds, the page requests the current user's established non-loopback TCP connections across interfaces. The table shows the 100 busiest by cumulative bytes. Arcs point from peers with received data to the configured site. They indicate neither who initiated the connection nor whether it is malicious. Persistent idle connections may still appear. Short connections between samples and UDP traffic are not included.

Public IP positions are estimates from [DB-IP](https://db-ip.com/) City Lite, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). A VPN, proxy, or CDN can affect the estimate. No packet contents, DNS lookups, external IP lookup requests, cloud uploads, or incident writes are needed.

## Outbound volume review

When the locally trained `ai_models/saved_models/exfiltration_bot.pkl` exists, the map scores cumulative received and sent bytes using the project's byte-only training format. Only load a trusted model. The map remains available without the model. No addresses are included in the model input.

The local screen skips one-sided samples and totals below 250,000 bytes. Review requires a positive model classification at a score of at least 0.8 and at least ten times as many bytes sent as received. These are initial screening thresholds, not calibrated risk estimates. The model's other inputs use defaults. A normal backup can be flagged, and an unflagged socket may still be unsafe. Map lines still point from the peer to the laptop. Amber highlights a peer for outbound review.

## TCP rate and live reviews

The SOC dashboard's **Open local monitor** link opens the collector on this device in a separate tab. Start the collector first. The cloud dashboard cannot read the feed through this link.

With a trusted local `ddos_bot.pkl` in the same model directory, the collector compares TCP segment and byte counters per socket across samples 1–12 seconds apart. Requests within two seconds share a sample. New sockets, missing or reset segment counters, and idle intervals are skipped. A review requires at least 10,000 combined segments per second and a positive classification with score ≥ 0.8. Segment counts approximate packets. TCP flags use model defaults. This experimental check can miss distributed traffic and flag ordinary large transfers. It cannot establish a DDoS attack.

Amber indicates either check. The feed keeps the latest 25 review starts in tab memory. A continuous flag appears once. Clearing history leaves current flags active. Reloading resets the feed, and pausing stops polling in this tab.
