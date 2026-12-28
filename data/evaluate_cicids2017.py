"""Offline, validation-only DDoS vs benign baseline for the saved SOC model."""
import hashlib
import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from ai_models.common.model_registry import load_bot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/processed/cicids2017"
MODEL = ROOT / "ai_models/saved_models/ddos_bot.pkl"


def evaluate():
    bot = load_bot("ddos_bot", str(MODEL))
    # Use only features also present in the laptop intake. Do not use filenames,
    # ports, labels, split IDs, or TCP flags as predictors.
    inputs = ["duration", "total_bytes", "total_packets"]
    actual, predicted = [], []
    for df in pd.read_csv(OUT / "validation.csv", chunksize=10000, usecols=inputs + ["attack_type"]):
        subset = df[df.attack_type.isin(["DDOS", "BENIGN"])]
        actual.extend(subset.attack_type.eq("DDOS"))
        predictions = bot.predict_batch(subset[inputs].to_dict("records"))
        predicted.extend(result.malicious for result in predictions)
    if len(set(actual)) != 2:
        raise ValueError("Both benchmark classes are required")
    tn, fp, fn, tp = confusion_matrix(actual, predicted, labels=[False, True]).ravel().tolist()
    precision, recall, f1, _ = precision_recall_fscore_support(
        actual, predicted, average="binary", zero_division=0)
    report = dict(model_sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
                  split="validation", inputs=inputs, samples=len(actual),
                  true_negative=tn, false_positive=fp, false_negative=fn, true_positive=tp,
                  false_positive_rate=fp/(fp+tn), precision=precision, recall=recall, f1=f1)
    text = json.dumps(report, indent=2)
    print(text)
    (OUT / "ddos_validation.json").write_text(text + "\n")


if __name__ == "__main__":
    evaluate()
