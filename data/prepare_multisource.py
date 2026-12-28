"""Build a flow benchmark. Never join aggregate laptop observations to flow labels."""
import json
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

from data.evaluate_ddos_transfer import RAW, load_capture
from data.import_external_datasets import checksum

DATA = Path(__file__).resolve().parent
DEST = DATA / "processed/multisource"
KEY = ["duration_us", "total_packets", "total_bytes"]


def groups(frame):
    # The deployed feature extractor floors sub-100 microsecond durations.
    effective = frame[KEY].copy()
    effective["duration_us"] = effective.duration_us.clip(lower=100)
    return pd.util.hash_pandas_object(effective, index=False)


def read_2019(holdout=False):
    manifest = "cicddos2019-holdout.json" if holdout else "cicddos2019-sources.json"
    directory = RAW / "03-11" if holdout else RAW
    for item in json.loads((DATA / manifest).read_text()):
        path = directory / item["file"]
        if checksum(path) != item["sha256"]:
            raise ValueError(f"Checksum mismatch for {path}")
        frame, info = load_capture(path)
        print(path.name, info, flush=True)
        frame["duration_us"] = (frame.pop("duration") * 1e6).round()
        frame[KEY] = frame[KEY].astype("int64")
        frame["source"] = ("2019-03-11/" if holdout else "2019-01-12/") + path.name
        yield frame


def collapse(frame):
    # Collapse identical classifier inputs within each source and label.
    # Retain multiplicities for evaluation, never as predictor columns.
    frame = frame.copy()
    frame["group_id"] = groups(frame)
    frame["target"] = frame.label.ne("BENIGN").astype("int8")
    frame["weight"] = 1
    return frame.groupby(["source", "label", "group_id"], sort=False, as_index=False).agg(
        {**{k: "first" for k in KEY}, "target": "first", "weight": "sum"})


def prepare():
    frames = []
    for split in ("train", "validation"):
        frame = pd.read_csv(DATA / "processed/cicids2017" / f"{split}.csv",
                            usecols=KEY + ["attack_type"])
        frame = frame.loc[frame.attack_type.isin(["DDOS", "BENIGN"])].copy()
        frame["source"] = "2017"
        frames.append(collapse(frame.rename(columns={"attack_type": "label"})))
    frames.extend(collapse(frame) for frame in read_2019())
    combined = pd.concat(frames, ignore_index=True)
    combined = combined.groupby(["source", "label", "group_id"], sort=False, as_index=False).agg(
        {**{k: "first" for k in KEY}, "target": "first", "weight": "sum"})
    # Never split identical inputs, even across years or contradictory labels.
    # Avoid reusing the modulo buckets used by the previous 2017 partition.
    ids = np.sort(combined.group_id.unique())
    validation = np.random.default_rng(42).choice(ids, size=len(ids)//5, replace=False)
    combined["split"] = np.where(combined.group_id.isin(validation), "validation", "train")
    combined["duration"] = combined.duration_us / 1e6
    combined["ambiguous"] = combined.groupby("group_id").target.transform("nunique").gt(1)
    DEST.mkdir(parents=True, exist_ok=True)
    for split, part in combined.groupby("split"):
        part.to_csv(DEST / f"{split}.csv", index=False)
    report = combined.groupby(["split", "source", "label"]).agg(
        rows=("weight", "sum"), groups=("group_id", "size"), ambiguous_groups=("ambiguous", "sum"))
    report.to_csv(DEST / "counts.csv")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-holdout", action="store_true",
                        help="Verify or download two pinned evaluation captures only")
    if parser.parse_args().fetch_holdout:
        from data.fetch_cicids2017 import fetch
        directory = RAW / "03-11"
        directory.mkdir(parents=True, exist_ok=True)
        for item in json.loads((DATA / "cicddos2019-holdout.json").read_text()):
            fetch(item, directory)
    else:
        prepare()
