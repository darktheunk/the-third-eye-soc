"""
1. Receive Traffic -> 2. Feature Extractor -> 3. Send to AI Bots -> 4. Redis Event Bus
"""
import time
import uuid
import random
from app.controller.bot_registry import bot_registry
import json
from app.streaming.redis_client import get_redis_client

r = get_redis_client()
STREAM_NAME = "bot:predictions"


def generate_mock_flow():
    is_malicious = random.random() < 0.3
    if is_malicious:
        return {
            "flow_id": str(uuid.uuid4()),
            "src_ip": f"{random.randint(1, 223)}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(0, 255)}",
            "dst_ip": "10.0.0.5",
            "src_port": str(random.randint(1024, 65535)),
            "dst_port": str(random.choice([80, 443, 22, 3389, 53])),
            "protocol": "TCP",
            "packet_count": str(random.randint(5000, 50000)),
            "byte_count": str(random.randint(1000000, 50000000)),
            "duration_ms": str(random.randint(10, 5000))
        }
    else:
        return {
            "flow_id": str(uuid.uuid4()),
            "src_ip": f"192.168.1.{random.randint(2, 254)}",
            "dst_ip": f"10.0.0.{random.randint(2, 254)}",
            "src_port": str(random.randint(1024, 65535)),
            "dst_port": str(random.choice([80, 443, 8080])),
            "protocol": "TCP",
            "packet_count": str(random.randint(1, 50)),
            "byte_count": str(random.randint(100, 5000)),
            "duration_ms": str(random.randint(10, 500))
        }

def publish_flow(flow):
    payload = {
        **flow,
        "duration": float(flow["duration_ms"]) / 1000.0,
        "total_packets": int(flow["packet_count"]),
        "total_bytes": int(flow["byte_count"]),
    }
    predictions = {p["bot_name"]: p for p in bot_registry.dispatch_to_bots(payload)}
    if not predictions:
        raise RuntimeError("No AI predictions received for flow")
    r.xadd(STREAM_NAME, {"flow": json.dumps(flow), "predictions": json.dumps(predictions)})
    return predictions


def start_ingestion(count=10, delay=1.0):
    print(f"[INGEST] Started pipeline. Target Redis: {STREAM_NAME}")
    for _ in range(count):
        predictions = publish_flow(generate_mock_flow())
        print(f"[INGEST] Published predictions from {len(predictions)} bots")
        time.sleep(delay)


if __name__ == "__main__":
    start_ingestion(count=1000, delay=2.0)
