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

## Optional cloud sharing

Deploy the API and frontend, enable Redis intake, then restart the local
collector with the command above. Open the signed-in dashboard as an admin
or operator. Choose **Connect laptop**, then **Start sharing** in the new
tab. Allow the popup and keep both tabs open. The default trusted origin
is `https://the-third-eye-soc.vercel.app`. For another trusted deployment,
set `VITE_DASHBOARD_ORIGIN` to its exact HTTPS origin (no trailing slash)
in the shell before starting the collector. The standalone build ignores
.env files. The normal **Open local monitor** link stays local.

Sharing starts off. The monitor sends totals over a private browser message
channel. Only the signed-in dashboard submits to POST /api/flows/laptop.
The token stays in the dashboard. Each active window contains a random ID,
elapsed seconds, and incoming and outgoing byte and TCP segment deltas.
Real peers, socket identifiers, ports and coordinates stay on the device.
The cloud service still sees the dashboard's network address and account.
The SQL records use 0.0.0.0 and port 0 as placeholders. Cloud alerts have
no map coordinates. Only the local map shows peer trajectories.

Samples with reset or missing counters are skipped. Gaps over 12 seconds
restart a window. Background-tab throttling can delay or prevent submission.
The server allows one submission per account per 30 seconds and rejects
additional windows. A queue receipt confirms acceptance only. Stopping,
pausing or closing a tab prevents new sharing. Already submitted records
remain in the SOC. Network failures stop sharing and unsent windows are
discarded. Use **Disconnect laptop** to end pairing.

The two eligible models screen the aggregate using the thresholds above.
TCP segment rate uses the full window. Brief activity may be missed, and
alerts are advisory. Even normal activity creates a resolved record in
SQL (up to 120 records per hour). Plan for database retention. In Redis
mode dashboard counters increment once per committed prediction and
screened positive result, starting from existing totals. AI service
process counters remain independent. Keep Redis mode enabled on all
instances to prevent legacy synchronization overwriting stored totals.

### Cloud upload alerts

A laptop window qualifies for upload review when both directions have data,
combined traffic reaches 250,000 bytes, sent bytes are at least 10 times
received bytes, and the outbound model votes positive with a score of at
least 0.80. The cloud worker applies an additional check before escalation.

- An isolated qualifying upload normally appears as a resolved **Upload
  observation**. It counts as a prediction. It does not increment the
  exfiltration detection count or trigger an upload notification.
- Two consecutive qualifying windows for the same account can trigger an
  alert on the second window. Redis links accepted submissions less than
  75 seconds apart. The earlier window must have completed screening.
  A gap or intervening normal window breaks the sequence.
- A qualifying upload of at least 10,000,000 sent bytes with a model score
  of at least 0.95 can trigger an immediate alert.

These thresholds are provisional. Short transfers can be missed, normal
backups can still qualify, and two devices sharing an account can contribute
to the same sequence. A Redis reset or out-of-order processing may prevent
correlation. Review the evidence before classifying an incident. The TCP
rate check and the local per-socket review remain independent.

### Additional statistics

The **Account activity** panel summarizes the last active window. It
counts distinct peer addresses and established sockets seen among the
100 busiest connections per snapshot. New sockets per minute is the
number first observed after the first sample, scaled by window duration.
The mean time observed sums consecutive sightings per socket and divides
by the number of distinct sockets. This is a lower bound on lifetime.
Short connections can be missed. Changes in the 100 visible sockets can
look like new connections. The panel flags this limit when it occurs.

Peak and standard deviation use the combined incoming and outgoing segment
rates of each sampling interval. Standard deviation is weighted by elapsed
time. Intervals without a usable socket delta contribute zero. The account
panel and the sharing control start separate windows, so their times can
differ.

**System network counters** shows changes between Linux kernel samples
from /proc/net/snmp and, where available, /proc/net/snmp6. These cover the
whole network namespace, including other users and loopback. TCP segments
and UDP datagrams describe different protocol units. Failed attempts,
active and passive opens, established resets, sent RSTs and retransmissions
are kernel counters. Opens are not exact SYN counts. The collector does
not inspect packets or infer ACK, FIN, or other unavailable flags.
Missing data, counter resets and long gaps suppress this panel's values.

The optional checkbox in the paired monitor is off by default. Enable it
before starting sharing to include numeric socket and peer counts, observed
duration, peak and standard deviation, sample count and a truncation flag.
These fields are stored in network_flows.metadata.summary. No namespace
counters or peer identifiers are included. The existing detection models
do not use these additional fields. Deploy the backend and dashboard before
enabling this checkbox. The original six-field upload remains supported.

### Activity recorder

Refresh the local monitor. Select one activity and click **Start recording**.
Keep that activity consistent for a few minutes. Use **Mixed activity** if
several tasks overlap. The recorder measures the account's visible sockets
together, so closing unrelated apps can help. Record multiple sessions per
activity on different days. Keep all windows from one session in the same
partition during future evaluation.

**Stop recording** or **Pause** ends capture. A session stops automatically
after 120 completed windows. The unfinished window is dropped. A quiet
window is retained when every sample interval has usable measurements.
Click **Save locally** before reloading or closing the tab. This creates a
JSONL file under data/raw/laptop-activity. **Download JSONL** saves a copy
through the browser. To import a downloaded file, put it in the same local
folder. Repeated window IDs are deduplicated and conflicting copies rejected.

Run `.venv/bin/python -m data.prepare_laptop --activity` from the project
root to create data/processed/laptop-activity/activities.csv. Both folders
are ignored by Git. Treat activity recordings as private. Records include
random session and window IDs, aggregate counters and an activity category.
The CSV keeps session IDs for grouping only. Never use IDs as predictors.
An activity label does not establish whether traffic was malicious.

Recording runs independently of cloud sharing. Recording alone sends
nothing to the cloud. Stop cloud sharing separately if you want an
entirely local session. The recorder never sends activity labels to the SOC.
