import json

from fastapi.testclient import TestClient
import pytest

from data.prepare_laptop import prepare
from scripts import local_map


def row():
    return dict(session_id="a"*32, activity="idle", window_id="b"*32, bytes_in=0, bytes_out=0,
                pkts_in=0, pkts_out=0, duration=30, summary=dict(
                    sockets_seen=3, new_sockets=0, unique_peers=2, samples=11,
                    mean_observed_seconds=30, peak_segments_per_second=0,
                    segment_rate_stddev=0, truncated=False))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(local_map, "RECORDINGS", tmp_path)
    return TestClient(local_map.app, base_url="http://127.0.0.1:8765",
                      headers={"Sec-Fetch-Site": "same-origin", "X-Local-Map":"1"})


def test_recording_round_trip(client, tmp_path):
    rows = [row(), dict(row(), window_id="c"*32)]
    for _ in range(2):
        assert client.post("/recordings", json=rows).status_code == 201
    paths = list(tmp_path.glob("*.jsonl"))
    assert len(paths) == 1
    assert [json.loads(line) for line in paths[0].read_text().splitlines()] == rows
    frame = prepare(paths, activity=True)
    assert frame.activity.tolist() == ["idle", "idle"]
    assert frame.session_id.nunique() == 1
    assert not {"window_id", "target", "is_attack", "peer"}.intersection(frame)
    assert client.post("/recordings", json=[row()]).status_code == 409
    assert len(paths[0].read_text().splitlines()) == 2


def test_reject_invalid_recordings(client, tmp_path):
    assert client.post("/recordings", headers={"Sec-Fetch-Site":"cross-site"}, json=[row()]).status_code == 403
    for invalid in ([], [row()]*121, [row(), row()], [dict(row(), activity="arbitrary")],
                    [dict(row(), peer="private")], [dict(row(), session_id="../bad")],
                    [dict(row(), summary=dict(row()["summary"], location="private"))],
                    [row(), dict(row(), window_id="d"*32, activity="upload")]):
        assert client.post("/recordings", json=invalid).status_code == 422
    assert not list(tmp_path.iterdir())
