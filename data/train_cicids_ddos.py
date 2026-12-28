"""Offline CIC-IDS2017 comparison. Outputs never replace the serving model."""
import json
from time import perf_counter

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits

from ai_models.common.model_registry import load_bot
from data.evaluate_cicids2017 import MODEL, OUT
from data.import_external_datasets import checksum

INPUTS = ["duration", "total_packets", "total_bytes"]
CAP = 0.005
SEED = 42


def read_split(name, extractor):
    df = pd.read_csv(OUT / f"{name}.csv", usecols=INPUTS + ["attack_type", "split"])
    if not df.split.eq(name).all():
        raise ValueError("Unexpected split")
    df = df.loc[df.attack_type.isin(["DDOS", "BENIGN"])]
    y = df.attack_type.eq("DDOS").to_numpy(dtype=int)
    if len(np.unique(y)) != 2:
        raise ValueError("Both classes required")
    matrix = np.empty((len(df), len(extractor.FEATURE_NAMES)))
    for i, values in enumerate(df[INPUTS].itertuples(index=False, name=None)):
        matrix[i] = extractor.to_vector(dict(zip(INPUTS, values)))
    if not np.isfinite(matrix).all():
        raise ValueError("Nonfinite features")
    print(name, len(y), "DDoS", y.sum(), flush=True)
    return matrix, y


def metrics(y, predicted):
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel().tolist()
    return dict(tn=tn, fp=fp, fn=fn, tp=tp, precision=tp/max(1,tp+fp),
                recall=tp/(tp+fn), f1=2*tp/max(1,2*tp+fp+fn), fpr=fp/(fp+tn))


def select_threshold(y, scores):
    fpr, recall, threshold = roc_curve(y, scores, drop_intermediate=False)
    positives = y.sum()
    tp = recall * positives
    f1 = 2*tp/(positives + tp + fpr*(len(y)-positives))
    valid = (fpr <= CAP) & (threshold >= 0.5) & np.isfinite(threshold) & (tp > 0)
    if not valid.any():
        return None
    return float(threshold[np.argmax(np.where(valid, f1, -1))])


def candidates():
    common = dict(class_weight="balanced", random_state=SEED)
    yield "logistic", make_pipeline(FunctionTransformer(np.log1p), StandardScaler(),
                                    LogisticRegression(max_iter=500, **common))
    yield "tree", DecisionTreeClassifier(max_depth=14, min_samples_leaf=20, **common)
    yield "boosting", HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=31,
                                                     min_samples_leaf=30, early_stopping=False, **common)


def run():
    baseline = load_bot("ddos_bot", str(MODEL))
    report = dict(baseline_sha256=checksum(MODEL), sklearn=sklearn.__version__,
                  data_report_sha256=checksum(OUT / "report.json"), max_validation_fpr=CAP,
                  inputs=INPUTS, seed=SEED, validation={})
    x, y = read_split("train", baseline.feature_extractor)
    vx, vy = read_split("validation", baseline.feature_extractor)
    best = None
    for name, estimator in candidates():
        start = perf_counter()
        estimator.fit(x, y)
        seconds = perf_counter() - start
        scores = estimator.predict_proba(vx)[:, 1]
        threshold = select_threshold(vy, scores)
        row = dict(seconds=round(seconds, 2), threshold=threshold, default=metrics(vy, scores >= 0.5))
        if threshold is not None:
            row["selected"] = metrics(vy, scores >= threshold)
            rank = (row["selected"]["f1"], -row["selected"]["fpr"])
            if best is None or rank > best[0]:
                best = rank, name, estimator, threshold
        report["validation"][name] = row
        print(name, row, flush=True)
    if best is None:
        raise RuntimeError("No model met the validation constraint")
    _, name, estimator, threshold = best
    candidate = type(baseline)(baseline.feature_extractor, model=estimator, decision_threshold=threshold)
    artifact = OUT / "ddos_candidate.pkl"
    candidate.save(str(artifact))
    restored = load_bot("ddos_bot", str(artifact))
    np.testing.assert_allclose(estimator.predict_proba(vx[:128]), restored.model.predict_proba(vx[:128]))
    report.update(winner=name, candidate_sha256=checksum(artifact), threshold=threshold)
    del x, y, vx, vy
    tx, ty = read_split("test", baseline.feature_extractor)
    report["test"] = {}
    for label, bot in [("baseline", baseline), ("candidate", restored)]:
        start = perf_counter()
        predicted = bot.model.predict_proba(tx)[:, 1] >= bot.decision_threshold
        elapsed = perf_counter() - start
        report["test"][label] = dict(**metrics(ty, predicted), batch_seconds=round(elapsed, 3))
    if checksum(MODEL) != report["baseline_sha256"]:
        raise RuntimeError("Serving model changed during comparison")
    (OUT / "ddos_comparison.json").write_text(json.dumps(report, indent=2) + "\n")
    print(name, report["test"])


if __name__ == "__main__":
    with threadpool_limits(limits=4):
        run()
