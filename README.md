# TheThirdEYE

TheThirdEYE analyzes network flow records and presents threat alerts in a React dashboard. A FastAPI backend manages telemetry and calls a separate Python inference service for six detection tasks: DDoS, beaconing, DGA domains, encrypted malware, scanning, and data exfiltration.

## Current data flow

```mermaid
flowchart LR
    Client[Flow producer] -->|POST /api/flows| API[FastAPI]
    API -->|Default| SQL[(SQL database)]
    SQL -->|Poll| Worker[Backend worker]
    API -->|Optional| Redis[(Redis Streams)]
    Redis -->|Consume| Worker
    Worker -->|Evaluate flow| AI[AI service]
    AI -->|Predictions| Worker
    Worker -->|Persist results| SQL
    UI[React dashboard] <-->|REST and flow WebSocket| API
    UI --> Auth[Supabase Auth]
    API -->|Explicit log or verify request| Chain[Optional EVM contract]
```

With the default SQL intake, a successful flow submission returns the stored record. With [Redis intake](docs/redis-intake.md), HTTP 202 means the flow was queued. Neither response confirms that analysis has finished.

**Capture limitations.** The [PCAP reader](backend/app/ingest/pcap_reader.py) returns ten synthetic flows for an existing path. Replay delays use flow duration. The [mode endpoint](backend/app/api/routes/mode.py) changes an in-memory setting only. For a demonstrable input, use the [sample flow walkthrough](docs/demo_script.md).

## Local setup

Use Python 3.11, Node.js 24 with npm, and a private Supabase test project. The commands below use Bash. Start each terminal at the repository root.

### 1. Configure the database and sign-in

For an empty Supabase project, review and run [the schema](data/supabase_schema.sql), [notification tables](data/supabase_notifications.sql), optional [demo data](data/supabase_seed.sql), then [dashboard permissions](data/supabase_dashboard_access.sql) in the SQL editor. For an existing project, check its schema and grants before applying changes. Invite a test user and follow the [access guide](docs/backend-auth.md) for operator privileges.

```bash
cp -n backend/.env.example backend/.env
cp -n frontend/.env.example frontend/.env
```

These commands preserve existing files. Review both files for old deployment URLs. Set the following values for local development.

| File | Variable | Value |
| --- | --- | --- |
| backend/.env | DATABASE_URL | SQLAlchemy PostgreSQL connection URL for the test database |
| backend/.env | SUPABASE_URL, SUPABASE_ANON_KEY | Project URL and public client key |
| backend/.env | CORS_ORIGINS | http://localhost:5173 |
| backend/.env | AI_SERVICE_URL | http://127.0.0.1:8001 |
| backend/.env | REDIS_FLOW_ENABLED, BLOCKCHAIN_ENABLED, EMAIL_NOTIFICATIONS_ENABLED | Set each to false |
| frontend/.env | VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY | Same project URL and public client key |
| frontend/.env | VITE_API_BASE_URL | http://localhost:8000/api |
| frontend/.env | VITE_WS_URL | ws://localhost:8000/ws/flows |
| frontend/.env | VITE_AI_SERVICE_URL | http://localhost:8001 |
| frontend/.env | VITE_USE_MOCK | false |

Keep database credentials, service keys and signing keys out of frontend variables and version control.

### 2. Start inference in terminal 1

```bash
python3.11 -m venv .venv-ai
.venv-ai/bin/python -m pip install -r requirements-ai.txt
.venv-ai/bin/python -m uvicorn ai_service:app --host 127.0.0.1 --port 8001
```

[ai_service.py](ai_service.py) attempts to train missing model files under `ai_models/saved_models/` on startup. A fresh clone contains only a placeholder there. Check startup logs for training failures. The service can register bots without saved models, so a count of six alone does not establish that trained weights loaded.

### 3. Start the API in terminal 2

```bash
cd backend
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 4. Start the dashboard in terminal 3

```bash
cd frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

Open [the dashboard](http://localhost:5173) and sign in. Restart Vite after editing its environment file.

### 5. Check the services

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8001/health
curl -fsS http://127.0.0.1:8001/bots
```

The first check confirms API liveness only. Inspect `bots_loaded` and `active_bots` in the second response. Then [submit and retrieve a test flow](docs/demo_script.md) to check authentication and storage. Explore the [backend API](http://localhost:8000/docs) and [inference API](http://127.0.0.1:8001/docs) separately.

## Docker Compose alternative

[Compose](docker-compose.yml) starts FastAPI, Redis and Vite. Supply an external database and an AI service reachable from the backend container. Set `AI_SERVICE_URL` to that service's URL. Container loopback points to the container itself. Keep browser URLs reachable from the browser. For Redis intake set `REDIS_HOST=redis` and follow the [intake guide](docs/redis-intake.md).

Use both environment files from step 1. Run these commands in place of the native API and dashboard steps. Use a local development machine and keep built images private because the Dockerfiles copy their build contexts.

```bash
docker compose config --services
docker compose up --build
```

Compose already serves the dashboard on port 5173. Stop the stack with `docker compose down`.

## Further reading

- [Documentation index](docs/README.md) covers operations and design proposals.
- [Blockchain integration](docs/blockchain_design.md) explains exactly which fields verification covers.
- [Team workflow](docs/team_workflow.md) describes contribution practices.
