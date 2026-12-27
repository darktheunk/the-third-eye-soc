"""Advisory screening of cumulative socket bytes, matching the byte-only CSV inputs."""
MIN_BYTES = 250_000
MIN_RATIO = 10
MIN_SCORE = 0.8


def review_connections(rows, bot):
    """Only byte counts go into the model. Never pass addresses or socket IDs."""
    inputs = []
    eligible = []
    for row in rows:
        received, sent = row["received"], row["sent"]
        row["review"] = "limited"
        if not received or not sent or received + sent < MIN_BYTES:
            continue
        eligible.append(row)
        inputs.append({"bytes_in": received, "bytes_out": sent})
    if not inputs:
        return
    for row, result in zip(eligible, bot.predict_batch(inputs), strict=True):
        ratio = row["sent"] / row["received"]
        flagged = result.malicious and result.confidence >= MIN_SCORE and ratio >= MIN_RATIO
        row["review"] = "review" if flagged else "unflagged"


def review_rates(rows, previous, elapsed, bot):
    """Compare consecutive socket counters. TCP segments approximate packets."""
    baseline = {row["id"]: row for row in previous}
    inputs, eligible = [], []
    for row in rows:
        row["rate_review"] = "limited"
        old = baseline.get(row["id"])
        if not old or not 1 <= elapsed <= 12:
            continue
        keys = ("segs_in", "segs_out", "received", "sent")
        if any(row.get(k) is None or old.get(k) is None or row[k] < old[k] for k in keys):
            continue
        incoming, outgoing, received, sent = (row[k] - old[k] for k in keys)
        packets = incoming + outgoing
        row["rate"] = packets / elapsed
        if packets:
            eligible.append(row)
            inputs.append(dict(duration=elapsed, total_packets=packets, total_bytes=received + sent))
    if inputs:
        for row, result in zip(eligible, bot.predict_batch(inputs), strict=True):
            flagged = row["rate"] >= 10000 and result.malicious and result.confidence >= MIN_SCORE
            row["rate_review"] = "review" if flagged else "unflagged"
