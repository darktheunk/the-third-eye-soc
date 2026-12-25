from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app

client = TestClient(app)
headers = {"Authorization": "Bearer test-token"}


@pytest.fixture
def auth(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "test-publishable")
    get = Mock()
    get.return_value.status_code = 200
    get.return_value.json.return_value = {"id": "viewer", "user_metadata": {"role": "admin"}}
    monkeypatch.setattr("app.api.auth.requests.get", get)
    return get


def test_public_health_and_protected_routes():
    assert client.get("/health").status_code == 200
    for path in ["alerts", "flows", "bots/health", "notifications/preferences",
                 "notifications/logs", "mode/", "blockchain/verify/demo"]:
        assert client.get("/api/" + path).status_code == 401
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 401


def test_supabase_verification_and_privileged_routes(auth):
    assert client.get("/api/mode/", headers=headers).status_code == 200
    auth.assert_called_once_with("https://example.supabase.co/auth/v1/user",
                                 headers={**headers, "apikey": "test-publishable"},
                                 timeout=(3, 5), allow_redirects=False)
    assert client.get("/api/notifications/logs", headers=headers).status_code == 403
    assert client.delete("/api/alerts/demo", headers=headers).status_code == 403
    assert client.post("/api/blockchain/log/demo", headers=headers).status_code == 403
    auth.return_value.json.return_value = {"id": "op", "app_metadata": {"role": "operator"}}
    assert client.post("/api/mode/switch", headers=headers, json={"mode": "replay"}).status_code == 200


def test_rejected_anonymous_and_unavailable(auth):
    auth.return_value.status_code = 401
    assert client.get("/api/mode/", headers=headers).status_code == 401
    auth.return_value.status_code = 200
    auth.return_value.json.return_value = {"id": "guest", "is_anonymous": True}
    assert client.get("/api/mode/", headers=headers).status_code == 401
    auth.side_effect = requests.Timeout()
    assert client.get("/api/mode/", headers=headers).status_code == 503


def test_flow_stream_requires_auth(auth):
    auth.return_value.status_code = 401
    with client.websocket_connect("/ws/flows") as ws:
        ws.send_text("invalid")
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1008
