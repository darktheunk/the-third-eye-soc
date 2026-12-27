"""Optional Redis Streams intake. SQL remains the dashboard's source of truth."""
import asyncio
import json
import logging
import os
import socket
import math
import uuid
from functools import lru_cache

from redis.exceptions import ResponseError

from app.config import settings
from app.controller.bot_registry import bot_registry
from app.notifications.service import notification_service
from app.controller.main_controller import evaluate_flow_fusion
from app.db.models import NetworkFlow
from app.db.session import SessionLocal
from app.schemas.flow import NetworkFlowCreate
from app.streaming.redis_client import get_redis_client

log = logging.getLogger(__name__)
GROUP = "soc_sql_fusion_v1"


@lru_cache(maxsize=1)
def client():
    return get_redis_client()


def enqueue(flow: NetworkFlowCreate):
    return client().xadd(settings.FLOW_STREAM, {"flow": flow.model_dump_json()})


def ensure_group(cache):
    try:
        cache.xgroup_create(settings.FLOW_STREAM, GROUP, id="0", mkstream=True)
    except ResponseError as exc:
        if not str(exc).startswith("BUSYGROUP"):
            raise


MAX_DELIVERIES = 5


def collect_predictions(cache, checkpoint, payload):
    expected = set(bot_registry.eligible_bots(payload))
    predictions = {name: json.loads(raw) for name, raw in cache.hgetall(checkpoint).items()
                   if name in expected}
    missing = expected.difference(predictions)
    if missing:
        results = bot_registry.dispatch_to_bots(payload, only=missing)
        for result in results:
            name = result.get("bot_name")
            score = result.get("confidence")
            if (name in missing and type(result.get("malicious")) is bool
                    and type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 1):
                predictions[name] = result
        if predictions:
            with cache.pipeline() as pipe:
                pipe.hset(checkpoint, mapping={k: json.dumps(v) for k, v in predictions.items()})
                pipe.expire(checkpoint, 3600)
                pipe.execute()
    if not expected or expected.difference(predictions):
        raise RuntimeError("Incomplete predictions")
    return predictions


def finish(cache, event_id, failed=None):
    stream = settings.FLOW_STREAM
    if failed is not None:
        # Stop before acknowledging if the failed stream cannot accept the record.
        cache.eval("""
            if redis.call('XPENDING', KEYS[1], ARGV[1], ARGV[2], ARGV[2], 1)[1] then
                redis.call('XADD', KEYS[2], '*', 'event_id', ARGV[2], 'flow', ARGV[3], 'error', ARGV[4])
                redis.call('XACK', KEYS[1], ARGV[1], ARGV[2])
                redis.call('XDEL', KEYS[1], ARGV[2])
                redis.call('DEL', KEYS[3])
            end
            return 1
        """, 3, stream, stream + ":failed", f"{stream}:partial:{event_id}",
                   GROUP, event_id, failed["flow"], failed["error"])
        return
    with cache.pipeline() as pipe:
        pipe.xack(stream, GROUP, event_id)
        pipe.xdel(stream, event_id)
        pipe.delete(f"{stream}:partial:{event_id}")
        pipe.execute()


def process_entry(cache, event_id, data):
    flow = NetworkFlowCreate.model_validate_json(data["flow"])
    payload = flow.model_dump()
    pending_alert = None
    with SessionLocal.begin() as db:
        # Reserve the unique flow ID before inference, including on redelivery.
        if not db.query(NetworkFlow.id).filter_by(flow_id=flow.flow_id).first():
            db.add(NetworkFlow(**payload))
            db.flush()
            predictions = collect_predictions(cache, f"{settings.FLOW_STREAM}:partial:{event_id}", {
                **payload,
                "total_packets": flow.pkts_in + flow.pkts_out,
                "total_bytes": flow.bytes_in + flow.bytes_out,
            })
            alert = evaluate_flow_fusion(payload, predictions, db, notify=False)
            db.flush()
            if alert.status == "NEW":
                db.expunge(alert)  # Keep loaded attributes available to the notification thread.
                pending_alert = alert
    if pending_alert is not None:
        try:
            notification_service.notify_alert_background(pending_alert)
        except Exception:
            log.error("Notification dispatch failed for committed event %s", event_id)
    finish(cache, event_id)


def consume(cache, name, cursor):
    stream = settings.FLOW_STREAM
    cursor, pending, *_ = cache.xautoclaim(stream, GROUP, name, 60000, cursor, count=5)
    batches = cache.xreadgroup(GROUP, name, {stream: ">"}, count=5, block=1000)
    for _, entries in [(stream, pending), *batches]:
        for event_id, data in entries:
            try:
                process_entry(cache, event_id, data)
            except Exception as exc:
                info = cache.xpending_range(stream, GROUP, event_id, event_id, 1)
                if info and info[0]["consumer"] == name and info[0]["times_delivered"] >= MAX_DELIVERIES:
                    finish(cache, event_id, {"flow": data.get("flow", ""), "event_id": event_id,
                                             "error": type(exc).__name__})
                    log.error("Moved event %s to failed stream", event_id)
                elif info:
                    log.error("Flow %s pending retry (%s)", event_id, type(exc).__name__)
    return cursor


async def run():
    name = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    cursor = "0-0"
    while True:
        try:
            cache = client()
            await asyncio.to_thread(ensure_group, cache)
            while True:
                cursor = await asyncio.to_thread(consume, cache, name, cursor)
        except Exception as exc:
            log.error("Redis intake unavailable (%s), retrying", type(exc).__name__)
            await asyncio.sleep(5)
