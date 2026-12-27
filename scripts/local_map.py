"""Run the standalone local TCP map from the repository root."""
from pathlib import Path
import argparse
import subprocess
import sys
import time
from threading import Lock
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
from app.ingest.live_capture import snapshot
from app.ingest.local_review import review_connections, review_rates
from ai_models.common.model_registry import load_bot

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


@app.get("/connections")
def connections(request: Request):
    if request.headers.get("sec-fetch-site") != "same-origin" or request.headers.get("x-local-map") != "1":
        raise HTTPException(403)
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
