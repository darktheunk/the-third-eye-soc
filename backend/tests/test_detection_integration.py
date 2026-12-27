"""Opt in with RUN_DETECTION_TEST=1. Requires local Redis, AI and frontend dependencies."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(os.getenv("RUN_DETECTION_TEST") != "1", reason="requires local Redis and frontend")
def test_synthetic_dashboard_pipeline(monkeypatch):
    import requests
    import redis
    import uvicorn
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    import ai_service
    from app.api.auth import current_user
    from app.controller.bot_registry import bot_registry
    from app.controller import main_controller
    from app.db.session import Base, get_db
    from app.ingest import flow_reader
    from app.main import app
    from app.streaming import consumer

    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    def local_db():
        with sessions() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, local_db)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: {"id": "test-viewer"})
    monkeypatch.setattr(main_controller.notification_service, "notify_alert_background", lambda _: None)
    monkeypatch.setattr(main_controller, "log_to_blockchain", lambda *_: None)
    stream = "test:predictions:" + uuid.uuid4().hex
    cache = redis.Redis(host="127.0.0.1", port=6379, decode_responses=True, socket_timeout=5)
    for module in (flow_reader, consumer):
        monkeypatch.setattr(module, "r", cache)
        monkeypatch.setattr(module, "STREAM_NAME", stream)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    monkeypatch.setattr(bot_registry, "ai_service_url", f"http://127.0.0.1:{sock.getsockname()[1]}")
    server = uvicorn.Server(uvicorn.Config(ai_service.app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        initial = requests.get(f"{bot_registry.ai_service_url}/bots", timeout=5).json()
        before = {bot["bot_name"]: bot for bot in initial}
        consumer.ensure_group()
        cache.expire(stream, 120)
        for name, packets, size, ms in [("control", 120, 84000, 20000), ("sample", 81258, 3943196, 1260)]:
            flow = dict(flow_id=name, src_ip="192.0.2.1", dst_ip="198.51.100.2", src_port=80,
                        dst_port=443, protocol="TCP", duration_ms=ms, packet_count=packets, byte_count=size)
            if name == "sample":
                flow["intervals"] = [1.2, 45.0, 3.1, 120.5, 0.4, 88.2, 5.0, 210.0]
            predictions = flow_reader.publish_flow(flow)
            assert len(predictions) == (6 if name == "sample" else 5)
            assert predictions["ddos_bot"]["malicious"] == (name == "sample")
            assert not predictions.get("beaconing_bot", {}).get("malicious")
            print(name, {k: (p["malicious"], p["confidence"]) for k, p in predictions.items()})
        metrics = requests.get(f"{bot_registry.ai_service_url}/bots", timeout=5)
        metrics.raise_for_status()
        bots = {bot["bot_name"]: bot for bot in metrics.json()}
        assert sum(bot["predictions_count"] - before[name]["predictions_count"] for name, bot in bots.items()) == 11
        assert bots["ddos_bot"]["threats_detected"] - before["ddos_bot"]["threats_detected"] == 1
        entries = cache.xreadgroup(consumer.GROUP_NAME, consumer.CONSUMER_NAME, {stream: ">"}, count=2)
        with sessions() as db:
            for event_id, data in entries[0][1]:
                consumer.process_event(event_id, data, db)
        assert cache.xpending(stream, consumer.GROUP_NAME)["pending"] == 0
        response = TestClient(app).get("/api/alerts")
        assert response.status_code == 200
        alerts = response.json()
        assert len(alerts) == 2
        assert sorted(a["status"] for a in alerts) == ["NEW", "RESOLVED"]
        detected = next(a for a in alerts if a["status"] == "NEW")
        assert detected["contributing_bots"] == ["ddos_bot"]
        assert detected["attack_type"] == "DDoS"
        assert detected["severity"] == "CRITICAL"
        subprocess.run(["node", "tests/render-feed.mjs"], cwd=ROOT / "frontend",
                       input=json.dumps(alerts), text=True, check=True, timeout=25)
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()
        cache.delete(stream)
        cache.close()
        engine.dispose()
