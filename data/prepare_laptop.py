"""Validate opt-in summaries and export only derived numeric features for analysis."""
from pathlib import Path

import pandas as pd

from backend.app.schemas.flow import LaptopWindow
from data.activity import ActivityWindow

ROOT = Path(__file__).resolve().parent


def features(window):
    stats = window.summary
    if stats is None or (window.pkts_in + window.pkts_out == 0 and not isinstance(window, ActivityWindow)):
        raise ValueError("Expected active, extended laptop windows")
    if stats.mean_observed_seconds > window.duration + 0.001:
        raise ValueError("Observed time exceeds window")
    packets = window.pkts_in + window.pkts_out
    volume = window.bytes_in + window.bytes_out
    return dict(duration=window.duration, total_packets=packets, total_bytes=volume,
                bytes_per_second=volume/window.duration, segments_per_second=packets/window.duration,
                new_sockets_per_minute=60*stats.new_sockets/window.duration,
                **stats.model_dump())


def prepare(paths, *, activity=False):
    schema = ActivityWindow if activity else LaptopWindow
    sessions = {}
    seen = {}
    for path in paths:
        with path.open() as source:
            for line in source:
                window = schema.model_validate_json(line)
                if activity and sessions.setdefault(window.session_id, window.activity) != window.activity:
                    raise ValueError("Activity changed within session")
                if window.window_id in seen and seen[window.window_id] != window:
                    raise ValueError("Window ID reused with different measurements")
                seen[window.window_id] = window
    if not seen:
        raise ValueError("No local samples supplied")
    frame = pd.DataFrame([features(w) for w in seen.values()])
    if activity:
        frame["activity"] = [w.activity for w in seen.values()]
        frame["session_id"] = [w.session_id for w in seen.values()]
    return frame


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activity", action="store_true", help="Prepare local activity recordings")
    args = parser.parse_args()
    folder = "laptop-activity" if args.activity else "laptop"
    frame = prepare(sorted((ROOT / "raw" / folder).glob("*.jsonl")), activity=args.activity)
    dest = ROOT / "processed" / folder
    dest.mkdir(parents=True, exist_ok=True)
    output = dest / ("activities.csv" if args.activity else "unlabeled.csv")
    frame.to_csv(output, index=False)
    print(f"{len(frame)} unique windows, {frame.truncated.sum()} truncated. No threat labels assigned.")
    if args.activity:
        print(frame.groupby("activity").size().to_string())
