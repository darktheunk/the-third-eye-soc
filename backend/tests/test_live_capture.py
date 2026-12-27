from app.ingest.live_capture import locate, parse_connections


def test_connection_ownership_and_counters():
    output = """
0 0 10.0.0.1:5234 192.0.2.31:443 uid:1000 ino:1 sk:ab bytes_received:25 bytes_sent:10
0 0 [::1]:4534 [::1]:80 uid:1000 sk:bc
0 0 10.0.0.1:5235 192.0.2.1:443 uid:1001 sk:dd
0 0 [::ffff:10.0.0.1]:5236 [::ffff:192.0.2.20]:443 uid:1000 sk:ab2
"""
    assert list(parse_connections(output, 1000)) == [
        dict(id="ab", peer="192.0.2.31", port=443, received=25, sent=10),
        dict(id="ab2", peer="192.0.2.20", port=443, received=0, sent=0),
    ]


def test_private_and_missing_locations(tmp_path):
    assert locate(tmp_path, "10.0.0.5") is None
    assert locate(tmp_path / "missing.mmdb", "8.8.8.8") is None
