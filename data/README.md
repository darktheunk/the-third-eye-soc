# 📊 Data Subsystem & Synthetic Threat Catalog

Welcome to the **Data Subsystem** of the AI-Powered Cyber Threat Detection System. This directory houses the datasets, synthetic traffic generators, PCAP binary samples, data quality verification suites, and PostgreSQL / Supabase schemas that power model training, real-time stream ingestion, and security analytics.

---

## 🏗️ Directory Overview

```directory
data/
├── supabase_schema.sql             # Full Supabase PostgreSQL DDL (Tables, Indexes, RLS, Realtime)
├── supabase_seed.sql               # Ready-to-paste SQL seed data for Supabase SQL Editor
├── generate_datasets.py            # Python generator creating all synthetic datasets & PCAPs
├── validate_datasets.py            # Rigorous dataset quality, schema & statistical validator
├── preprocess_and_split.py         # Stratified dataset splitter (70% Train, 15% Val, 15% Test)
├── pcap_to_flow.py                 # Pure-Python PCAP-to-Flow bidirectional aggregator
├── seed_supabase.py                # Automated REST / SQL seeder for Supabase
├── import_external_datasets.py     # Offline CIC-IDS2017 CSV preprocessing
│
├── pcaps/                          # Raw packet captures (Wireshark / tcpdump compatible)
│   ├── sample_threats.pcap         # Multi-vector binary PCAP (SYN flood, DNS, HTTP)
│   └── .gitkeep
│
├── flows/                          # Labeled network flow benchmark datasets
│   ├── sample_mixed_flows.json     # 3,300 mixed evaluation flows (80% benign, 20% threats)
│   ├── sample_mixed_flows.csv      # CSV formatted for direct Pandas / Supabase import
│   ├── multi_stage_scenario.json   # 6-stage APT attack timeline (Recon -> C2 -> Exfil -> DDoS)
│   └── .gitkeep
│
├── splits/                         # Stratified ML partitions
│   ├── train.csv / train.json      # 70% Train partition (2,310 flows)
│   ├── val.csv / val.json          # 15% Validation partition (494 flows)
│   └── test.csv / test.json        # 15% Test benchmark partition (496 flows)
│
└── synthetic/                      # Specialized vector datasets
    ├── benign/                     # Baseline normal network activity
    │   ├── benign_flows.json       # Normal enterprise traffic (HTTPS, HTTP, SSH, DNS, NTP, SMTP)
    │   ├── benign_flows.csv        # Tabular baseline flow records
    │   ├── benign_dns.csv          # Top-1000 benign domain query distribution
    │   └── benign_tls.csv          # Standard browser & OS JA3/JA4 TLS fingerprints
    │
    └── attacks/                    # Malicious traffic organized by specialist bot vector
        ├── syn_flood/              # TCP SYN flood flows (high-rate spoofed sources via hping3)
        │   ├── syn_flood_flows.json
        │   └── syn_flood_flows.csv
        ├── udp_amplification/      # DNS (port 53) & NTP (port 123) reflection amplification (40x-75x)
        │   ├── udp_amp_flows.json
        │   └── udp_amp_flows.csv
        ├── slowloris/              # Low-and-slow HTTP resource exhaustion flows
        │   ├── slowloris_flows.json
        │   └── slowloris_flows.csv
        ├── dns_tunneling/          # C2 / Exfiltration encoded subdomains (Base64/Hex via dnscat2/iodine)
        │   ├── dns_tunneling_queries.json
        │   └── dns_tunneling_queries.csv
        ├── dga_samples/            # DGArchive algorithmic domain queries (Cryptolocker, Necurs, Banjori)
        │   ├── dga_queries.json
        │   └── dga_domains.csv
        ├── c2_beaconing/           # Periodic heartbeat callback flows with fixed interval & low jitter
        │   ├── c2_beaconing_flows.json
        │   └── c2_beaconing_flows.csv
        ├── port_scan/              # Vertical port sweeps (1-1024) & horizontal subnet sweeps (/24)
        │   ├── port_scan_flows.json
        │   └── port_scan_flows.csv
        ├── encrypted_malware/      # Malicious TLS sessions with known JA3 hashes (Cobalt Strike, TrickBot)
        │   ├── encrypted_malware_flows.json
        │   └── encrypted_malware_flows.csv
        └── data_exfiltration/      # High-volume egress bursts & anomalous outbound-to-inbound ratios
            ├── exfiltration_flows.json
            └── exfiltration_flows.csv
```

