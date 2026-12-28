"""Run the standalone local TCP map from the repository root."""
from pathlib import Path
import os
import uuid
import argparse
import subprocess
import sys
import time
from threading import Lock
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
from app.ingest.live_capture import snapshot, system_counters, system_interval
from app.ingest.local_review import review_connections, review_rates
from ai_models.common.model_registry import load_bot
from data.activity import ActivityWindow

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])


@app.middleware("http")
async def private_page(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )
    return response


sample_lock = Lock()


RECORDINGS = ROOT / "data/raw/laptop-activity"


def require_local(request: Request):
    if request.headers.get("sec-fetch-site") != "same-origin" or request.headers.get("x-local-map") != "1":
        raise HTTPException(403)



@app.post("/recordings", status_code=201)
def save_recording(request: Request, rows: list[ActivityWindow] = Body(min_length=1, max_length=120)):
    require_local(request)
    if len({(row.session_id, row.activity) for row in rows}) != 1:
        raise HTTPException(422, "One session and activity per file")
    if len({row.window_id for row in rows}) != len(rows):
        raise HTTPException(422, "Duplicate window")
    name = f"activity-{rows[0].session_id}.jsonl"
    contents = "".join(row.model_dump_json() + "\n" for row in rows)
    try:
        RECORDINGS.mkdir(parents=True, exist_ok=True)
        path = RECORDINGS / name
        with sample_lock:
            if path.exists():
                if path.read_text() != contents:
                    raise HTTPException(409, "Session already saved with different contents")
            else:
                temp = RECORDINGS / f".{uuid.uuid4().hex}.tmp"
                try:
                    with open(temp, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as output:
                        output.write(contents)
                    temp.replace(path)
                finally:
                    temp.unlink(missing_ok=True)
    except OSError:
        raise HTTPException(503, "Could not save recording") from None
    return {"file": name, "windows": len(rows)}


@app.get("/connections")
def connections(request: Request):
    require_local(request)
    with sample_lock:
        return collect()


def collect():
    now = time.monotonic()
    elapsed = now - app.state.last_time
    previous = app.state.previous
    if previous and elapsed < 2:
        return previous
    try:
        sample = snapshot(ROOT / ".venv/geo/city.mmdb")
    except (OSError, subprocess.SubprocessError):
        raise HTTPException(503, "Cannot read local socket statistics. Check ss permissions.") from None

    if app.state.bot is not None:
        review_connections(sample["connections"], app.state.bot)
    if app.state.rate_bot is not None:
        review_rates(sample["connections"], previous.get("connections", []), elapsed, app.state.rate_bot)
    counters = system_counters()
    sample["system"] = system_interval(counters, app.state.counters, elapsed)
    app.state.counters = counters
    sample.update(site=app.state.site, model=app.state.bot is not None,
                  rate_model=app.state.rate_bot is not None)
    app.state.last_time = now
    app.state.previous = sample
    return sample


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True)
    parser.add_argument("--lat", required=True, type=float)
    parser.add_argument("--lon", required=True, type=float)
    args = parser.parse_args()
    if not (-90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        parser.error("Invalid site coordinates")
    app.state.site = dict(name=args.site, lat=args.lat, lon=args.lon)
    app.state.previous = {}
    app.state.counters = None
    app.state.last_time = 0
    rate_model = ROOT / "ai_models/saved_models/ddos_bot.pkl"
    app.state.rate_bot = load_bot("ddos_bot", str(rate_model)) if rate_model.is_file() else None
    model = ROOT / "ai_models/saved_models/exfiltration_bot.pkl"
    app.state.bot = load_bot("exfiltration_bot", str(model)) if model.is_file() else None
    with TemporaryDirectory() as tmp:
        subprocess.run(["node", "build-local-map.mjs", tmp], cwd=ROOT / "frontend", check=True)
        app.mount("/assets", StaticFiles(directory=Path(tmp) / "assets"))
        app.add_api_route("/", lambda: FileResponse(Path(tmp) / "local-map.html"))
        uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False)
