"""Select a research candidate on validation only. No deployment writes."""
import json
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits

from ai_models.common.model_registry import load_bot
from data.evaluate_ddos_transfer import KEYS
from data.import_external_datasets import checksum
from data.prepare_multisource import DEST

CAP = 0.01


def matrix(frame, bot):
    result = np.empty((len(frame), len(bot.feature_names)))
    for i, row in enumerate(frame[KEYS].itertuples(index=False, name=None)):
        result[i] = bot.feature_extractor.to_vector(dict(zip(KEYS, row)))
    return result


def rates(frame, predicted):
    view = frame[["source", "label", "weight"]].copy()
    view["positive"] = predicted
    result = {}
    for (source, label), rows in view.groupby(["source", "label"]):
        result[f"{source}:{label}"] = {
            "flows": int(rows.weight.sum()), "groups": len(rows),
            "positive": int(rows.weight[rows.positive].sum()),
            "positive_groups": int(rows.positive.sum()),
        }
    return result


def choose_threshold(frame, scores):
    # Lowest cutoff >= 0.5 satisfying both raw and grouped benign caps per year.
    threshold = 0.5
    benign = frame.loc[frame.target.eq(0)].copy()
    benign["score"] = scores[frame.target.eq(0)]
    for _, rows in benign.groupby(benign.source.str[:4]):
        rows = rows.sort_values("score", ascending=False)
        for weights in [rows.weight.to_numpy(), np.ones(len(rows))]:
            index = np.searchsorted(weights.cumsum(), CAP * weights.sum(), side="right")
            threshold = max(threshold, float(np.nextafter(rows.score.iloc[index], np.inf)))
    return threshold


def train():
    train = pd.read_csv(DEST / "train.csv", dtype={"source": str, "group_id": "uint64"})
    valid = pd.read_csv(DEST / "validation.csv", dtype={"source": str, "group_id": "uint64"})
    if train.group_id.isin(valid.group_id).any():
        raise ValueError("Overlapping groups")
    bot = load_bot("ddos_bot")
    x, vx = matrix(train, bot), matrix(valid, bot)
    # Equal total influence per source/class; reduce dominance of repeated flows.
    weights = np.sqrt(train.weight)
    weights /= weights.groupby([train.source, train.target]).transform("sum")
    weights /= weights.mean()
    trials = {
        "tree": DecisionTreeClassifier(max_depth=16, min_samples_leaf=10, random_state=42),
        "boosting": HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=63,
                                                   early_stopping=False, random_state=42),
    }
    report = {"validation": {}, "benign_cap": CAP}
    best = -1
    for name, estimator in trials.items():
        estimator.fit(x, train.target, sample_weight=weights)
        scores = estimator.predict_proba(vx)[:, 1]
        cutoff = choose_threshold(valid, scores)
        positives = scores >= cutoff
        # Give each source's attack subset equal say in selection.
        recalls = []
        for _, rows in valid[valid.target.eq(1)].groupby("source"):
            hits = positives[rows.index]
            recalls.extend([hits.mean(), np.average(hits, weights=rows.weight)])
        objective = float(np.mean(recalls))
        report["validation"][name] = dict(threshold=cutoff, mean_recall=objective,
                                           counts=rates(valid, positives))
        print(name, cutoff, objective, flush=True)
        if cutoff <= 1 and objective > best:
            best, winner = objective, name
    if best <= 0:
        raise ValueError("No candidate met the validation constraint")
    candidate = type(bot)(bot.feature_extractor, model=trials[winner],
                          decision_threshold=report["validation"][winner]["threshold"])
    artifact = DEST / "candidate.pkl"
    candidate.save(str(artifact))
    report.update(winner=winner, sha256=checksum(artifact),
                  training_sha256=checksum(DEST / "train.csv"),
                  validation_sha256=checksum(DEST / "validation.csv"))
    (DEST / "selection.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Frozen:", winner)


if __name__ == "__main__":
    with threadpool_limits(limits=4):
        train()
