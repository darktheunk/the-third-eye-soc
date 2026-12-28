"""
Standalone Redis-backed transformation of the `the-third-eye-soc` FastAPI backend.

Replaces SQLAlchemy / PostgreSQL / SQLite persistence, DB polling, in-memory
sliding windows, and SQL rate limiting entirely with Redis data structures:
  - Strings (JSON)  : primary records (`alert`, `flow`, `bot`, `blockchain_log`,
                      `dga_domain`, `dns_query`, `notification_pref`, `notification_log`)
  - Sorted Sets     : time-ordered indexes, sliding windows, 1-hour rate limiter
  - Hashes          : severity counts, flow stats, distributed metrics registry
  - Sets            : bot registry index, DGA domain index
  - Streams         : `soc:flows:stream` (AI pipeline) & `bot:predictions` (score fusion)
  - Pub/Sub         : `soc:ws:flows` (real-time push to `/ws/flows` clients)

Requirements:
    pip install fastapi uvicorn redis python-dotenv requests pydantic jinja2 web3 eth-typing<4.2.0

Run:
    export REDIS_URL="redis://localhost:6379/0"
    uvicorn redis_backend:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import json
import logging
import math
import os
import smtplib
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import redis
import redis.asyncio as aioredis
import requests
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, ConfigDict, Field

try:
    from web3 import Web3

    WEB3_AVAILABLE = True
except ImportError:
    Web3 = None
    WEB3_AVAILABLE = False

load_dotenv()


# =============================================================================
# 1. Configuration
# =============================================================================


class Settings:
    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    APP_MODE = os.getenv("APP_MODE", "replay")  # replay | live
    API_HOST = os.getenv("API_HOST", "0.0.0.0")
    API_PORT = int(os.getenv("API_PORT", "8000"))

    AI_SERVICE_URL = os.getenv("AI_SERVICE_URL", "https://cyber-threat-ai-bots.onrender.com").rstrip("/")

    # Redis (primary database + streaming + pub/sub + rate limiter + windowing)
    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB = int(os.getenv("REDIS_DB", "0"))
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
    REDIS_URL = os.getenv(
        "REDIS_URL",
        (
            f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
            if REDIS_PASSWORD
            else f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
        ),
    )

    # Optional TTL retention (seconds; 0 disables expiration)
    FLOW_TTL_SECONDS = int(os.getenv("FLOW_TTL_SECONDS", "0"))
    ALERT_TTL_SECONDS = int(os.getenv("ALERT_TTL_SECONDS", "0"))
    NOTIFICATION_LOG_TTL_SECONDS = int(os.getenv("NOTIFICATION_LOG_TTL_SECONDS", "0"))
    WINDOW_SIZE_SECONDS = int(os.getenv("WINDOW_SIZE_SECONDS", "10"))

    # Stream configuration
    FLOW_STREAM = os.getenv("FLOW_STREAM", "soc:flows:stream")
    FLOW_GROUP = os.getenv("FLOW_GROUP", "flow_pipeline_consumers")
    PREDICTIONS_STREAM = os.getenv("PREDICTIONS_STREAM", "bot:predictions")
    PREDICTIONS_GROUP = os.getenv("PREDICTIONS_GROUP", "score_fusion_consumers")
    CONSUMER_NAME = os.getenv("CONSUMER_NAME", "redis_node_1")
    WS_FLOWS_CHANNEL = os.getenv("WS_FLOWS_CHANNEL", "soc:ws:flows")

    # Web3 & Blockchain Audit Trail
    BLOCKCHAIN_ENABLED = os.getenv("BLOCKCHAIN_ENABLED", "false").lower() == "true"
    WEB3_RPC_URL = os.getenv("WEB3_RPC_URL", "")
    SMART_CONTRACT_ADDRESS = os.getenv("SMART_CONTRACT_ADDRESS", "")
    SIGNER_PRIVATE_KEY = os.getenv("SIGNER_PRIVATE_KEY", "")

    # Detection thresholds
    CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.65"))
    DDOS_PPS_THRESHOLD = int(os.getenv("DDOS_PPS_THRESHOLD", "10000"))
    BEACON_JITTER_TOLERANCE = float(os.getenv("BEACON_JITTER_TOLERANCE", "0.10"))
    DGA_ENTROPY_THRESHOLD = float(os.getenv("DGA_ENTROPY_THRESHOLD", "3.85"))
    EXFILTRATION_OUTBOUND_RATIO = float(os.getenv("EXFILTRATION_OUTBOUND_RATIO", "50.0"))

    # Ingestion settings
    REPLAY_SPEED_MULTIPLIER = float(os.getenv("REPLAY_SPEED_MULTIPLIER", "1.0"))
    CAPTURE_INTERFACE = os.getenv("CAPTURE_INTERFACE", "eth0")

    # Email notifications
    EMAIL_NOTIFICATIONS_ENABLED = os.getenv("EMAIL_NOTIFICATIONS_ENABLED", "true").lower() == "true"
    EMAIL_PROVIDER = os.getenv("EMAIL_PROVIDER", "console").lower()
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "alerts@thethirdeye.sec")
    SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "TheThirdEYE SOC Alerts")
    RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
    SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "")
    DEFAULT_ALERT_EMAILS = [
        e.strip()
        for e in os.getenv("DEFAULT_ALERT_EMAILS", "security-team@thethirdeye.sec").split(",")
        if e.strip()
    ]
    NOTIFICATION_RATE_LIMIT_PER_HOUR = int(os.getenv("NOTIFICATION_RATE_LIMIT_PER_HOUR", "20"))
    NOTIFICATION_RETRY_ATTEMPTS = int(os.getenv("NOTIFICATION_RETRY_ATTEMPTS", "3"))
    FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "https://cyber-threat-detection.vercel.app").rstrip("/")

    # Background tasks toggle (useful for testing)
    ENABLE_BACKGROUND_TASKS = os.getenv("ENABLE_BACKGROUND_TASKS", "true").lower() == "true"

    # Path to existing notification templates
    TEMPLATES_DIR = Path(
        os.getenv(
            "TEMPLATES_DIR",
            str(Path(__file__).resolve().parent / "app" / "notifications" / "templates"),
        )
    )


settings = Settings()


def setup_logger(name: str) -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
        log.setLevel(level)
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
        log.addHandler(handler)
        log.propagate = False
    return log


logger = setup_logger("redis_backend")


# =============================================================================
# 2. Redis Connection Pools (Sync + Async)
# =============================================================================


_sync_pool: Optional[redis.ConnectionPool] = None
_async_pool: Optional[aioredis.ConnectionPool] = None


def get_redis_client() -> redis.Redis:
    """Return a sync Redis client backed by a shared connection pool."""
    global _sync_pool
    if _sync_pool is None:
        _sync_pool = redis.ConnectionPool.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_timeout=10,
            socket_connect_timeout=10,
            socket_keepalive=True,
            retry_on_timeout=True,
        )
    return redis.Redis(connection_pool=_sync_pool)


def get_async_redis_client() -> aioredis.Redis:
    """Return an async Redis client for WebSocket Pub/Sub and async handlers."""
    global _async_pool
    if _async_pool is None:
        _async_pool = aioredis.ConnectionPool.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_timeout=10,
            socket_connect_timeout=10,
            socket_keepalive=True,
            retry_on_timeout=True,
        )
    return aioredis.Redis(connection_pool=_async_pool)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            pass
    return _utcnow().timestamp()


# =============================================================================
# 3. Pydantic Schemas (matching original backend API contracts)
# =============================================================================


class NetworkFlowBase(BaseModel):
    flow_id: str = Field(..., max_length=64)
    src_ip: str = Field(..., max_length=45)
    dst_ip: str = Field(..., max_length=45)
    src_port: int = Field(..., ge=0, le=65535)
    dst_port: int = Field(..., ge=0, le=65535)
    protocol: str = Field("TCP", max_length=10)
    duration: float = 0.0
    bytes_in: int = 0
    bytes_out: int = 0
    pkts_in: int = 0
    pkts_out: int = 0
    tcp_flags: Optional[str] = Field("SYN-ACK", max_length=32)
    flow_rate_bps: Optional[float] = 0.0
    packet_rate_pps: Optional[float] = 0.0
    entropy: Optional[float] = 0.0
    ja3_hash: Optional[str] = Field(None, max_length=64)
    is_attack: bool = False
    attack_type: Optional[str] = Field("BENIGN", max_length=64)
    extra_metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)


class NetworkFlowCreate(NetworkFlowBase):
    pass


class NetworkFlowResponse(NetworkFlowBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    timestamp: datetime


class ThreatAlertBase(BaseModel):
    alert_id: str = Field(..., max_length=64)
    title: str = Field(..., max_length=255)
    description: str
    severity: str = Field(..., description="LOW, MEDIUM, HIGH, CRITICAL")
    attack_type: str = Field(..., max_length=64)
    source_ip: str = Field(..., max_length=45)
    target_ip: str = Field(..., max_length=45)
    target_port: Optional[int] = None
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    contributing_bots: List[str] = Field(default_factory=list)
    bot_scores: Dict[str, float] = Field(default_factory=dict)
    evidence: Dict[str, Any] = Field(default_factory=dict)
    status: str = Field("NEW", description="NEW, INVESTIGATING, RESOLVED, FALSE_POSITIVE")
    blockchain_tx_hash: Optional[str] = Field(None, max_length=66)
    blockchain_verified: bool = False
    blockchain_block_num: Optional[int] = None


class ThreatAlertCreate(ThreatAlertBase):
    pass


class ThreatAlertUpdate(BaseModel):
    status: Optional[str] = None
    blockchain_tx_hash: Optional[str] = None
    blockchain_verified: Optional[bool] = None
    blockchain_block_num: Optional[int] = None


class ThreatAlertResponse(ThreatAlertBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime


class BotMetricBase(BaseModel):
    bot_name: str = Field(..., max_length=64)
    display_name: str = Field(..., max_length=128)
    status: str = Field("HEALTHY", description="HEALTHY, DEGRADED, OFFLINE, INITIALIZING")
    version: str = Field("1.0.0", max_length=32)
    latency_ms: float = 0.0
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    predictions_count: int = 0
    threats_detected: int = 0
    accuracy_score: Optional[float] = 0.9850
    f1_score: Optional[float] = 0.9820


class BotMetricResponse(BotMetricBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    last_heartbeat: datetime


class NotificationPreferenceBase(BaseModel):
    email: str = Field(..., description="Recipient email address")
    name: Optional[str] = Field(None, max_length=128)
    is_enabled: bool = True
    min_severity: str = "MEDIUM"
    notify_critical: bool = True
    notify_high: bool = True
    notify_medium: bool = True
    notify_low: bool = False
    quiet_hours_enabled: bool = False
    quiet_hours_start_utc: int = Field(22, ge=0, le=23)
    quiet_hours_end_utc: int = Field(6, ge=0, le=23)
    rate_limit_per_hour: int = Field(20, ge=1, le=1000)


class NotificationPreferenceCreate(NotificationPreferenceBase):
    pass


class NotificationPreferenceUpdate(BaseModel):
    name: Optional[str] = None
    is_enabled: Optional[bool] = None
    min_severity: Optional[str] = None
    notify_critical: Optional[bool] = None
    notify_high: Optional[bool] = None
    notify_medium: Optional[bool] = None
    notify_low: Optional[bool] = None
    quiet_hours_enabled: Optional[bool] = None
    quiet_hours_start_utc: Optional[int] = Field(None, ge=0, le=23)
    quiet_hours_end_utc: Optional[int] = Field(None, ge=0, le=23)
    rate_limit_per_hour: Optional[int] = Field(None, ge=1, le=1000)


class NotificationPreferenceResponse(NotificationPreferenceBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class NotificationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    alert_id: Optional[str] = None
    recipient: str
    channel: str
    provider: str
    status: str
    subject: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    sent_at: Optional[datetime] = None


class SendTestNotificationRequest(BaseModel):
    email: str
    provider: Optional[str] = None
    severity: Optional[str] = "HIGH"


class SendTestNotificationResponse(BaseModel):
    success: bool
    provider: str
    recipient: str
    message: str
    details: Optional[dict] = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ModeSwitchRequest(BaseModel):
    mode: str  # "live" or "replay"


# =============================================================================
# 4. Redis Repository (replaces SQLAlchemy models, session, and CRUD)
# =============================================================================


class RedisKeyspace:
    FLOW = "soc:flow:{flow_id}"
    FLOWS_TIMELINE = "soc:flows:timeline"
    FLOWS_STATS = "soc:flows:stats"  # hash: total, attacks

    ALERT = "soc:alert:{alert_id}"
    ALERTS_TIMELINE = "soc:alerts:timeline"
    ALERTS_SEVERITY = "soc:alerts:severity"  # hash: CRITICAL, HIGH, MEDIUM, LOW

    BOT = "soc:bot:{bot_name}"
    BOTS_ALL = "soc:bots:all"

    BLOCKCHAIN_LOG = "soc:blockchain:log:{tx_hash}"
    BLOCKCHAIN_BY_ALERT = "soc:blockchain:by_alert:{alert_id}"
    BLOCKCHAIN_BY_HASH = "soc:blockchain:by_hash:{alert_hash}"

    DGA_DOMAIN = "soc:dga:{domain}"
    DGA_ALL = "soc:dga:all"

    DNS_QUERY = "soc:dns:{query_id}"
    DNS_TIMELINE = "soc:dns:timeline"

    NOTIF_PREF = "soc:notif:pref:{pref_id}"
    NOTIF_PREF_EMAIL = "soc:notif:pref_email:{email}"
    NOTIF_PREFS_TIMELINE = "soc:notif:prefs:timeline"

    NOTIF_LOG = "soc:notif:log:{log_id}"
    NOTIF_LOGS_TIMELINE = "soc:notif:logs:timeline"
    NOTIF_RATELIMIT = "soc:notif:ratelimit:{recipient}"

    MODE = "soc:config:mode"
    WINDOW = "soc:window:{src_ip}"
    METRICS_COUNTERS = "soc:metrics:counters"
    METRICS_GAUGES = "soc:metrics:gauges"
    METRICS_START = "soc:metrics:start_time"


class RedisRepository:
    """All persistence, indexing, streaming, and metrics backed purely by Redis."""

    def __init__(self, client_factory=get_redis_client):
        self._client_factory = client_factory

    @property
    def r(self) -> redis.Redis:
        return self._client_factory()

    # -- Helpers ---------------------------------------------------------------

    def _mget_json(self, keys: List[str]) -> List[Dict[str, Any]]:
        if not keys:
            return []
        raw_values = self.r.mget(keys)
        return [json.loads(val) for val in raw_values if val is not None]

    # -- Network Flows ---------------------------------------------------------

    def create_flow(self, data: Dict[str, Any], publish: bool = True) -> Dict[str, Any]:
        now = _utcnow()
        flow_id = data["flow_id"]
        record: Dict[str, Any] = {
            "id": data.get("id") or str(uuid.uuid4()),
            "flow_id": flow_id,
            "src_ip": data["src_ip"],
            "dst_ip": data["dst_ip"],
            "src_port": int(data["src_port"]),
            "dst_port": int(data["dst_port"]),
            "protocol": data.get("protocol", "TCP"),
            "duration": float(data.get("duration") or 0.0),
            "bytes_in": int(data.get("bytes_in") or 0),
            "bytes_out": int(data.get("bytes_out") or 0),
            "pkts_in": int(data.get("pkts_in") or 0),
            "pkts_out": int(data.get("pkts_out") or 0),
            "tcp_flags": data.get("tcp_flags", "SYN-ACK"),
            "flow_rate_bps": float(data.get("flow_rate_bps") or 0.0),
            "packet_rate_pps": float(data.get("packet_rate_pps") or 0.0),
            "entropy": float(data.get("entropy") or 0.0),
            "ja3_hash": data.get("ja3_hash"),
            "is_attack": bool(data.get("is_attack", False)),
            "attack_type": data.get("attack_type", "BENIGN"),
            "extra_metadata": data.get("extra_metadata") or {},
            "timestamp": data.get("timestamp") or now.isoformat(),
        }
        key = RedisKeyspace.FLOW.format(flow_id=flow_id)
        serialized = json.dumps(record)
        score = _parse_ts(record["timestamp"])

        if not self.r.set(key, serialized, nx=True, ex=settings.FLOW_TTL_SECONDS or None):
            raise FileExistsError(f"Flow {flow_id} already exists")

        pipe = self.r.pipeline()
        pipe.zadd(RedisKeyspace.FLOWS_TIMELINE, {flow_id: score})
        pipe.hincrby(RedisKeyspace.FLOWS_STATS, "total", 1)
        if record["is_attack"]:
            pipe.hincrby(RedisKeyspace.FLOWS_STATS, "attacks", 1)
        pipe.hincrby(RedisKeyspace.METRICS_COUNTERS, "flows_ingested", 1)
        if publish:
            pipe.xadd(settings.FLOW_STREAM, {"flow": serialized}, maxlen=10000, approximate=True)
            pipe.publish(settings.WS_FLOWS_CHANNEL, serialized)
        pipe.execute()

        self.add_window_event(record)
        return record

    def get_flow(self, flow_id: str) -> Optional[Dict[str, Any]]:
        raw = self.r.get(RedisKeyspace.FLOW.format(flow_id=flow_id))
        return json.loads(raw) if raw else None

    def get_flows(self, limit: int = 50, skip: int = 0) -> List[Dict[str, Any]]:
        ids = self.r.zrevrange(RedisKeyspace.FLOWS_TIMELINE, skip, skip + limit - 1)
        keys = [RedisKeyspace.FLOW.format(flow_id=fid) for fid in ids]
        records = self._mget_json(keys)
        # Drop stale index members if TTL expired individual flow records.
        if len(records) < len(ids):
            present = {rec["flow_id"] for rec in records}
            stale = [fid for fid in ids if fid not in present]
            if stale:
                self.r.zrem(RedisKeyspace.FLOWS_TIMELINE, *stale)
        return records

    def get_flow_stats(self) -> Dict[str, int]:
        stats = self.r.hgetall(RedisKeyspace.FLOWS_STATS)
        return {
            "total": int(stats.get("total", 0)),
            "attacks": int(stats.get("attacks", 0)),
        }

    # -- Threat Alerts ---------------------------------------------------------

    def create_alert(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now_iso = _utcnow().isoformat()
        alert_id = data.get("alert_id") or str(uuid.uuid4())
        severity = str(data.get("severity", "MEDIUM")).upper()
        record: Dict[str, Any] = {
            "id": data.get("id") or str(uuid.uuid4()),
            "alert_id": alert_id,
            "title": data["title"],
            "description": data["description"],
            "severity": severity,
            "attack_type": data["attack_type"],
            "source_ip": data["source_ip"],
            "target_ip": data["target_ip"],
            "target_port": data.get("target_port"),
            "confidence_score": float(data["confidence_score"]),
            "contributing_bots": list(data.get("contributing_bots") or []),
            "bot_scores": dict(data.get("bot_scores") or {}),
            "evidence": dict(data.get("evidence") or {}),
            "status": str(data.get("status", "NEW")).upper(),
            "blockchain_tx_hash": data.get("blockchain_tx_hash"),
            "blockchain_verified": bool(data.get("blockchain_verified", False)),
            "blockchain_block_num": data.get("blockchain_block_num"),
            "created_at": data.get("created_at") or now_iso,
            "updated_at": data.get("updated_at") or now_iso,
        }
        key = RedisKeyspace.ALERT.format(alert_id=alert_id)
        if not self.r.set(key, json.dumps(record), nx=True, ex=settings.ALERT_TTL_SECONDS or None):
            raise FileExistsError(f"Alert {alert_id} already exists")

        score = _parse_ts(record["created_at"])
        pipe = self.r.pipeline()
        pipe.zadd(RedisKeyspace.ALERTS_TIMELINE, {alert_id: score})
        pipe.hincrby(RedisKeyspace.ALERTS_SEVERITY, severity, 1)
        pipe.hincrby(RedisKeyspace.METRICS_COUNTERS, "alerts_created", 1)
        pipe.execute()
        return record

    def get_alert(self, alert_id: str) -> Optional[Dict[str, Any]]:
        raw = self.r.get(RedisKeyspace.ALERT.format(alert_id=alert_id))
        return json.loads(raw) if raw else None

    def get_alerts(self, limit: int = 100, skip: int = 0) -> List[Dict[str, Any]]:
        ids = self.r.zrevrange(RedisKeyspace.ALERTS_TIMELINE, skip, skip + limit - 1)
        keys = [RedisKeyspace.ALERT.format(alert_id=aid) for aid in ids]
        records = self._mget_json(keys)
        if len(records) < len(ids):
            present = {rec["alert_id"] for rec in records}
            stale = [aid for aid in ids if aid not in present]
            if stale:
                self.r.zrem(RedisKeyspace.ALERTS_TIMELINE, *stale)
        return records

    def update_alert(self, alert_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        key = RedisKeyspace.ALERT.format(alert_id=alert_id)
        with self.r.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(key)
                    raw = pipe.get(key)
                    if not raw:
                        pipe.unwatch()
                        return None
                    record = json.loads(raw)
                    old_sev = str(record.get("severity", "UNKNOWN")).upper()
                    for field, value in updates.items():
                        record[field] = value
                    record["updated_at"] = _utcnow().isoformat()
                    new_sev = str(record.get("severity", "UNKNOWN")).upper()

                    pipe.multi()
                    pipe.set(key, json.dumps(record), ex=settings.ALERT_TTL_SECONDS or None)
                    if new_sev != old_sev:
                        pipe.hincrby(RedisKeyspace.ALERTS_SEVERITY, old_sev, -1)
                        pipe.hincrby(RedisKeyspace.ALERTS_SEVERITY, new_sev, 1)
                    pipe.execute()
                    return record
                except redis.WatchError:
                    continue

    def delete_alert(self, alert_id: str) -> bool:
        key = RedisKeyspace.ALERT.format(alert_id=alert_id)
        with self.r.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(key)
                    raw = pipe.get(key)
                    if not raw:
                        pipe.unwatch()
                        return False
                    record = json.loads(raw)
                    sev = str(record.get("severity", "UNKNOWN")).upper()
                    pipe.multi()
                    pipe.delete(key)
                    pipe.zrem(RedisKeyspace.ALERTS_TIMELINE, alert_id)
                    pipe.hincrby(RedisKeyspace.ALERTS_SEVERITY, sev, -1)
                    pipe.execute()
                    return True
                except redis.WatchError:
                    continue

    def get_alert_severity_counts(self) -> Dict[str, int]:
        raw = self.r.hgetall(RedisKeyspace.ALERTS_SEVERITY)
        return {k: max(0, int(v)) for k, v in raw.items()}

    # -- Bot Metrics -----------------------------------------------------------

    def upsert_bot_metric(self, bot_name: str, data: Dict[str, Any]) -> Dict[str, Any]:
        existing = self.get_bot_metric(bot_name) or {}
        record: Dict[str, Any] = {
            "id": existing.get("id") or data.get("id") or str(uuid.uuid4()),
            "bot_name": bot_name,
            "display_name": str(data.get("display_name", existing.get("display_name", bot_name))),
            "status": str(data.get("status", "HEALTHY")).upper(),
            "version": str(data.get("version", "1.0.0")),
            "latency_ms": float(data.get("latency_ms", 0.0)),
            "cpu_percent": float(data.get("cpu_percent", existing.get("cpu_percent", 0.0))),
            "memory_mb": float(data.get("memory_mb", existing.get("memory_mb", 0.0))),
            "predictions_count": int(data.get("predictions_count", existing.get("predictions_count", 0))),
            "threats_detected": int(data.get("threats_detected", existing.get("threats_detected", 0))),
            "accuracy_score": float(data.get("accuracy_score", 0.9850)),
            "f1_score": float(data.get("f1_score", 0.9820)),
            "last_heartbeat": data.get("last_heartbeat") or _utcnow().isoformat(),
        }
        pipe = self.r.pipeline()
        pipe.set(RedisKeyspace.BOT.format(bot_name=bot_name), json.dumps(record))
        pipe.sadd(RedisKeyspace.BOTS_ALL, bot_name)
        pipe.execute()
        return record

    def get_bot_metric(self, bot_name: str) -> Optional[Dict[str, Any]]:
        raw = self.r.get(RedisKeyspace.BOT.format(bot_name=bot_name))
        return json.loads(raw) if raw else None

    def get_bot_metrics(self) -> List[Dict[str, Any]]:
        names = sorted(self.r.smembers(RedisKeyspace.BOTS_ALL))
        keys = [RedisKeyspace.BOT.format(bot_name=name) for name in names]
        return self._mget_json(keys)

    # -- Blockchain Logs -------------------------------------------------------

    def create_blockchain_log(
        self,
        alert_id: str,
        alert_hash: str,
        tx_hash: str,
        block_number: int,
        contract_address: str,
        sender_address: str,
        gas_used: int = 45000,
    ) -> Dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "alert_id": alert_id,
            "alert_hash": alert_hash,
            "tx_hash": tx_hash,
            "block_number": int(block_number),
            "contract_address": contract_address,
            "sender_address": sender_address,
            "gas_used": int(gas_used),
            "verified_at": _utcnow().isoformat(),
        }
        pipe = self.r.pipeline()
        pipe.set(RedisKeyspace.BLOCKCHAIN_LOG.format(tx_hash=tx_hash), json.dumps(record))
        pipe.set(RedisKeyspace.BLOCKCHAIN_BY_HASH.format(alert_hash=alert_hash), tx_hash)
        pipe.rpush(RedisKeyspace.BLOCKCHAIN_BY_ALERT.format(alert_id=alert_id), tx_hash)
        pipe.execute()
        return record

    # -- DGA Domains & DNS Queries --------------------------------------------

    def save_dga_domain(self, data: Dict[str, Any]) -> Dict[str, Any]:
        domain = data["domain"].lower()
        record = {
            "id": data.get("id") or str(uuid.uuid4()),
            "domain": domain,
            "family": data.get("family", "benign"),
            "entropy": float(data.get("entropy", 0.0)),
            "vowel_ratio": float(data.get("vowel_ratio", 0.0)),
            "length": int(data.get("length", len(domain))),
            "is_dga": bool(data.get("is_dga", False)),
            "confidence": float(data.get("confidence", 0.0)),
            "created_at": data.get("created_at") or _utcnow().isoformat(),
        }
        pipe = self.r.pipeline()
        pipe.set(RedisKeyspace.DGA_DOMAIN.format(domain=domain), json.dumps(record))
        pipe.sadd(RedisKeyspace.DGA_ALL, domain)
        pipe.execute()
        return record

    def save_dns_query(self, data: Dict[str, Any]) -> Dict[str, Any]:
        query_id = data["query_id"]
        now_iso = _utcnow().isoformat()
        record = {
            "id": data.get("id") or str(uuid.uuid4()),
            "query_id": query_id,
            "client_ip": data["client_ip"],
            "server_ip": data.get("server_ip", "8.8.8.8"),
            "query_name": data["query_name"],
            "query_type": data.get("query_type", "A"),
            "response_code": data.get("response_code", "NOERROR"),
            "payload_size_bytes": int(data.get("payload_size_bytes", 0)),
            "entropy": float(data.get("entropy", 0.0)),
            "is_tunneling": bool(data.get("is_tunneling", False)),
            "tunneling_score": float(data.get("tunneling_score", 0.0)),
            "timestamp": data.get("timestamp") or now_iso,
        }
        pipe = self.r.pipeline()
        pipe.set(RedisKeyspace.DNS_QUERY.format(query_id=query_id), json.dumps(record))
        pipe.zadd(RedisKeyspace.DNS_TIMELINE, {query_id: _parse_ts(record["timestamp"])})
        pipe.execute()
        return record

    # -- Notification Preferences ---------------------------------------------

    def list_preferences(self) -> List[Dict[str, Any]]:
        ids = self.r.zrevrange(RedisKeyspace.NOTIF_PREFS_TIMELINE, 0, -1)
        keys = [RedisKeyspace.NOTIF_PREF.format(pref_id=pid) for pid in ids]
        return self._mget_json(keys)

    def list_enabled_preferences(self) -> List[Dict[str, Any]]:
        return [p for p in self.list_preferences() if p.get("is_enabled", True)]

    def get_preference(self, pref_id: str) -> Optional[Dict[str, Any]]:
        raw = self.r.get(RedisKeyspace.NOTIF_PREF.format(pref_id=pref_id))
        return json.loads(raw) if raw else None

    def get_preference_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        pref_id = self.r.get(RedisKeyspace.NOTIF_PREF_EMAIL.format(email=email.lower()))
        if not pref_id:
            return None
        return self.get_preference(pref_id)

    def upsert_preference(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        email_key = payload["email"].lower()
        existing = self.get_preference_by_email(email_key)
        now_iso = _utcnow().isoformat()
        if existing:
            for field, value in payload.items():
                existing[field] = value
            existing["updated_at"] = now_iso
            self.r.set(RedisKeyspace.NOTIF_PREF.format(pref_id=existing["id"]), json.dumps(existing))
            return existing

        pref_id = str(uuid.uuid4())
        record = {
            "id": pref_id,
            **payload,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        pipe = self.r.pipeline()
        pipe.set(RedisKeyspace.NOTIF_PREF.format(pref_id=pref_id), json.dumps(record))
        pipe.set(RedisKeyspace.NOTIF_PREF_EMAIL.format(email=email_key), pref_id)
        pipe.zadd(RedisKeyspace.NOTIF_PREFS_TIMELINE, {pref_id: _parse_ts(now_iso)})
        pipe.execute()
        return record

    def update_preference(self, pref_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        existing = self.get_preference(pref_id)
        if not existing:
            return None
        for field, value in updates.items():
            existing[field] = value
        existing["updated_at"] = _utcnow().isoformat()
        self.r.set(RedisKeyspace.NOTIF_PREF.format(pref_id=pref_id), json.dumps(existing))
        return existing

    def delete_preference(self, pref_id: str) -> bool:
        existing = self.get_preference(pref_id)
        if not existing:
            return False
        pipe = self.r.pipeline()
        pipe.delete(RedisKeyspace.NOTIF_PREF.format(pref_id=pref_id))
        pipe.delete(RedisKeyspace.NOTIF_PREF_EMAIL.format(email=existing["email"].lower()))
        pipe.zrem(RedisKeyspace.NOTIF_PREFS_TIMELINE, pref_id)
        pipe.execute()
        return True

    # -- Notification Logs & Sliding-Window Rate Limiter ----------------------

    def add_notification_log(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        log_id = entry.get("id") or str(uuid.uuid4())
        now_iso = entry.get("sent_at") or _utcnow().isoformat()
        record = {
            "id": log_id,
            "alert_id": entry.get("alert_id"),
            "recipient": entry["recipient"],
            "channel": entry.get("channel", "email"),
            "provider": entry.get("provider", "console"),
            "status": entry["status"],
            "subject": entry.get("subject"),
            "error_message": entry.get("error_message"),
            "retry_count": int(entry.get("retry_count", 0)),
            "sent_at": now_iso,
        }
        ts = _parse_ts(now_iso)
        pipe = self.r.pipeline()
        pipe.set(
            RedisKeyspace.NOTIF_LOG.format(log_id=log_id),
            json.dumps(record),
            ex=settings.NOTIFICATION_LOG_TTL_SECONDS or None,
        )
        pipe.zadd(RedisKeyspace.NOTIF_LOGS_TIMELINE, {log_id: ts})
        if record["status"] == "SUCCESS":
            rl_key = RedisKeyspace.NOTIF_RATELIMIT.format(recipient=record["recipient"].lower())
            pipe.zadd(rl_key, {log_id: ts})
            pipe.expire(rl_key, 3600)
        pipe.execute()
        return record

    def list_notification_logs(
        self,
        recipient: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        fetch_count = limit if not (recipient or status_filter) else max(limit * 5, 500)
        ids = self.r.zrevrange(RedisKeyspace.NOTIF_LOGS_TIMELINE, 0, fetch_count - 1)
        keys = [RedisKeyspace.NOTIF_LOG.format(log_id=lid) for lid in ids]
        results = []
        target_status = status_filter.upper() if status_filter else None
        for rec in self._mget_json(keys):
            if recipient and rec.get("recipient") != recipient:
                continue
            if target_status and rec.get("status") != target_status:
                continue
            results.append(rec)
            if len(results) >= limit:
                break
        return results

    def check_rate_limit(self, recipient: str, limit_per_hour: int) -> Tuple[bool, int]:
        """O(log N) Redis sorted-set sliding-window check over the last 3600 seconds."""
        now_ts = time.time()
        cutoff = now_ts - 3600
        key = RedisKeyspace.NOTIF_RATELIMIT.format(recipient=recipient.lower())
        try:
            pipe = self.r.pipeline()
            pipe.zremrangebyscore(key, 0, cutoff)
            pipe.zcard(key)
            _, count = pipe.execute()
            return (count < limit_per_hour), int(count)
        except Exception as exc:
            logger.error("Error checking Redis rate limit for %s: %s", recipient, exc)
            return True, 0

    # -- Sliding Window Manager (distributed across workers) ------------------

    def add_window_event(self, event: Dict[str, Any], window_seconds: Optional[int] = None) -> None:
        src_ip = event.get("src_ip")
        if not src_ip:
            return
        win = window_seconds or settings.WINDOW_SIZE_SECONDS
        now_ts = time.time()
        cutoff = now_ts - win
        key = RedisKeyspace.WINDOW.format(src_ip=src_ip)
        member = json.dumps(
            {
                "flow_id": event.get("flow_id") or str(uuid.uuid4()),
                "dst_port": event.get("dst_port"),
                "bytes_out": int(event.get("bytes_out", 0)),
            }
        )
        pipe = self.r.pipeline()
        pipe.zadd(key, {member: now_ts})
        pipe.zremrangebyscore(key, 0, cutoff)
        pipe.expire(key, win * 2)
        pipe.execute()

    def get_window_stats(self, src_ip: str, window_seconds: Optional[int] = None) -> Dict[str, int]:
        win = window_seconds or settings.WINDOW_SIZE_SECONDS
        cutoff = time.time() - win
        key = RedisKeyspace.WINDOW.format(src_ip=src_ip)
        self.r.zremrangebyscore(key, 0, cutoff)
        raw_events = self.r.zrange(key, 0, -1)
        if not raw_events:
            return {"count": 0, "unique_ports": 0, "total_bytes": 0}
        events = [json.loads(item) for item in raw_events]
        unique_ports = len({e.get("dst_port") for e in events if e.get("dst_port") is not None})
        total_bytes = sum(int(e.get("bytes_out", 0)) for e in events)
        return {"count": len(events), "unique_ports": unique_ports, "total_bytes": total_bytes}

    # -- Runtime Mode & Metrics -----------------------------------------------

    def get_mode(self) -> str:
        return self.r.get(RedisKeyspace.MODE) or settings.APP_MODE

    def set_mode(self, mode: str) -> str:
        self.r.set(RedisKeyspace.MODE, mode)
        settings.APP_MODE = mode
        return mode

    def ensure_metrics_start(self) -> None:
        self.r.setnx(RedisKeyspace.METRICS_START, str(time.time()))

    def increment_metric(self, metric_name: str, amount: int = 1) -> int:
        return int(self.r.hincrby(RedisKeyspace.METRICS_COUNTERS, metric_name, amount))

    def set_gauge(self, metric_name: str, value: float) -> None:
        self.r.hset(RedisKeyspace.METRICS_GAUGES, metric_name, str(value))

    def get_metrics_summary(self) -> Dict[str, Any]:
        self.ensure_metrics_start()
        counters = {k: int(v) for k, v in self.r.hgetall(RedisKeyspace.METRICS_COUNTERS).items()}
        gauges = {k: float(v) for k, v in self.r.hgetall(RedisKeyspace.METRICS_GAUGES).items()}
        start_time = float(self.r.get(RedisKeyspace.METRICS_START) or time.time())
        elapsed = max(time.time() - start_time, 1e-6)
        throughput = round(counters.get("flows_ingested", 0) / elapsed, 2)
        return {
            "counters": counters,
            "gauges": gauges,
            "throughput_fps": throughput,
            "uptime_seconds": round(elapsed, 2),
        }

    # -- Redis Streams helpers ------------------------------------------------

    def ensure_stream_group(self, stream_name: str, group_name: str) -> None:
        try:
            self.r.xgroup_create(stream_name, group_name, id="0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise


store = RedisRepository()


# =============================================================================
# 5. Auth (Supabase JWT validation — unchanged from original)
# =============================================================================

bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(401, "Sign in again", headers={"WWW-Authenticate": "Bearer"})


def verify_token(token: str) -> dict:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_ANON_KEY", "")
    if not url.startswith("https://") or not key:
        raise HTTPException(503, "Authentication is not configured")
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise unauthorized()
    try:
        response = requests.get(
            f"{url}/auth/v1/user",
            headers={"apikey": key, "Authorization": f"Bearer {token}"},
            timeout=(3, 5),
            allow_redirects=False,
        )
        if response.status_code in (400, 401, 403):
            raise unauthorized()
        if response.status_code != 200:
            raise HTTPException(503, "Authentication unavailable")
        user = response.json()
    except (requests.RequestException, ValueError):
        raise HTTPException(503, "Authentication unavailable") from None
    if not isinstance(user, dict) or not user.get("id") or user.get("is_anonymous"):
        raise unauthorized()
    return user


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not credentials:
        raise unauthorized()
    return verify_token(credentials.credentials)


def require_operator(user: dict = Depends(current_user)) -> None:
    if (user.get("app_metadata") or {}).get("role") not in ("operator", "admin"):
        raise HTTPException(403, "Operator access required")


def telemetry_access(request: Request, user: dict = Depends(current_user)) -> None:
    if request.method != "GET":
        require_operator(user)


# =============================================================================
# 6. Blockchain Hasher & Web3 Client
# =============================================================================

ALERT_LOG_ABI = json.loads(
    """
