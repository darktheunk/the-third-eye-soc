"""Run the standalone local TCP map from the repository root."""
from pathlib import Path
import argparse
import subprocess
import sys
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.ingest.live_capture import snapshot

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


@app.get("/connections")
def connections(request: Request):
    if request.headers.get("sec-fetch-site") != "same-origin" or request.headers.get("x-local-map") != "1":
        raise HTTPException(403)
    try:
        return {**snapshot(ROOT / ".venv/geo/city.mmdb"), "site": app.state.site}
    except (OSError, subprocess.SubprocessError):
        raise HTTPException(503, "Cannot read local socket statistics. Check ss permissions.") from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True)
    parser.add_argument("--lat", required=True, type=float)
    parser.add_argument("--lon", required=True, type=float)
    args = parser.parse_args()
    if not (-90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        parser.error("Invalid site coordinates")
    app.state.site = dict(name=args.site, lat=args.lat, lon=args.lon)
    with TemporaryDirectory() as tmp:
        subprocess.run(["node", "build-local-map.mjs", tmp], cwd=ROOT / "frontend", check=True)
        app.mount("/assets", StaticFiles(directory=Path(tmp) / "assets"))
        app.add_api_route("/", lambda: FileResponse(Path(tmp) / "local-map.html"))
        uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False)
