"""Advisory screening of cumulative socket bytes, matching the byte-only CSV inputs."""
MIN_SEGMENTS_PER_SECOND = 10000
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
            flagged = row["rate"] >= MIN_SEGMENTS_PER_SECOND and result.malicious and result.confidence >= MIN_SCORE
            row["rate_review"] = "review" if flagged else "unflagged"


def screen_laptop_predictions(flow, predictions):
    """Apply the local review thresholds to model votes on aggregate windows."""
    received, sent = flow.bytes_in, flow.bytes_out
    supported = {
        "ddos_bot": (flow.pkts_in + flow.pkts_out) >= MIN_SEGMENTS_PER_SECOND * flow.duration > 0,
        "exfiltration_bot": received > 0 and sent + received >= MIN_BYTES and sent >= received * MIN_RATIO,
    }
    return {
        name: {**vote, "malicious": bool(vote["malicious"] and vote["confidence"] >= MIN_SCORE
                                         and supported.get(name))}
        for name, vote in predictions.items()
    }


def upload_review(flow, screened_vote, repeated):
    """Escalation policy for cloud windows that already passed the local screen."""
    if not screened_vote["malicious"]:
        return None
    if repeated:
        return "sustained"
    if flow.bytes_out >= 10_000_000 and screened_vote["confidence"] >= 0.95:
        return "large"
    return "observe"
