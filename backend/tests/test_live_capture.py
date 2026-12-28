from app.ingest.live_capture import locate, parse_connections


def test_connection_ownership_and_counters():
    output = """
0 0 10.0.0.1:5234 192.0.2.31:443 uid:1000 ino:1 sk:ab bytes_received:25 bytes_sent:10 segs_in:3 segs_out:4
0 0 [::1]:4534 [::1]:80 uid:1000 sk:bc
0 0 10.0.0.1:5235 192.0.2.1:443 uid:1001 sk:dd
0 0 [::ffff:10.0.0.1]:5236 [::ffff:192.0.2.20]:443 uid:1000 sk:ab2
"""
    assert list(parse_connections(output, 1000)) == [
        dict(id="ab", peer="192.0.2.31", port=443, received=25, sent=10, segs_in=3, segs_out=4),
        dict(id="ab2", peer="192.0.2.20", port=443, received=0, sent=0),
    ]


def test_private_and_missing_locations(tmp_path):
    assert locate(tmp_path, "10.0.0.5") is None
    assert locate(tmp_path / "missing.mmdb", "8.8.8.8") is None


def test_local_screening_skips_small_connections_and_excludes_addresses():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.ingest.local_review import review_connections

    rows = [{"sent": sent, "received": received, "peer": "192.0.2.1"}
            for sent, received in [(400, 0), (123, 999), (9000000, 3000),
                                   (9000000, 4000000), (9000000, 1000), (9000000, 0)]]
    bot = Mock()
    bot.predict_batch.return_value = [
        SimpleNamespace(malicious=True, confidence=score) for score in (0.95, 0.95, 0.55)
    ]
    review_connections(rows, bot)
    assert [row["review"] for row in rows] == [
        "limited", "limited", "review", "unflagged", "unflagged", "limited"
    ]
    assert all(set(item) == {"bytes_in", "bytes_out"} for item in bot.predict_batch.call_args.args[0])


def test_segment_rate_uses_only_valid_deltas():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.ingest.local_review import review_rates

    bot = Mock()
    bot.predict_batch.return_value = [SimpleNamespace(malicious=True, confidence=.91)]
    old = dict(id="ab", segs_in=10, segs_out=5, sent=50, received=100)
    current = dict(old, segs_in=30010, received=3000100)
    for previous, elapsed in [([], 3), ([old], 13), ([dict(old, sent=60)], 3), ([dict(old, segs_in=None)], 3)]:
        review_rates([current], previous, elapsed, bot)
        assert current["rate_review"] == "limited"
    bot.predict_batch.assert_not_called()
    review_rates([current], [old], 3, bot)
    bot.predict_batch.assert_called_once_with([dict(duration=3, total_packets=30000, total_bytes=3000000)])
    assert current["rate_review"] == "review"


def test_namespace_stats_and_reset(tmp_path):
    from app.ingest.live_capture import system_counters, system_interval

    assert system_counters(tmp_path) is None
    (tmp_path / "snmp").write_text(
        "Tcp: ActiveOpens PassiveOpens AttemptFails EstabResets OutRsts RetransSegs InSegs OutSegs\n"
        "Tcp: 8 7 6 5 4 3 2 1\nUdp: InDatagrams OutDatagrams\nUdp: 11 12\n"
    )
    (tmp_path / "snmp6").write_text("Udp6InDatagrams 3\nUdp6OutDatagrams 4\n")
    current = system_counters(tmp_path)
    assert current["InDatagrams"] == 14 and current["OutDatagrams"] == 16
    prior = dict(current, AttemptFails=4, OutRsts=3)
    assert system_interval(current, prior, 3)["AttemptFails"] == 2
    assert system_interval(current, prior, 3)["OutRsts"] == 1
    assert system_interval(prior, current, 3) is None
    assert system_interval(current, prior, 13) is None
    assert system_interval(current, None, 3) is None