[
    {"anonymous":false,"inputs":[{"indexed":true,"internalType":"bytes32","name":"alertHash","type":"bytes32"},{"indexed":false,"internalType":"uint256","name":"timestamp","type":"uint256"},{"indexed":false,"internalType":"address","name":"sender","type":"address"}],"name":"AlertLogged","type":"event"},
    {"inputs":[{"internalType":"bytes32","name":"alertHash","type":"bytes32"}],"name":"logAlert","outputs":[],"stateMutability":"nonpayable","type":"function"},
    {"inputs":[{"internalType":"bytes32","name":"alertHash","type":"bytes32"}],"name":"verifyAlert","outputs":[{"internalType":"bool","name":"","type":"bool"},{"internalType":"uint256","name":"","type":"uint256"},{"internalType":"address","name":"","type":"address"}],"stateMutability":"view","type":"function"}
]
"""
)


def hash_alert(alert_data: Dict[str, Any]) -> str:
    core_fields = {
        "alert_id": alert_data.get("alert_id"),
        "title": alert_data.get("title"),
        "severity": alert_data.get("severity"),
        "attack_type": alert_data.get("attack_type"),
        "source_ip": alert_data.get("source_ip"),
        "target_ip": alert_data.get("target_ip"),
        "confidence_score": float(alert_data.get("confidence_score", 0.0)),
    }
    serialized = json.dumps(core_fields, sort_keys=True, separators=(",", ":"))
    return "0x" + hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class BlockchainClient:
    def __init__(self):
        self.enabled = settings.BLOCKCHAIN_ENABLED
        self.rpc_url = settings.WEB3_RPC_URL
        self.contract_address = settings.SMART_CONTRACT_ADDRESS
        self.private_key = settings.SIGNER_PRIVATE_KEY

        if self.enabled and WEB3_AVAILABLE and self.rpc_url and self.private_key and Web3 is not None:
            self.w3 = Web3(Web3.HTTPProvider(self.rpc_url))
            self.account = self.w3.eth.account.from_key(self.private_key)
            self.contract = self.w3.eth.contract(address=self.contract_address, abi=ALERT_LOG_ABI)
        else:
            self.w3 = None

    def log_alert_on_chain(self, alert_hash_hex: str) -> dict:
        if not self.enabled or not self.w3:
            return {"status": "disabled", "error": "Blockchain is not enabled or properly configured"}
        try:
            alert_hash_bytes = Web3.to_bytes(hexstr=alert_hash_hex)
            nonce = self.w3.eth.get_transaction_count(self.account.address)
            tx = self.contract.functions.logAlert(alert_hash_bytes).build_transaction(
                {
                    "chainId": self.w3.eth.chain_id,
                    "gas": 100000,
                    "gasPrice": self.w3.eth.gas_price,
                    "nonce": nonce,
                }
            )
            signed_tx = self.w3.eth.account.sign_transaction(tx, private_key=self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed_tx.rawTransaction)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
            return {
                "status": "success",
                "tx_hash": tx_hash.hex(),
                "block_number": receipt.blockNumber,
                "sender": self.account.address,
                "contract": self.contract_address,
            }
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def verify_alert_on_chain(self, alert_hash_hex: str) -> dict:
        if not self.enabled or not self.w3:
            return {"status": "disabled", "error": "Blockchain is not enabled or properly configured"}
        try:
            alert_hash_bytes = Web3.to_bytes(hexstr=alert_hash_hex)
            exists, timestamp, sender = self.contract.functions.verifyAlert(alert_hash_bytes).call()
            return {"status": "success", "verified": exists, "timestamp": timestamp, "sender": sender}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}


blockchain_client = BlockchainClient()


# =============================================================================
# 7. Notifications (rules + providers + Redis sliding-window rate limiter)
# =============================================================================

SEVERITY_LEVELS = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def is_in_quiet_hours(start_hour_utc: int, end_hour_utc: int, current_hour_utc: int) -> bool:
    if start_hour_utc <= end_hour_utc:
        return start_hour_utc <= current_hour_utc < end_hour_utc
    return current_hour_utc >= start_hour_utc or current_hour_utc < end_hour_utc


def evaluate_notification_rules(
    alert: Dict[str, Any],
    preference: Optional[Dict[str, Any]] = None,
    current_time_utc: Optional[datetime] = None,
) -> Tuple[bool, str]:
    now = current_time_utc or _utcnow()
    severity = str(alert.get("severity", "MEDIUM")).upper()

    if preference is not None and not preference.get("is_enabled", True):
        return False, "PREFERENCE_DISABLED"

    if preference is not None:
        min_sev_str = str(preference.get("min_severity") or "MEDIUM").upper()
        if SEVERITY_LEVELS.get(severity, 2) < SEVERITY_LEVELS.get(min_sev_str, 2):
            return False, f"BELOW_MIN_SEVERITY_{min_sev_str}"
        if severity == "CRITICAL" and preference.get("notify_critical") is False:
            return False, "CRITICAL_DISABLED_BY_USER"
        if severity == "HIGH" and preference.get("notify_high") is False:
            return False, "HIGH_DISABLED_BY_USER"
        if severity == "MEDIUM" and preference.get("notify_medium") is False:
            return False, "MEDIUM_DISABLED_BY_USER"
        if severity == "LOW" and not bool(preference.get("notify_low")):
            return False, "LOW_DISABLED_BY_USER"
    elif severity == "LOW":
        return False, "LOW_SEVERITY_SKIPPED_BY_DEFAULT"

    if preference is not None and preference.get("quiet_hours_enabled"):
        if is_in_quiet_hours(
            int(preference.get("quiet_hours_start_utc", 22)),
            int(preference.get("quiet_hours_end_utc", 6)),
            now.hour,
        ):
            if severity == "CRITICAL":
                return True, "CRITICAL_OVERRIDE_QUIET_HOURS"
            return False, "QUIET_HOURS_ACTIVE"

    return True, "ALLOWED"


class _NotificationProvider:
    def __init__(self, name: str):
        self.name = name

    async def send_email(self, to_email: str, subject: str, html_content: str, text_content: str) -> Dict[str, Any]:
        if self.name == "console":
            logger.info("[CONSOLE EMAIL] To=%s | Subject=%s\n%s", to_email, subject, text_content)
            return {"success": True, "provider": "console"}
        if self.name == "smtp":
            return await asyncio.to_thread(self._send_smtp, to_email, subject, html_content, text_content)
        if self.name == "resend":
            return await asyncio.to_thread(self._send_resend, to_email, subject, html_content, text_content)
        if self.name == "sendgrid":
            return await asyncio.to_thread(self._send_sendgrid, to_email, subject, html_content, text_content)
        return {"success": False, "error": f"Unsupported provider: {self.name}"}

    def _send_smtp(self, to_email: str, subject: str, html_content: str, text_content: str) -> Dict[str, Any]:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
            msg["To"] = to_email
            msg.attach(MIMEText(text_content, "plain"))
            msg.attach(MIMEText(html_content, "html"))
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.SMTP_FROM_EMAIL, [to_email], msg.as_string())
            return {"success": True, "provider": "smtp"}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def _send_resend(self, to_email: str, subject: str, html_content: str, text_content: str) -> Dict[str, Any]:
        try:
            resp = requests.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json={
                    "from": f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>",
                    "to": [to_email],
                    "subject": subject,
                    "html": html_content,
                    "text": text_content,
                },
                timeout=15,
            )
            if resp.status_code in (200, 201):
                return {"success": True, "provider": "resend", "data": resp.json()}
            return {"success": False, "error": resp.text}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def _send_sendgrid(self, to_email: str, subject: str, html_content: str, text_content: str) -> Dict[str, Any]:
        try:
            resp = requests.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {settings.SENDGRID_API_KEY}"},
                json={
                    "personalizations": [{"to": [{"email": to_email}]}],
                    "from": {"email": settings.SMTP_FROM_EMAIL, "name": settings.SMTP_FROM_NAME},
                    "subject": subject,
                    "content": [
                        {"type": "text/plain", "value": text_content},
                        {"type": "text/html", "value": html_content},
                    ],
                },
                timeout=15,
            )
            if resp.status_code in (200, 202):
                return {"success": True, "provider": "sendgrid"}
            return {"success": False, "error": resp.text}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


class NotificationService:
    def __init__(self):
        self.jinja_env = (
            Environment(
                loader=FileSystemLoader(str(settings.TEMPLATES_DIR)),
                autoescape=select_autoescape(["html", "xml"]),
            )
            if settings.TEMPLATES_DIR.is_dir()
            else None
        )

    def render_templates(self, alert_data: Dict[str, Any], provider_name: str) -> Dict[str, str]:
        alert_id = alert_data.get("alert_id", "")
        severity = str(alert_data.get("severity", "MEDIUM")).upper()
        title = alert_data.get("title", "Threat Alert")
        incident_url = (
            f"{settings.FRONTEND_BASE_URL}/dashboard?alert_id={alert_id}"
            if alert_id
            else f"{settings.FRONTEND_BASE_URL}/dashboard"
        )
        created_at = alert_data.get("created_at")
        if isinstance(created_at, datetime):
            timestamp_utc = (created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)).strftime(
                "%Y-%m-%d %H:%M:%S UTC"
            )
        elif isinstance(created_at, str) and created_at:
            try:
                parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                timestamp_utc = (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )
            except ValueError:
                timestamp_utc = _utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        else:
            timestamp_utc = _utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        subject = f"[{severity}] Threat Alert: {title} | TheThirdEYE SOC"

        if self.jinja_env is not None:
            try:
                ctx = {
                    "alert": alert_data,
                    "incident_url": incident_url,
                    "frontend_url": settings.FRONTEND_BASE_URL,
                    "timestamp_utc": timestamp_utc,
                    "provider_name": provider_name.upper(),
                }
                return {
                    "subject": subject,
                    "html": self.jinja_env.get_template("alert_email.html").render(ctx),
                    "text": self.jinja_env.get_template("alert_email.txt").render(ctx),
                }
            except Exception as exc:
                logger.warning("Falling back to inline notification template: %s", exc)

        text = (
            f"{subject}\n"
            f"Time: {timestamp_utc}\n"
            f"Attack Type: {alert_data.get('attack_type')}\n"
            f"Source IP: {alert_data.get('source_ip')} -> Target IP: {alert_data.get('target_ip')}\n"
            f"Confidence: {alert_data.get('confidence_score')}\n"
            f"View: {incident_url}\n"
        )
        html = (
            f"<h2>{subject}</h2>"
            f"<p><b>Time:</b> {timestamp_utc}<br>"
            f"<b>Attack Type:</b> {alert_data.get('attack_type')}<br>"
            f"<b>Source -> Target:</b> {alert_data.get('source_ip')} -> {alert_data.get('target_ip')}<br>"
            f"<b>Confidence:</b> {alert_data.get('confidence_score')}</p>"
            f"<p><a href='{incident_url}'>Open Incident Dashboard</a></p>"
        )
        return {"subject": subject, "html": html, "text": text}

    async def _send_with_retry(
        self,
        provider: _NotificationProvider,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        attempt = 0
        last_result = None
        while attempt < max_retries:
            attempt += 1
            result = await provider.send_email(to_email, subject, html_content, text_content)
            last_result = result
            if result.get("success"):
                result["retry_count"] = attempt - 1
                return result
            if attempt < max_retries:
                await asyncio.sleep(2 ** (attempt - 1))
        if last_result is not None:
            last_result["retry_count"] = attempt - 1
        return last_result or {"success": False, "error": "Unknown dispatch error", "retry_count": attempt}

    async def process_alert_notifications(
        self, alert: Dict[str, Any], provider_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if not settings.EMAIL_NOTIFICATIONS_ENABLED:
            return []

        provider = _NotificationProvider((provider_name or settings.EMAIL_PROVIDER).lower())
        rendered = self.render_templates(alert, provider.name)
        enabled_prefs = store.list_enabled_preferences()
        recipients = (
            [{"email": p["email"], "preference": p} for p in enabled_prefs]
            if enabled_prefs
            else [{"email": email, "preference": None} for email in settings.DEFAULT_ALERT_EMAILS if email]
        )

        logs: List[Dict[str, Any]] = []
        alert_id = alert.get("alert_id")
        for target in recipients:
            to_email = target["email"]
            pref = target["preference"]
            rate_limit = int(pref.get("rate_limit_per_hour", settings.NOTIFICATION_RATE_LIMIT_PER_HOUR)) if pref else settings.NOTIFICATION_RATE_LIMIT_PER_HOUR

            should_notify, rule_reason = evaluate_notification_rules(alert, pref)
            if not should_notify:
                status_val = "SKIPPED" if ("SKIPPED" in rule_reason or "DISABLED" in rule_reason) else "QUIET_HOURS"
                logs.append(
                    store.add_notification_log(
                        {
                            "alert_id": alert_id,
                            "recipient": to_email,
                            "provider": provider.name,
                            "status": status_val,
                            "subject": rendered["subject"],
                            "error_message": f"Suppressed by policy: {rule_reason}",
                        }
                    )
                )
                continue

            is_allowed, count = store.check_rate_limit(to_email, rate_limit)
            if not is_allowed:
                logs.append(
                    store.add_notification_log(
                        {
                            "alert_id": alert_id,
                            "recipient": to_email,
                            "provider": provider.name,
                            "status": "RATE_LIMITED",
                            "subject": rendered["subject"],
                            "error_message": f"Rate limit exceeded: {count}/{rate_limit} in last hour",
                        }
                    )
                )
                continue

            send_res = await self._send_with_retry(
                provider,
                to_email,
                rendered["subject"],
                rendered["html"],
                rendered["text"],
                max_retries=settings.NOTIFICATION_RETRY_ATTEMPTS,
            )
            logs.append(
                store.add_notification_log(
                    {
                        "alert_id": alert_id,
                        "recipient": to_email,
                        "provider": provider.name,
                        "status": "SUCCESS" if send_res.get("success") else "FAILED",
                        "subject": rendered["subject"],
                        "error_message": send_res.get("error"),
                        "retry_count": send_res.get("retry_count", 0),
                    }
                )
            )
        return logs

    def notify_alert_background(self, alert: Dict[str, Any], provider_name: Optional[str] = None) -> None:
        def _run() -> None:
            try:
                asyncio.run(self.process_alert_notifications(alert, provider_name))
            except Exception as exc:
                logger.error("Background notification thread error: %s", exc)

        threading.Thread(target=_run, daemon=True).start()

    async def send_test_notification(
        self, to_email: str, provider_name: Optional[str] = None, severity: str = "HIGH"
    ) -> Dict[str, Any]:
        provider = _NotificationProvider((provider_name or settings.EMAIL_PROVIDER).lower())
        simulated_alert = {
            "alert_id": f"test-{uuid.uuid4().hex[:8]}",
            "title": f"Simulated {severity} Threat Alert (Test Dispatch)",
            "description": "This is a verified test alert dispatched from TheThirdEYE Cyber Threat Operations Center.",
            "severity": severity.upper(),
            "attack_type": "SYN_FLOOD_SIMULATION",
            "source_ip": "198.51.100.42",
            "target_ip": "10.0.4.15",
            "target_port": 443,
            "confidence_score": 0.9850,
            "contributing_bots": ["ddos_bot", "beaconing_bot"],
            "bot_scores": {"ddos_bot": 0.992, "beaconing_bot": 0.945},
            "evidence": {
                "flow_rate_bps": 48500000.0,
                "packet_rate_pps": 32400.0,
                "protocol": "TCP",
                "tcp_flags": "SYN",
                "duration": 0.045,
            },
        }
        rendered = self.render_templates(simulated_alert, provider.name)
        send_res = await self._send_with_retry(
            provider, to_email, f"[TEST] {rendered['subject']}", rendered["html"], rendered["text"]
        )
        store.add_notification_log(
            {
                "alert_id": simulated_alert["alert_id"],
                "recipient": to_email,
                "provider": provider.name,
                "status": "SUCCESS" if send_res.get("success") else "FAILED",
                "subject": f"[TEST] {rendered['subject']}",
                "error_message": send_res.get("error"),
                "retry_count": send_res.get("retry_count", 0),
            }
        )
        return {
            "success": send_res.get("success", False),
            "provider": provider.name,
            "recipient": to_email,
            "message": (
                "Test email sent successfully"
                if send_res.get("success")
                else f"Dispatch failed: {send_res.get('error')}"
            ),
            "details": send_res,
        }


notification_service = NotificationService()


# =============================================================================
# 8. Bot Registry, Health Monitor, Score Fusion Controller & Chat
# =============================================================================

SPECIALIST_BOTS = {
    "ddos_bot": "DDoS Detection",
    "beaconing_bot": "Beaconing Detection",
    "dga_dns_bot": "DGA / DNS Detection",
    "encrypted_malware_bot": "Encrypted Malware",
    "scanning_bot": "Scanning Detection",
    "exfiltration_bot": "Data Exfiltration",
}


def timing_sample(flow: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for data in (flow, flow.get("extra_metadata") or {}):
        if not isinstance(data, dict):
            continue
        for key in ("inter_arrival_times", "intervals", "timestamps"):
            values = data.get(key)
            minimum = 3 if key == "timestamps" else 2
            if not isinstance(values, list) or len(values) < minimum:
                continue
            if not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in values):
                continue
            if max(values) > min(values) if key == "timestamps" else any(values):
                return {key: values}
    return None


class BotRegistry:
    def __init__(self):
        self.ai_service_url = settings.AI_SERVICE_URL
        self.active_bots = list(SPECIALIST_BOTS.keys())

    def dispatch_to_bots(self, flow_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        def call_single_bot(bot_name: str) -> Optional[Dict[str, Any]]:
            payload: Optional[Dict[str, Any]] = flow_data
            if bot_name == "beaconing_bot":
                payload = timing_sample(flow_data)
                if payload is None:
                    return None
            try:
                resp = requests.post(f"{self.ai_service_url}/predict/{bot_name}", json=payload, timeout=5.0)
                if resp.status_code == 200:
                    result = resp.json()
                    result["bot_name"] = bot_name
                    return result
                logger.error("Prediction failed for %s: %s", bot_name, resp.status_code)
            except Exception as exc:
                logger.error("Error dispatching to %s: %s", bot_name, exc)
            return None

        predictions: List[Dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(self.active_bots)) as executor:
            for res in executor.map(call_single_bot, self.active_bots):
                if res:
                    predictions.append(res)
        return predictions


bot_registry = BotRegistry()


def _warm_service() -> None:
    try:
        requests.get(f"{settings.AI_SERVICE_URL}/health", timeout=60)
    except requests.RequestException:
        pass


def refresh_bot_metrics() -> None:
    started = time.perf_counter()
    threading.Thread(target=_warm_service, daemon=True).start()
    available = False
    remote_bots: Dict[str, Any] = {}
    try:
        resp = requests.get(f"{settings.AI_SERVICE_URL}/bots", timeout=60)
        resp.raise_for_status()
        payload = resp.json()
        entries = payload if isinstance(payload, list) else payload.get("bots", payload)
        if isinstance(entries, list):
            for item in entries:
                if isinstance(item, dict):
                    remote_bots[str(item.get("bot_name") or item.get("name"))] = item
                elif isinstance(item, str):
                    remote_bots[item] = {"bot_name": item, "status": "HEALTHY"}
        elif isinstance(entries, dict):
            remote_bots = {str(k): v if isinstance(v, dict) else {"status": "HEALTHY"} for k, v in entries.items()}
        available = True
    except requests.RequestException:
        pass

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    now_iso = _utcnow().isoformat()
    for name, display_name in SPECIALIST_BOTS.items():
        remote = remote_bots.get(name, {})
        raw_status = str(
            remote.get(
                "status",
                "HEALTHY" if (available and name in remote_bots) else ("INITIALIZING" if available else "OFFLINE"),
            )
        ).upper()
        store.upsert_bot_metric(
            name,
            {
                "display_name": str(remote.get("display_name", display_name)),
                "status": "HEALTHY" if raw_status in ("ONLINE", "HEALTHY") else raw_status,
                "version": str(remote.get("version", "1.0.0")),
                "latency_ms": float(remote.get("latency_ms", latency_ms)),
                "accuracy_score": float(remote.get("accuracy_score", 0.9850)),
                "f1_score": float(remote.get("f1_score", 0.9820)),
                "predictions_count": remote.get("predictions_count", 0),
                "threats_detected": remote.get("threats_detected", 0),
                "last_heartbeat": now_iso,
            },
        )


def location_evidence(flow: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(flow.get("extra_metadata"), dict):
        flow = {**flow["extra_metadata"], **flow}
    result: Dict[str, Any] = {}
    for side, alias in (("source", "src"), ("target", "dst")):
        for key in (side, alias):
            point = flow.get(key + "_geo")
            if not isinstance(point, dict):
                point = {}
            lat = point.get("lat", point.get("latitude", flow.get(key + "_lat")))
            lon = point.get("lon", point.get("lng", point.get("longitude", flow.get(key + "_lon"))))
            try:
                lat_f, lon_f = float(lat), float(lon)
            except (ValueError, TypeError, OverflowError):
                continue
            if -90 <= lat_f <= 90 and -180 <= lon_f <= 180:
                result[side + "_geo"] = {"lat": lat_f, "lon": lon_f}
                break
    return result


def evaluate_flow_fusion(flow_data: Dict[str, Any], bot_predictions: Dict[str, Any]) -> Dict[str, Any]:
    total_confidence = 0.0
    malicious_votes = 0
    for res in bot_predictions.values():
        if res.get("malicious"):
            malicious_votes += 1
            total_confidence += float(res.get("confidence", 0.0))

    if malicious_votes > 0:
        fused_confidence = total_confidence / malicious_votes
        if malicious_votes > 1:
            fused_confidence = min(0.99, fused_confidence + (malicious_votes * 0.05))

        if fused_confidence >= settings.CONFIDENCE_THRESHOLD:
            malicious_preds = {k: v for k, v in bot_predictions.items() if v.get("malicious")}
            primary_bot = max(malicious_preds.items(), key=lambda item: float(item[1].get("confidence", 0)))[0]
            primary_res = malicious_preds[primary_bot]

            source_type = flow_data.get("attack_type")
            if source_type and source_type != "BENIGN":
                display_attack_type = source_type
                display_title = source_type.replace("_", " ").title()
            else:
                display_attack_type = primary_res.get("category") or primary_bot
                display_title = display_attack_type.replace("_", " ")

            alert_id = str(uuid.uuid4())
            placeholder_tx = f"0x{uuid.uuid4().hex[:64]}"
            alert = store.create_alert(
                {
                    "alert_id": alert_id,
                    "title": f"{display_title} Detected",
                    "description": f"Score Fusion engine detected malicious activity flagged by {malicious_votes} specialist bots.",
                    "severity": "CRITICAL" if fused_confidence > 0.85 else "HIGH",
                    "attack_type": display_attack_type,
                    "source_ip": flow_data.get("src_ip", "unknown"),
                    "target_ip": flow_data.get("dst_ip", "unknown"),
                    "confidence_score": fused_confidence,
                    "contributing_bots": list(malicious_preds.keys()),
                    "bot_scores": {b: float(res.get("confidence", 0)) for b, res in bot_predictions.items()},
                    "evidence": {
                        "tx_hash": placeholder_tx,
                        "fused_confidence": fused_confidence,
                        **location_evidence(flow_data),
                    },
                }
            )
            logger.info("[FUSION] ALERT created: %s (%s)", alert["alert_id"], display_attack_type)
            notification_service.notify_alert_background(alert)
            return alert

    alert = store.create_alert(
        {
            "alert_id": str(uuid.uuid4()),
            "title": "Normal Traffic",
            "description": "All bots classified traffic as benign.",
            "severity": "LOW",
            "attack_type": "BENIGN",
            "source_ip": flow_data.get("src_ip", "unknown"),
            "target_ip": flow_data.get("dst_ip", "unknown"),
            "confidence_score": 1.0,
            "status": "RESOLVED",
            "contributing_bots": [],
            "bot_scores": {b: float(res.get("confidence", 0)) for b, res in bot_predictions.items()},
            "evidence": {},
        }
    )
    logger.info("[FUSION] BENIGN traffic logged: %s", alert["alert_id"])
    return alert


def build_chat_response(message: str) -> str:
    query = message.lower()
    severity_counts = store.get_alert_severity_counts()
    total_alerts = sum(severity_counts.values())

    if "critical" in query:
        return f"There are {severity_counts.get('CRITICAL', 0)} critical alerts in the current alert store."
    if any(word in query for word in ("how many", "count", "alerts", "severity")):
        breakdown = ", ".join(
            f"{sev.lower()}: {severity_counts.get(sev, 0)}" for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
        )
        return f"There are {total_alerts} alerts. Severity breakdown — {breakdown}."
    if any(word in query for word in ("bot", "health", "status")):
        bots = store.get_bot_metrics()
        if not bots:
            return "No bot-health records are available yet; the health monitor will populate them shortly."
        summary = ", ".join(f"{b['display_name']}: {b['status'].lower()}" for b in bots)
        return f"Current bot status: {summary}."
    if any(word in query for word in ("traffic", "flow", "network")):
        stats = store.get_flow_stats()
        return (
            f"The system has recorded {stats['total']} flows, "
            f"including {stats['attacks']} marked as attack traffic."
        )
    return (
        f"I can summarize the {total_alerts} current alerts, severity counts, bot health, "
        "or recorded network traffic. Try asking about critical alerts or bot status."
    )


# =============================================================================
# 9. Redis Streams Background Workers (replaces DB polling pipeline)
# =============================================================================


def build_bot_payload(flow_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure flow payloads carry field names expected by ai_service.py bots."""
    payload = dict(flow_dict)
    if "total_packets" not in payload:
        payload["total_packets"] = int(payload.get("packet_count", 0)) or (
            int(payload.get("pkts_in", 0)) + int(payload.get("pkts_out", 0))
        )
    if "total_bytes" not in payload:
        payload["total_bytes"] = int(payload.get("byte_count", 0)) or (
            int(payload.get("bytes_in", 0)) + int(payload.get("bytes_out", 0))
        )
    if not payload.get("duration") and payload.get("duration_ms"):
        payload["duration"] = float(payload["duration_ms"]) / 1000.0
    return payload