---

## ⚡ Quick Start: Setting Up with Supabase

We use **Supabase** as the primary relational database and real-time event broadcaster for alerts, flows, and bot telemetry.

### Method 1: Supabase Web Dashboard (1-Click Setup)
1. Open your project on [Supabase Dashboard](https://supabase.com/dashboard).
2. Go to **SQL Editor** -> **New query**.
3. Copy and run [`supabase_schema.sql`](file:///mnt/datasheets/SIH_2026%20%28Copy%29/data/supabase_schema.sql) to create all 6 tables, indexes, RLS policies, and Realtime publications.
4. Copy and run [`supabase_seed.sql`](file:///mnt/datasheets/SIH_2026%20%28Copy%29/data/supabase_seed.sql) to populate initial threat alerts, bot health statuses, and blockchain verification proofs.
5. *(Optional)* Go to **Table Editor** -> `network_flows` -> **Import data via CSV** and select [`flows/sample_mixed_flows.csv`](file:///mnt/datasheets/SIH_2026%20%28Copy%29/data/flows/sample_mixed_flows.csv).

### Method 2: Command-Line Seeder
Set your environment variables in `.env`:
```bash
SUPABASE_URL="https://xyzcompany.supabase.co"
SUPABASE_SERVICE_KEY="your-service-role-key"
```
Run the automated seeder:
```bash
python3 data/seed_supabase.py
```

---

## 🛠️ Data Engineering Utilities

### 1. Validate All Datasets
Runs schema, IP, port range, entropy, and consistency checks across all CSV, JSON, and PCAP files:
```bash
python3 data/validate_datasets.py
```

### 2. Generate Stratified ML Splits
Splits `flows/sample_mixed_flows.json` into 70% Train, 15% Val, 15% Test with balanced class ratios:
```bash
python3 data/preprocess_and_split.py
```

### 3. Extract Flows from Any Raw PCAP
Parses raw packet frames into bidirectional 5-tuple flows with extracted metrics:
```bash
python3 data/pcap_to_flow.py data/pcaps/sample_threats.pcap -o extracted_flows.csv
```

### 4. Regenerate Datasets
Re-synthesizes all vectors, baselines, and scenario captures:
```bash
python3 data/generate_datasets.py
```

---

## 🗄️ Database Tables & Schema Reference

| Table Name | Primary Key | Description | Realtime Enabled |
| :--- | :--- | :--- | :---: |
| **`network_flows`** | `id` (UUID) | Bidirectional flow telemetry, duration, packet rates, TCP flags, and threat labels | ✅ Yes |
| **`threat_alerts`** | `id` (UUID) | Fused threat alerts with confidence scores, contributing bot breakdown, and on-chain TX hashes | ✅ Yes |
| **`bot_metrics`** | `id` (UUID) | Operational health, latency (ms), CPU/memory, throughput, and accuracy of the 6 AI bots | ✅ Yes |
| **`blockchain_logs`**| `id` (UUID) | Cryptographic audit trail linking alert hashes to EVM smart contract block numbers | ❌ No |
| **`dga_domains`** | `id` (UUID) | Labeled algorithmic domain samples with Shannon entropy and vowel ratio metrics | ❌ No |
| **`dns_queries`** | `id` (UUID) | DNS telemetry logs for tunneling and covert exfiltration channel detection | ❌ No |

## Offline CIC-IDS2017 benchmark

Run from the repository root with the AI dependencies installed. This path
uses no Supabase credentials and sends no records to Redis. Keep the
research files out of the live dashboard.

```sh
.venv/bin/python data/fetch_cicids2017.py
.venv/bin/python data/import_external_datasets.py
.venv/bin/python -m pytest tests/test_cicids.py
.venv/bin/python -m data.evaluate_cicids2017
```

The last command needs a trusted locally trained ddos_bot.pkl in
ai_models/saved_models. It only evaluates the validation partition.
The other commands do not need a saved model.

Source: [UNB CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html),
Sharafaldin, Lashkari and Ghorbani, ICISSP 2018. This benchmark was
captured in a controlled environment with generated background activity.
The download uses a [third-party mirror](https://huggingface.co/datasets/c01dsnap/CIC-IDS2017/tree/4e9edfa727f800b6f595bc2ee7420527156562b2).
The pinned SHA-256 values in cicids2017-sources.json verify the mirror's
revision. No independent university checksums were available for comparison.

The importer reads data/raw/cicids2017 and writes data/processed/cicids2017.
Both directories are ignored. The earlier UNSW command-line option had no
working converter. This importer accepts only CIC-IDS2017 machine-learning
CSV headers. It supports --input for one file or folder and --output for
a folder or one combined CSV. For a combined CSV, filter by split before
use and always exclude the conflicts partition.

- The nine retained measurements are destination port, duration, forward
  and backward packet and byte counts, and SYN, ACK and RST counts.
  Forward maps to out, backward to in. These directions are relative to the
  flow initiator, which may differ from the monitored laptop. Rates are
  recomputed from counts in bits/s and packets/s. No missing IPs, flags,
  protocol, or entropy values are fabricated.
- Missing labels, invalid counts and nonpositive durations are excluded.
  Unrecognized labels stop processing. report.json gives input checksums,
  counts and labels. Duplicate removal compares retained measurements
  plus class, so distinct raw flows can collapse into one observation.
  Conflicting classes on identical retained measurements go to conflicts.csv.
- Stable hash buckets group identical duration in microseconds, packet total
  and byte total together across files. The intended split is approximately
  70/15/15. Capture sessions can still span partitions. For a stronger
  generalization check, evaluate independent captures. Never train on
  source_row, source_file, original_label, attack_type, is_attack, split or
  label_conflict. Preserve natural validation prevalence and handle class
  imbalance only within training. Heartbleed is absent from this validation
  partition and other rare classes have very few examples.
- ddos_validation.json compares DDoS vs benign only, using raw model votes
  and duration, total bytes and total packets. These individual flows differ
  from aggregated laptop windows. This score cannot establish live alert
  accuracy or identify data exfiltration. Evaluate the full window policy on
  separately labeled windows before replacing production models.

### Offline DDoS model comparison

Run `.venv/bin/python -m data.train_cicids_ddos` after preprocessing.
This trains three class-balanced classifiers, saves the validation winner
as `data/processed/cicids2017/ddos_candidate.pkl`, verifies reloading via
the project registry and writes `ddos_comparison.json` in the same folder.
The script requires the trusted baseline model and checks that its file
hash stays unchanged. Running again replaces the offline outputs.

The comparison used 1,357,239 training records and 288,007 validation
records. Selection maximized validation F1 subject to a false-positive
rate of at most 0.5% and a threshold of at least 0.5. Scores are uncalibrated.

| Classifier | Selected threshold | Validation F1 | Validation false-positive rate |
| --- | ---: | ---: | ---: |
| Logistic regression | 0.936855 | 12.46% | 0.499% |
| Decision tree | 0.934398 | 96.61% | 0.387% |
| Histogram gradient boosting | 0.906121 | 96.41% | 0.434% |

The selected tree and original model were evaluated on the same 301,161
held-out flows. The tree produced 18,781 true positives, 1,013 false
positives, 298 misses and 281,069 true negatives. The original bot
produced 6,853 true positives, 223,298 false positives, 12,226 misses and
58,784 true negatives.

**Deployment decision: keep the candidate offline.** The saved tree missed
the DDoS sample in backend/tests/test_redis_intake.py that the original
bot detected. Only nine positive test flows lasted 30–60 seconds. None of
those nine reached 10,000 packets per second. Individual flows cannot
validate the aggregate segment-rate policy. Use independently labeled
traffic windows and the existing regression fixtures before deployment.
The test split has now been inspected. Use a fresh independent holdout
for confirming future changes.

### Independent DDoS transfer check

Run `.venv/bin/python -m data.evaluate_ddos_transfer --fetch` from the
repository root to verify or download the two pinned CSVs and score them.
Omit --fetch to require local files. This evaluates only the 01-12 SYN
and UDPLag captures from [CIC-DDoS2019](https://www.unb.ca/cic/datasets/ddos-2019.html)
via a [third-party mirror](https://huggingface.co/datasets/baalajimaestro/CICDDoS2019).
Hashes are pinned to that mirror. The two classifiers must match the
local CIC-IDS2017 comparison report. No fitting or threshold adjustment
is performed. Results are in data/processed/cicddos2019/transfer.json.
Repeated inputs retain their original frequency. Counts for distinct
input triples are included separately. Invalid or nonpositive duration
and invalid counter rows are excluded.

| Label | Evaluated | Baseline positives | Candidate positives |
| --- | ---: | ---: | ---: |
| SYN | 1,379,983 | 1,379,828 | 0 |
| UDP-lag | 330,079 | 281,259 | 0 |
| WebDDoS | 439 | 324 | 0 |
| Benign across both captures | 4,065 | 3,623 | 0 |

**Reject the candidate for deployment.** The existing baseline also flags
most benign examples in this subset. Neither installation nor live alert
thresholds changed. These attack-heavy research flows are different from
aggregate laptop windows. UDP is outside the laptop collector's scope.

Only with authorization, use `.venv/bin/python -m data.evaluate_ddos_transfer --laptop`
for a separate read-only check of up to 10,000 recent laptop windows via
backend/.env. The models run locally on duration and aggregate counts.
Only totals and disagreements are written to laptop_counts.json. There is
no ground truth for this sample. Do not interpret model votes as labels.

### Multi-dataset comparison and local telemetry preparation

After the 2017 and 2019 steps above, run these commands from the project
root. The holdout download is about 2.2 GB. The pinned files come from
the separate [03-11 capture directory](https://huggingface.co/datasets/baalajimaestro/CICDDoS2019/tree/1b3677ee26ba69caa5a9c1ba91cc75cec7ad976e/03-11).

```sh
.venv/bin/python -m data.prepare_multisource
.venv/bin/python -m data.train_multisource
.venv/bin/python -m data.prepare_multisource --fetch-holdout
.venv/bin/python -m data.evaluate_multisource
```

Development uses only the previous CIC-IDS2017 train and validation
partitions (DDoS and benign) and the two 01-12 captures. This reuses
previously inspected data. Groups are defined by duration after the
extractor's minimum clamp, total packet count and total bytes. All
observations of a group stay together. A seeded 20% of the groups is
reserved for validation. Contradictory labels are flagged and retained.
Training downweights duplicates by square root frequency and balances
each source/class pair. The 1% validation false-positive cap applies to
both flow-weighted and grouped rates per year. The objective averages
both attack recall measures across sources. Only the three numeric inputs
enter the extractor. The project registry stores the research model under
data/processed/multisource, alongside selection.json and evaluation.json.

The selected histogram gradient boosting candidate failed on the separate
day. On 4,711,928 retained flows (333,778 excluded), it detected 177,856
of 4,672,525 positives and flagged 833 of 39,403 benign flows. Of 722,727
flows with groups absent from development, recall was 12.48% and the
false-positive rate was 2.49%. In Syn.csv alone, 1,379,263 of 1,379,983
retained SYN rows had zero combined length in 01-12, versus 2,160 of
4,002,078 in 03-11. This shift may reflect capture or feature differences.
It is not evidence of causation. The candidate missed the existing DDoS
regression sample. Keep it offline. The 03-11 captures are now inspected
and should not serve as fresh confirmation after further tuning.

#### Optional local window collection

Run only on an authorized device with the local monitor running. This
command uses loopback, writes no socket identities, and makes no upload.
The local outputs are ignored by Git. Use a new filename on each run.

```sh
mkdir -p data/raw/laptop
node scripts/sample_laptop.mjs 2 > "$(mktemp data/raw/laptop/windows-XXXXXX.jsonl)"
.venv/bin/python -m data.prepare_laptop
```

The last command validates JSONL against LaptopWindow, checks for reused
IDs and exports data/processed/laptop/unlabeled.csv without identifiers.
The evaluator checks available windows separately. Never use model votes
as ground truth. The research flows do not measure the same socket counts,
window durations, and sampling variability as the monitor. The next
training set requires independently labeled windows and held-out sessions.
