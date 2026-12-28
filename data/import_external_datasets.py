"""Prepare CIC-IDS2017 machine-learning CSVs offline. Never writes to a database."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = {
    "Destination Port": "dst_port",
    "Flow Duration": "duration_us",
    "Total Fwd Packets": "pkts_out",
    "Total Backward Packets": "pkts_in",
    "Total Length of Fwd Packets": "bytes_out",
    "Total Length of Bwd Packets": "bytes_in",
    "SYN Flag Count": "syn_count",
    "ACK Flag Count": "ack_count",
    "RST Flag Count": "rst_count",
    "Label": "original_label",
}
FEATURES = [v for v in COLUMNS.values() if v != "original_label"]
LABELS = {
    "BENIGN": "BENIGN", "DDOS": "DDOS", "PORTSCAN": "PORT_SCAN",
    "BOT": "BOT", "INFILTRATION": "INFILTRATION", "HEARTBLEED": "HEARTBLEED",
    "FTP-PATATOR": "FTP_PATATOR", "SSH-PATATOR": "SSH_PATATOR",
    "DOS HULK": "DOS_HULK", "DOS GOLDENEYE": "DOS_GOLDENEYE",
    "DOS SLOWLORIS": "DOS_SLOWLORIS", "DOS SLOWHTTPTEST": "DOS_SLOWHTTPTEST",
    "WEB ATTACK BRUTE FORCE": "WEB_BRUTE_FORCE", "WEB ATTACK XSS": "WEB_XSS",
    "WEB ATTACK SQL INJECTION": "WEB_SQL_INJECTION",
}


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_capture(path):
    # This mirror encodes web attack separators as UTF-8 replacement characters.
    df = pd.read_csv(path, encoding="utf-8-sig", skipinitialspace=True, low_memory=False,
                     usecols=lambda name: name.strip() in COLUMNS)
    df.columns = [COLUMNS[name.strip()] for name in df.columns]
    missing = set(COLUMNS.values()) - set(df)
    if missing:
        raise ValueError(f"{path.name}: missing {sorted(missing)}")
    raw = df.original_label.astype("string").str.strip()
    labels = raw.str.upper().str.replace(r"[^A-Z0-9]+", " ", regex=True).str.strip()
    df["attack_type"] = labels.map({k.replace("-", " "): v for k, v in LABELS.items()})
    unknown = raw[df.attack_type.isna() & raw.notna()].unique()
    if len(unknown):
        raise ValueError(f"{path.name}: unknown labels {list(unknown[:5])}")
    df["original_label"] = raw
    valid = df.attack_type.notna()
    for col in FEATURES:
        values = pd.to_numeric(df[col], errors="coerce")
        valid &= values.between(0, 2**53 - 1) & values.mod(1).eq(0)
        df[col] = values
    valid &= df.dst_port.le(65535) & (df.pkts_out + df.pkts_in).gt(0)
    invalid = int((~valid).sum())
    zero = int((valid & df.duration_us.eq(0)).sum())
    df = df.loc[valid & df.duration_us.gt(0)].copy()
    df[FEATURES] = df[FEATURES].astype("int64")
    df["source_file"] = path.name
    df["source_row"] = df.index + 2
    return df, {"rows": len(valid), "invalid": invalid, "zero_duration": zero,
                "sha256": checksum(path)}


def prepare(paths):
    frames, sources = [], {}
    for path in paths:
        frame, sources[path.name] = read_capture(path)
        print(path.name, sources[path.name]["rows"], flush=True)
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    del frames
    if data.empty:
        raise ValueError("No usable flows")
    data["attack_type"] = data.attack_type.astype("category")
    data["source_file"] = data.source_file.astype("category")
    data["original_label"] = data.original_label.astype("category")
    # Count duplicates in the selected feature space, not the full 79-column capture.
    size = len(data)
    data = data.drop_duplicates(FEATURES + ["attack_type"]).copy()
    duplicates = size - len(data)
    conflicts = data.duplicated(FEATURES, keep=False)
    data["label_conflict"] = conflicts
    data["duration"] = data.duration_us / 1_000_000
    data["total_packets"] = data.pkts_in + data.pkts_out
    data["total_bytes"] = data.bytes_in + data.bytes_out
    data["packet_rate_pps"] = data.total_packets / data.duration
    data["flow_rate_bps"] = 8 * data.total_bytes / data.duration
    data["is_attack"] = data.attack_type.ne("BENIGN").astype("int8")
    # Group on the three shared DDoS inputs, independent of labels and file order.
    groups = data[["duration_us", "total_packets", "total_bytes"]]
    bucket = pd.util.hash_pandas_object(groups, index=False) % 100
    data["split"] = np.select([conflicts, bucket < 70, bucket < 85],
                              ["conflicts", "train", "validation"], default="test")
    report = {"sources": sources, "input_rows": sum(x["rows"] for x in sources.values()),
              "duplicates": duplicates, "conflict_rows": int(conflicts.sum()),
              "usable": len(data) - int(conflicts.sum()), "pandas": pd.__version__,
              "counts": {name: dict(Counter(group.attack_type))
                         for name, group in data.groupby("split")}}
    return data, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["cicids"], default="cicids")
    parser.add_argument("--input", type=Path, default=Path("data/raw/cicids2017"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/cicids2017"))
    args = parser.parse_args()
    paths = sorted(args.input.glob("*.csv")) if args.input.is_dir() else [args.input]
    if not paths or not all(p.is_file() for p in paths):
        parser.error("No input CSVs found")
    dest = args.output
    if dest.suffix.lower() == ".csv":
        if dest.resolve() in {p.resolve() for p in paths}:
            parser.error("Refusing to overwrite an input CSV")
        dest.parent.mkdir(parents=True, exist_ok=True)
        data, report = prepare(paths)
        data.to_csv(dest, index=False)
    else:
        if dest.resolve() == args.input.resolve():
            parser.error("Keep the output directory separate from raw inputs")
        dest.mkdir(parents=True, exist_ok=True)
        data, report = prepare(paths)
        for split in ("train", "validation", "test", "conflicts"):
            subset = data.loc[data.split == split]
            print(split, len(subset), flush=True)
            subset.to_csv(dest / f"{split}.csv", index=False, chunksize=50000)
        (dest / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Usable:", report["usable"])


if __name__ == "__main__":
    main()