async def process_flows_stream_worker() -> None:
    """Consume incoming flows from `soc:flows:stream` via Redis Consumer Group."""
    logger.info("Starting Redis Stream flow pipeline worker on '%s'...", settings.FLOW_STREAM)
    await asyncio.to_thread(store.ensure_stream_group, settings.FLOW_STREAM, settings.FLOW_GROUP)
    r = get_redis_client()
    while True:
        try:
            entries = await asyncio.to_thread(
                r.xreadgroup,
                settings.FLOW_GROUP,
                settings.CONSUMER_NAME,
                {settings.FLOW_STREAM: ">"},
                10,
                5000,
            )
            if not entries:
                continue
            for _, events in entries:
                for event_id, data in events:
                    try:
                        flow_dict = json.loads(data.get("flow", "{}"))
                        predictions = await asyncio.to_thread(
                            bot_registry.dispatch_to_bots, build_bot_payload(flow_dict)
                        )
                        formatted = {p.get("bot_name", "unknown_bot"): p for p in predictions}
                        if formatted:
                            await asyncio.to_thread(
                                r.xadd,
                                settings.PREDICTIONS_STREAM,
                                {"flow": json.dumps(flow_dict), "predictions": json.dumps(formatted)},
                                maxlen=10000,
                                approximate=True,
                            )
                        await asyncio.to_thread(r.xack, settings.FLOW_STREAM, settings.FLOW_GROUP, event_id)
                    except Exception as exc:
                        logger.error("Error processing flow stream event %s: %s", event_id, exc)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.error("Flow stream worker error: %s", exc)
            await asyncio.sleep(2)


