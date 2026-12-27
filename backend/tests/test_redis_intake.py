import os
import uuid
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError

from app.api.auth import current_user
from app.config import settings
from app.db.session import Base, get_db
from app.main import app
from app.streaming import flow_pipeline as pipeline

FLOW = dict(flow_id="sample", src_ip="192.0.2.1", dst_ip="198.51.100.2",
            src_port=80, dst_port=443, duration=1.26, pkts_in=81258, bytes_in=3943196)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_FLOW_ENABLED", True)
    monkeypatch.setitem(app.dependency_overrides, current_user,
                        lambda: {"id": "test", "app_metadata": {"role": "operator"}})
    return TestClient(app)


def test_queue_failure_and_access(api, monkeypatch):
    enqueue = Mock(side_effect=ConnectionError("offline"))
    monkeypatch.setattr(pipeline, "enqueue", enqueue)
    assert api.post("/api/flows", json=FLOW).status_code == 503
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: {"id": "viewer"})
    assert api.post("/api/flows", json=FLOW).status_code == 403
    enqueue.assert_called_once()


@pytest.mark.skipif(os.getenv("RUN_DETECTION_TEST") != "1", reason="requires local Redis and AI")
def test_redis_sql_pipeline(api, monkeypatch, tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.controller import main_controller
    from app.streaming.redis_client import get_redis_client
    import ai_service

    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)

    def local_db():
        with sessions() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, local_db)
    monkeypatch.setattr(pipeline, "SessionLocal", sessions)
    notify = Mock()
    monkeypatch.setattr(main_controller.notification_service, "notify_alert_background", notify)
    monkeypatch.setattr(main_controller, "log_to_blockchain", lambda *_: None)
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    stream = "test:flows:" + uuid.uuid4().hex
    monkeypatch.setattr(settings, "FLOW_STREAM", stream)
    cache = get_redis_client()
    monkeypatch.setattr(pipeline, "client", lambda: cache)
    try:
        pipeline.ensure_group(cache)
        cache.expire(stream, 120)
        response = api.post("/api/flows", json=FLOW)
        assert response.status_code == 202
        event_id = response.json()["event_id"]
        with monkeypatch.context() as outage:
            outage.setattr(pipeline.bot_registry, "dispatch_to_bots", lambda *args, **kwargs: [])
            pipeline.consume(cache, "first", "0-0")
        assert cache.xpending(stream, pipeline.GROUP)["pending"] == 1
        assert api.get("/api/flows").json() == []
        cache.xclaim(stream, pipeline.GROUP, "first", 0, [event_id], idle=61000)
        with monkeypatch.context() as partial:
            partial.setattr(pipeline.bot_registry, "dispatch_to_bots", lambda *args, **kwargs: [
                {"bot_name": "scanning_bot", "malicious": False, "confidence": 0.9},
                {"bot_name": "ddos_bot", "malicious": "false", "confidence": 1.0},
            ])
            pipeline.consume(cache, "second", "0-0")
        assert cache.hkeys(f"{stream}:partial:{event_id}") == ["scanning_bot"]
        assert api.get("/api/alerts").json() == []
        notify.assert_not_called()
        cache.xclaim(stream, pipeline.GROUP, "second", 0, [event_id], idle=61000)
        assert api.post("/api/flows", json=FLOW).status_code == 202
        normal = dict(FLOW, flow_id="control", pkts_in=120, bytes_in=84000, duration=20)
        assert api.post("/api/flows", json=normal).status_code == 202
        with TestClient(ai_service.app) as ai:
            from urllib.parse import urlsplit
            monkeypatch.setattr("requests.post", lambda url, json, timeout: ai.post(urlsplit(url).path, json=json))
            before = sum(b["predictions_count"] for b in ai.get("/bots").json())
            pipeline.consume(cache, "second", "0-0")
            assert sum(b["predictions_count"] for b in ai.get("/bots").json()) - before == 9
        notify.assert_called_once()
        assert notify.call_args.args[0].attack_type == "DDoS"
        assert not cache.exists(f"{stream}:partial:{event_id}")
        assert cache.xlen(stream) == 0
        assert cache.xpending(stream, pipeline.GROUP)["pending"] == 0
        assert len(api.get("/api/flows").json()) == 2
        alerts = api.get("/api/alerts").json()
        assert sorted(a["status"] for a in alerts) == ["NEW", "RESOLVED"]
        assert next(a for a in alerts if a["status"] == "NEW")["attack_type"] == "DDoS"
        bad = cache.xadd(stream, {"flow": "invalid"})
        pipeline.consume(cache, "first", "0-0")
        cache.xclaim(stream, pipeline.GROUP, "first", 0, [bad], idle=61000,
                     retrycount=pipeline.MAX_DELIVERIES - 1)
        pipeline.consume(cache, "second", "0-0")
        assert cache.xrange(stream + ":failed")[0][1]["event_id"] == bad
        assert cache.xpending(stream, pipeline.GROUP)["pending"] == 0
    finally:
        cache.delete(stream, stream + ":failed")
        cache.close()
        engine.dispose()


def test_failed_commit_neither_notifies_nor_acknowledges(monkeypatch):
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from app.db.models import NetworkFlow, ThreatAlert
    from app.schemas.flow import NetworkFlowCreate

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(pipeline, "SessionLocal", sessions)
    monkeypatch.setattr(pipeline, "collect_predictions", lambda *_: {
        "ddos_bot": {"malicious": True, "confidence": 0.98, "category": "DDoS"}
    })
    notify = Mock()
    monkeypatch.setattr(pipeline.notification_service, "notify_alert_background", notify)
    cache = Mock()

    @event.listens_for(sessions, "before_commit")
    def fail_commit(session):
        raise RuntimeError("database offline")

    try:
        with pytest.raises(RuntimeError, match="database offline"):
            pipeline.process_entry(cache, "1-0", {"flow": NetworkFlowCreate(**FLOW).model_dump_json()})
        notify.assert_not_called()
        cache.pipeline.assert_not_called()
        with sessions() as db:
            assert db.query(NetworkFlow).count() == db.query(ThreatAlert).count() == 0
    finally:
        engine.dispose()
