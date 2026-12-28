"""Score a frozen model against different-day flows, with a separate novelty check."""
import json

import pandas as pd
from threadpoolctl import threadpool_limits

from ai_models.common.model_registry import load_bot
from backend.app.ingest.local_review import MIN_SEGMENTS_PER_SECOND, MIN_SCORE
from data.evaluate_ddos_transfer import frozen_models
from data.import_external_datasets import checksum
from data.prepare_multisource import DEST, DATA, read_2019, collapse
from data.train_multisource import matrix, rates


def summarize(frame, decisions):
    truth = frame.target.to_numpy(dtype=bool)
    weights = frame.weight.to_numpy()
    result = {}
    for name, pred in decisions.items():
        tn, fp, fn, tp = (int(weights[mask].sum()) for mask in
                          (~truth & ~pred, ~truth & pred, truth & ~pred, truth & pred))
        result[name] = dict(tn=tn, fp=fp, fn=fn, tp=tp,
                            recall=tp/(tp+fn) if tp+fn else None,
                            fpr=fp/(tn+fp) if tn+fp else None,
                            details=rates(frame, pred))
    return result


def main():
    selection = json.loads((DEST / "selection.json").read_text())
    path = DEST / "candidate.pkl"
    if checksum(path) != selection["sha256"]:
        raise ValueError("Model differs from selected artifact")
    models = frozen_models()
    models["combined"] = load_bot("ddos_bot", str(path))
    seen = []
    for split, key in [("train", "training_sha256"), ("validation", "validation_sha256")]:
        path = DEST / f"{split}.csv"
        if checksum(path) != selection[key]:
            raise ValueError("Development split changed")
        seen.append(pd.read_csv(path, usecols=["group_id"], dtype="uint64").group_id)
    seen = pd.concat(seen).unique()
    stats = {}
    for raw in read_2019(holdout=True):
        frame = collapse(raw)
        name = frame.source.iloc[0]
        frame["duration"] = frame.duration_us / 1e6
        new = ~frame.group_id.isin(seen).to_numpy()
        x = matrix(frame, models["combined"])
        decisions = {key: bot.model.predict_proba(x)[:, 1] >= bot.decision_threshold
                     for key, bot in models.items()}
        stats[name] = {"all": summarize(frame, decisions),
                       "unseen": summarize(frame[new], {k: v[new] for k, v in decisions.items()})}
        print(name, "unseen flows", frame.loc[new, "weight"].sum(), flush=True)
    report = {"model": selection["sha256"], "captures": stats}
    controls = [dict(duration=20, total_packets=120, total_bytes=84000),
                dict(duration=1.26, total_packets=81258, total_bytes=3943196)]
    report["control_and_regression"] = {
        key: [bool(p.malicious) for p in bot.predict_batch(controls)] for key, bot in models.items()}
    local = DATA / "processed/laptop/unlabeled.csv"
    if local.is_file():
        frame = pd.read_csv(local)
        inputs = frame[["duration", "total_bytes", "total_packets"]].assign(src_port=0).to_dict("records")
        report["unlabeled_laptop"] = {"count": len(frame)}
        for key, bot in models.items():
            results = bot.predict_batch(inputs)
            report["unlabeled_laptop"][key] = {
                "raw": int(sum(p.malicious for p in results)),
                "screened": int(sum(p.malicious and p.confidence >= MIN_SCORE and
                                    row["total_packets"] >= row["duration"] * MIN_SEGMENTS_PER_SECOND
                                    for p, row in zip(results, inputs, strict=True)))}
    (DEST / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    with threadpool_limits(limits=4):
        main()