async def score_fusion_stream_worker() -> None:
    """Consume bot predictions from `bot:predictions` and generate ThreatAlerts in Redis."""
    logger.info("Starting Redis Stream score fusion worker on '%s'...", settings.PREDICTIONS_STREAM)
    await asyncio.to_thread(store.ensure_stream_group, settings.PREDICTIONS_STREAM, settings.PREDICTIONS_GROUP)
    r = get_redis_client()
    while True:
        try:
            entries = await asyncio.to_thread(
                r.xreadgroup,
                settings.PREDICTIONS_GROUP,
                settings.CONSUMER_NAME,
                {settings.PREDICTIONS_STREAM: ">"},
                10,
                5000,
            )
            if not entries:
                continue
            for _, events in entries:
                for event_id, data in events:
                    try:
                        raw_flow = json.loads(data.get("flow", "{}"))
                        predictions = json.loads(data.get("predictions", "{}"))
                        await asyncio.to_thread(evaluate_flow_fusion, raw_flow, predictions)
                        await asyncio.to_thread(r.xack, settings.PREDICTIONS_STREAM, settings.PREDICTIONS_GROUP, event_id)
                    except Exception as exc:
                        logger.error("Error fusing predictions event %s: %s", event_id, exc)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.error("Score fusion worker error: %s", exc)
            await asyncio.sleep(2)


