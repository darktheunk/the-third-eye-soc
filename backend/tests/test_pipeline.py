import asyncio
import json
from unittest.mock import Mock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import NetworkFlow, ThreatAlert
from app.services import pipeline


def test_worker_sends_json_and_persists_result(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (NetworkFlow, ThreatAlert):
        model.__table__.create(engine)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(pipeline, "SessionLocal", sessions)
    with sessions.begin() as db:
        db.add(NetworkFlow(flow_id="sample", src_ip="192.0.2.1", dst_ip="192.0.2.2",
                           src_port=1234, dst_port=443, extra_metadata={"sample": True}))

    dispatch = Mock(return_value=[{"bot_name": "test", "malicious": False, "confidence": 0.9}])
    monkeypatch.setattr(pipeline.bot_registry, "dispatch_to_bots", dispatch)

    async def stop_after_poll(_):
        raise asyncio.CancelledError

    monkeypatch.setattr(pipeline.asyncio, "sleep", stop_after_poll)
    asyncio.run(pipeline.process_flows_pipeline())
    dispatch.assert_called_once()
    payload = json.loads(json.dumps(dispatch.call_args.args[0]))
    assert payload["flow_id"] == "sample"
    assert payload["extra_metadata"] == {"sample": True}
    assert payload["duration"] == 0 and payload["timestamp"]
    with sessions() as db:
        assert db.query(ThreatAlert).one().status == "RESOLVED"
