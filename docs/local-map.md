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