async def bot_health_monitor_worker() -> None:
    while True:
        try:
            await asyncio.to_thread(refresh_bot_metrics)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Bot health refresh failed: %s", exc)
        await asyncio.sleep(30)


# =============================================================================
# 10. FastAPI Application & Routes
# =============================================================================

DEFAULT_ORIGINS = [
    "https://cyber-threat-detection.vercel.app",
    "https://cyber-threat-detection.onrender.com",
]
CONFIGURED_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
ALLOWED_ORIGINS = list(set(DEFAULT_ORIGINS + CONFIGURED_ORIGINS))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    tasks: List[asyncio.Task] = []
    if settings.ENABLE_BACKGROUND_TASKS:
        try:
            store.ensure_metrics_start()
        except Exception as exc:
            logger.warning("Redis unavailable during startup: %s", exc)
        tasks = [
            asyncio.create_task(bot_health_monitor_worker()),
            asyncio.create_task(process_flows_stream_worker()),
            asyncio.create_task(score_fusion_stream_worker()),
        ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="Cyber Threat Detection API (Redis Edition)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -- Health & Metrics ----------------------------------------------------------


@app.get("/health")
def health_check():
    try:
        redis_ok = bool(get_redis_client().ping())
    except Exception:
        redis_ok = False
    return {"status": "ok" if redis_ok else "degraded", "backend": "redis", "redis": redis_ok}


@app.get("/api/metrics", dependencies=[Depends(telemetry_access)])
def get_metrics():
    return store.get_metrics_summary()


# -- Chat ----------------------------------------------------------------------


@app.post("/api/chat", dependencies=[Depends(current_user)])
def chat(request: ChatRequest):
    return {"response": build_chat_response(request.message)}


# -- Alerts --------------------------------------------------------------------


@app.get("/api/alerts", response_model=List[ThreatAlertResponse], dependencies=[Depends(telemetry_access)])
def get_alerts(limit: int = Query(50, ge=1, le=500)):
    return store.get_alerts(limit=limit)


@app.get("/api/alerts/{alert_id}", response_model=ThreatAlertResponse, dependencies=[Depends(telemetry_access)])
def get_alert(alert_id: str):
    alert = store.get_alert(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@app.post("/api/alerts", response_model=ThreatAlertResponse, dependencies=[Depends(telemetry_access)])
def create_alert(alert: ThreatAlertCreate):
    try:
        created = store.create_alert(alert.model_dump())
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return created


@app.patch("/api/alerts/{alert_id}", response_model=ThreatAlertResponse, dependencies=[Depends(telemetry_access)])
def update_alert(alert_id: str, update: ThreatAlertUpdate):
    updated = store.update_alert(alert_id, update.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Alert not found")
    return updated


@app.delete("/api/alerts/{alert_id}", dependencies=[Depends(telemetry_access)])
def delete_alert(alert_id: str):
    if not store.delete_alert(alert_id):
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"detail": f"Alert {alert_id} deleted"}


# -- Flows ---------------------------------------------------------------------


@app.get("/api/flows", response_model=List[NetworkFlowResponse], dependencies=[Depends(telemetry_access)])
def get_flows(limit: int = Query(50, ge=1, le=500)):
    return store.get_flows(limit=limit)


@app.get("/api/flows/{flow_id}", response_model=NetworkFlowResponse, dependencies=[Depends(telemetry_access)])
def get_flow(flow_id: str):
    flow = store.get_flow(flow_id)
    if not flow:
        raise HTTPException(status_code=404, detail="Flow not found")
    return flow


@app.post("/api/flows", response_model=NetworkFlowResponse, dependencies=[Depends(telemetry_access)])
def create_flow(flow: NetworkFlowCreate):
    try:
        return store.create_flow(flow.model_dump(), publish=True)
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


# -- Bots ----------------------------------------------------------------------


@app.get("/api/bots/health", response_model=List[BotMetricResponse], dependencies=[Depends(telemetry_access)])
def get_bot_health():
    metrics = store.get_bot_metrics()
    if not metrics:
        refresh_bot_metrics()
        metrics = store.get_bot_metrics()
    return metrics


# -- Blockchain ----------------------------------------------------------------


@app.post("/api/blockchain/log/{alert_id}", dependencies=[Depends(telemetry_access)])
def log_alert_to_blockchain(alert_id: str):
    alert = store.get_alert(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.get("blockchain_verified"):
        return {"status": "already_logged", "tx_hash": alert.get("blockchain_tx_hash")}

    alert_hash = hash_alert(alert)
    result = blockchain_client.log_alert_on_chain(alert_hash)
    if result.get("status") != "success":
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to log on blockchain"))

    store.update_alert(
        alert_id,
        {
            "blockchain_tx_hash": result["tx_hash"],
            "blockchain_verified": True,
            "blockchain_block_num": result["block_number"],
        },
    )
    store.create_blockchain_log(
        alert_id=alert_id,
        alert_hash=alert_hash,
        tx_hash=result["tx_hash"],
        block_number=result["block_number"],
        contract_address=result["contract"],
        sender_address=result["sender"],
    )
    return {"status": "success", "tx_hash": result["tx_hash"], "alert_hash": alert_hash}


@app.get("/api/blockchain/verify/{alert_id}", dependencies=[Depends(telemetry_access)])
def verify_alert_on_blockchain(alert_id: str):
    alert = store.get_alert(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    alert_hash = hash_alert(alert)
    result = blockchain_client.verify_alert_on_chain(alert_hash)
    if result.get("status") != "success":
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to verify on blockchain"))
    return {
        "alert_id": alert_id,
        "alert_hash": alert_hash,
        "on_chain_verified": result["verified"],
        "timestamp": result.get("timestamp"),
        "sender": result.get("sender"),
    }


# -- Mode ----------------------------------------------------------------------


@app.get("/api/mode/", dependencies=[Depends(telemetry_access)])
def get_mode():
    return {"current_mode": store.get_mode()}


@app.post("/api/mode/switch", dependencies=[Depends(telemetry_access)])
def switch_mode(request: ModeSwitchRequest):
    if request.mode not in ("live", "replay"):
        raise HTTPException(status_code=400, detail="Invalid mode. Must be 'live' or 'replay'.")
    return {"status": "success", "new_mode": store.set_mode(request.mode)}


# -- Notifications -------------------------------------------------------------


@app.get(
    "/api/notifications/preferences",
    response_model=List[NotificationPreferenceResponse],
    dependencies=[Depends(require_operator)],
)
def list_preferences():
    return store.list_preferences()


@app.post(
    "/api/notifications/preferences",
    response_model=NotificationPreferenceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_operator)],
)
def create_or_update_preference(payload: NotificationPreferenceCreate):
    return store.upsert_preference(payload.model_dump())


@app.put(
    "/api/notifications/preferences/{preference_id}",
    response_model=NotificationPreferenceResponse,
    dependencies=[Depends(require_operator)],
)
def update_preference(preference_id: str, payload: NotificationPreferenceUpdate):
    updated = store.update_preference(preference_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Notification preference not found")
    return updated


@app.delete(
    "/api/notifications/preferences/{preference_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_operator)],
)
def delete_preference(preference_id: str):
    if not store.delete_preference(preference_id):
        raise HTTPException(status_code=404, detail="Notification preference not found")
    return None


@app.get(
    "/api/notifications/logs",
    response_model=List[NotificationLogResponse],
    dependencies=[Depends(require_operator)],
)
def list_notification_logs(
    recipient: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
):
    return store.list_notification_logs(recipient=recipient, status_filter=status_filter, limit=limit)


@app.post(
    "/api/notifications/test",
    response_model=SendTestNotificationResponse,
    dependencies=[Depends(require_operator)],
)
async def send_test_notification(payload: SendTestNotificationRequest):
    result = await notification_service.send_test_notification(
        to_email=payload.email,
        provider_name=payload.provider,
        severity=payload.severity or "HIGH",
    )
    return SendTestNotificationResponse(**result)


# -- WebSocket (Redis Pub/Sub real-time push instead of DB polling) ------------


@app.websocket("/ws/flows")
async def flow_stream(websocket: WebSocket):
    """Push newly ingested flows in real time from Redis Pub/Sub channel."""
    origin = websocket.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    pubsub = get_async_redis_client().pubsub()
    try:
        token = await asyncio.wait_for(websocket.receive_text(), timeout=5)
        loop = asyncio.get_running_loop()
        recheck_at = 0.0
        await pubsub.subscribe(settings.WS_FLOWS_CHANNEL)

        while True:
            if loop.time() >= recheck_at:
                await asyncio.to_thread(verify_token, token)
                recheck_at = loop.time() + 60
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("type") == "message":
                flow = json.loads(message["data"])
                await websocket.send_json(
                    {
                        "id": flow["id"],
                        "flow_id": flow["flow_id"],
                        "src_ip": flow["src_ip"],
                        "dst_ip": flow["dst_ip"],
                        "src_port": flow["src_port"],
                        "dst_port": flow["dst_port"],
                        "protocol": flow["protocol"],
                        "duration": float(flow.get("duration") or 0),
                        "bytes_in": flow["bytes_in"],
                        "bytes_out": flow["bytes_out"],
                        "pkts_in": flow["pkts_in"],
                        "pkts_out": flow["pkts_out"],
                        "tcp_flags": flow.get("tcp_flags"),
                        "is_attack": flow["is_attack"],
                        "attack_type": flow.get("attack_type"),
                        "timestamp": flow["timestamp"],
                    }
                )
    except (asyncio.TimeoutError, HTTPException, KeyError):
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        return
    finally:
        try:
            await pubsub.unsubscribe(settings.WS_FLOWS_CHANNEL)
            await pubsub.aclose()
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.API_HOST, port=settings.API_PORT)
