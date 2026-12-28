"""Frozen DDoS models: independent research flows or opt-in, read-only laptop totals."""
import argparse
import json

import numpy as np
import pandas as pd

from ai_models.common.model_registry import load_bot
from backend.app.ingest.local_review import MIN_SCORE, MIN_SEGMENTS_PER_SECOND
from data.evaluate_cicids2017 import MODEL, OUT, ROOT
from data.import_external_datasets import checksum

RAW = ROOT / "data/raw/cicddos2019"
REPORTS = ROOT / "data/processed/cicddos2019"
KEYS = ["duration", "total_packets", "total_bytes"]


def frozen_models():
    manifest = json.loads((OUT / "ddos_comparison.json").read_text())
    models = {}
    for name, path in [("baseline", MODEL), ("candidate", OUT / "ddos_candidate.pkl")]:
        if checksum(path) != manifest[name + "_sha256"]:
            raise ValueError(f"Unexpected {name} model. Check training report.")
        models[name] = load_bot("ddos_bot", str(path))
    return models


def laptop(models):
    from sqlalchemy import create_engine
    from dotenv import dotenv_values

    url = dotenv_values(ROOT / "backend/.env")["DATABASE_URL"]
    engine = create_engine(url, connect_args={"connect_timeout": 10, "sslmode": "require"})
    with engine.connect() as connection:
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        connection.exec_driver_sql("SET LOCAL statement_timeout='10s'")
        rows = connection.exec_driver_sql("""
            SELECT duration, pkts_in + pkts_out AS total_packets, bytes_in + bytes_out AS total_bytes
            FROM network_flows WHERE metadata->>'source'='laptop_totals'
            AND duration BETWEEN 30 AND 60 ORDER BY timestamp DESC LIMIT 10000
        """).mappings().all()
    engine.dispose()
    if not rows:
        raise ValueError("No laptop windows available")
    payloads = [dict(row, duration=float(row["duration"]), src_port=0) for row in rows]
    flags = {}
    result = {"unlabeled_windows": len(rows)}
    for name, bot in models.items():
        predictions = bot.predict_batch(payloads)
        flags[name] = [p.malicious for p in predictions]
        screened = sum(p.malicious and p.confidence >= MIN_SCORE
                       and row["total_packets"] >= MIN_SEGMENTS_PER_SECOND * row["duration"]
                       for p, row in zip(predictions, payloads, strict=True))
        result[name] = {"raw_positive": sum(flags[name]), "screened_positive": screened}
    result["disagreements"] = sum(a != b for a, b in zip(*flags.values(), strict=True))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--laptop", action="store_true", help="read recent laptop totals from Supabase")
    parser.add_argument("--fetch", action="store_true", help="download pinned CSVs before evaluation")
    args = parser.parse_args()
    if args.fetch:
        if args.laptop:
            parser.error("Run public benchmark and laptop checks separately")
        from data.fetch_cicids2017 import fetch
        RAW.mkdir(parents=True, exist_ok=True)
        for item in json.loads((ROOT / "data/cicddos2019-sources.json").read_text()):
            fetch(item, RAW)
    models = frozen_models()
    result = laptop(models) if args.laptop else benchmark(models)
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / ("laptop_counts.json" if args.laptop else "transfer.json")
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(path, result)


def load_capture(path):
    columns = ["Flow Duration", "Total Fwd Packets", "Total Backward Packets",
               "Total Length of Fwd Packets", "Total Length of Bwd Packets", "Label"]
    df = pd.read_csv(path, usecols=columns, skipinitialspace=True, encoding="latin1", low_memory=False)
    labels = df.Label.str.strip()
    if not labels.isin(["BENIGN", "Syn", "UDP-lag", "WebDDoS", "UDP", "UDPLag"]).all():
        raise ValueError("Unexpected benchmark label")
    values = df[columns[:-1]].apply(pd.to_numeric, errors="coerce")
    valid = (np.isfinite(values) & values.ge(0) & values.mod(1).eq(0)).all(axis=1)
    packets = values.iloc[:, 1] + values.iloc[:, 2]
    valid &= packets.gt(0) & values.iloc[:, 0].gt(0)
    result = pd.DataFrame({"duration": values.iloc[:, 0] / 1e6, "total_packets": packets,
                           "total_bytes": values.iloc[:, 3] + values.iloc[:, 4], "label": labels})
    return result.loc[valid], {"input": len(df), "excluded": int((~valid).sum()),
                               "excluded_by_label": labels[~valid].value_counts().to_dict()}


def score_capture(df, models):
    # Repeated triples share one model call but retain their original frequency.
    unique = df[KEYS].drop_duplicates().copy()
    extractor = models["baseline"].feature_extractor
    x = np.array([extractor.to_vector(dict(zip(KEYS, row)))
                  for row in unique.itertuples(index=False, name=None)])
    for name, bot in models.items():
        unique[name] = bot.model.predict_proba(x)[:, 1] >= bot.decision_threshold
    scored = df.merge(unique, on=KEYS, validate="many_to_one")
    counts = {}
    for label, rows in scored.groupby("label"):
        distinct = rows.drop_duplicates(KEYS)
        counts[label] = {"flows": len(rows), "distinct_inputs": len(distinct),
                         "positive": {name: int(rows[name].sum()) for name in models},
                         "distinct_positive": {name: int(distinct[name].sum()) for name in models}}
    return counts


def benchmark(models):
    report = {}
    for item in json.loads((ROOT / "data/cicddos2019-sources.json").read_text()):
        path = RAW / item["file"]
        if checksum(path) != item["sha256"]:
            raise ValueError(f"Checksum mismatch for {path.name}")
        df, stats = load_capture(path)
        stats["labels"] = score_capture(df, models)
        report[path.name] = stats
    return report


if __name__ == "__main__":
    main()
