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


WINDOW = dict(window_id="b" * 32, bytes_in=70000, bytes_out=14000, pkts_in=100, pkts_out=20,
              duration=30.3)


def test_laptop_window_boundary(api, monkeypatch):
    enqueue = Mock(return_value="1-0")
    monkeypatch.setattr(pipeline, "enqueue_window", enqueue)
    for invalid in [dict(peer="private"), dict(src_ip="192.0.2.1"), dict(duration=1),
                    dict(pkts_in=0, pkts_out=0), dict(bytes_out=-1)]:
        assert api.post("/api/flows/laptop", json={**WINDOW, **invalid}).status_code == 422
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: {"id": "viewer"})
    assert api.post("/api/flows/laptop", json=WINDOW).status_code == 403
    enqueue.assert_not_called()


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
        from app.services import bot_health
        from app.db.models import BotMetric
        with sessions() as db:
            assert sum(m.predictions_count for m in db.query(BotMetric)) == 10
        with TestClient(ai_service.app) as ai:
            monkeypatch.setattr("requests.post", lambda url, json, timeout: ai.post(urlsplit(url).path, json=json))
            assert api.post("/api/flows/laptop", json=WINDOW).status_code == 202
            assert api.post("/api/flows/laptop", json=WINDOW).status_code == 429
            pipeline.consume(cache, "second", "0-0")
            cache.delete(stream + ":rate:test")
            assert api.post("/api/flows/laptop", json=WINDOW).status_code == 202
            pipeline.consume(cache, "second", "0-0")
        laptop = api.get("/api/flows/laptop-" + WINDOW["window_id"]).json()
        assert laptop["src_ip"] == laptop["dst_ip"] == "0.0.0.0"
        assert laptop["src_port"] == laptop["dst_port"] == 0
        alert = next(a for a in api.get("/api/alerts").json() if a["title"].startswith("Laptop TCP"))
        assert set(alert["bot_scores"]) == {"ddos_bot", "exfiltration_bot"}
        monkeypatch.setattr(bot_health, "SessionLocal", sessions)
        monkeypatch.setattr(bot_health, "_fetch_remote_bots", lambda: (True, {
            name: dict(predictions_count=0, threats_detected=0) for name in bot_health.SPECIALIST_BOTS
        }, 1))
        bot_health.refresh_bot_metrics()
        with sessions() as db:
            assert sum(m.predictions_count for m in db.query(BotMetric)) == 12
            assert db.query(BotMetric).filter_by(bot_name="ddos_bot").one().threats_detected >= 1
        # Replay the aggregate counts and model score of a short upload.
        votes = {"exfiltration_bot": {"malicious": True, "confidence": 0.83, "category": "Data Exfiltration"},
                 "ddos_bot": {"malicious": False, "confidence": 0.9}}
        notify.reset_mock()
        with monkeypatch.context() as upload:
            upload.setattr(pipeline, "collect_predictions", lambda *_: {k: v.copy() for k, v in votes.items()})
            for index in range(2):
                cache.delete(stream + ":rate:test")
                window = dict(WINDOW, window_id=uuid.uuid4().hex, duration=33.1396,
                              bytes_in=31174, bytes_out=1011783)
                assert api.post("/api/flows/laptop", json=window).status_code == 202
                pipeline.consume(cache, "second", "0-0")
                assert notify.call_count == index
                with sessions() as db:
                    metric = db.query(BotMetric).filter_by(bot_name="exfiltration_bot").one()
                    assert metric.threats_detected == index
            records = api.get("/api/alerts").json()
            assert any(a["status"] == "RESOLVED" and a["evidence"].get("upload_review") == "observe"
                       for a in records)
            assert notify.call_args.args[0].evidence["upload_review"] == "sustained"
        bad = cache.xadd(stream, {"flow": "invalid"})
        pipeline.consume(cache, "first", "0-0")
        cache.xclaim(stream, pipeline.GROUP, "first", 0, [bad], idle=61000,
                     retrycount=pipeline.MAX_DELIVERIES - 1)
        pipeline.consume(cache, "second", "0-0")
        assert cache.xrange(stream + ":failed")[0][1]["event_id"] == bad
        assert cache.xpending(stream, pipeline.GROUP)["pending"] == 0
    finally:
        for key in cache.scan_iter(match=stream + "*"):
            cache.delete(key)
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


def test_aggregate_thresholds():
    from app.ingest.local_review import screen_laptop_predictions
    from app.schemas.flow import LaptopWindow

    votes = {name: dict(malicious=True, confidence=0.9) for name in ("ddos_bot", "exfiltration_bot")}
    quiet = LaptopWindow(**WINDOW).as_flow()
    assert all(not v["malicious"] for v in screen_laptop_predictions(quiet, votes).values())
    busy = quiet.model_copy(update={"pkts_in": 400000, "bytes_out": 900000})
    assert all(v["malicious"] for v in screen_laptop_predictions(busy, votes).values())
    assert not screen_laptop_predictions(busy.model_copy(update={"bytes_in": 0}), votes)["exfiltration_bot"]["malicious"]


@pytest.mark.parametrize("sent,score,repeated,expected", [
    (1011783, 0.83, False, "observe"),
    (1011783, 0.83, True, "sustained"),
    (10000000, 0.94, False, "observe"),
    (9999999, 0.99, False, "observe"),
    (10000000, 0.95, False, "large"),
    (10000000, 0.79, True, None),
])
def test_upload_escalation(sent, score, repeated, expected):
    from app.ingest.local_review import screen_laptop_predictions, upload_review
    from app.schemas.flow import LaptopWindow

    window = LaptopWindow(**dict(WINDOW, bytes_in=31174, bytes_out=sent)).as_flow()
    votes = {"exfiltration_bot": dict(malicious=True, confidence=score),
             "ddos_bot": dict(malicious=True, confidence=0.9)}
    screened = screen_laptop_predictions(window.model_copy(update={"pkts_in": 400000}), votes)
    assert screened["ddos_bot"]["malicious"]
    assert upload_review(window, screened["exfiltration_bot"], repeated) == expected


def test_optional_summary_is_numeric_only(api, monkeypatch):
    summary = dict(sockets_seen=8, unique_peers=3, new_sockets=2, samples=11,
                   mean_observed_seconds=14.2, peak_segments_per_second=22.1,
                   segment_rate_stddev=3.1, truncated=False)
    enqueue = Mock(return_value="1-0")
    monkeypatch.setattr(pipeline, "enqueue_window", enqueue)
    for invalid in [dict(peer="private"), dict(unique_peers=10), dict(new_sockets="2"),
                    dict(system={"OutRsts": 2}), dict(samples=-1)]:
        assert api.post("/api/flows/laptop", json=dict(WINDOW, summary={**summary, **invalid})).status_code == 422
    enqueue.assert_not_called()
    assert api.post("/api/flows/laptop", json=dict(WINDOW, summary=summary)).status_code == 202
    assert enqueue.call_args.args[1].extra_metadata == {"source": "laptop_totals", "summary": summary}
    assert api.post("/api/flows/laptop", json=WINDOW).status_code == 202
    assert enqueue.call_args.args[1].extra_metadata == {"source": "laptop_totals"}
