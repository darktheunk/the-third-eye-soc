import csv

import pytest

from data.import_external_datasets import COLUMNS, prepare


def capture(path, rows):
    with path.open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow([" " + key for key in COLUMNS])
        for duration, port, label in rows:
            writer.writerow([port, duration, 3, 2, 400, 100, 1, 1, 0, label])
    return path


def test_units_and_labels(tmp_path):
    rows = [(125000, i, name) for i, name in enumerate([
        "BENIGN", "Infiltration", "DoS slowloris", "DDoS", "Web Attack � XSS", "Bot"])]
    df, report = prepare([capture(tmp_path / "sample.csv", rows)])
    assert list(df.attack_type) == ["BENIGN", "INFILTRATION", "DOS_SLOWLORIS", "DDOS", "WEB_XSS", "BOT"]
    assert df.duration.eq(0.125).all() and df.flow_rate_bps.eq(32000).all()
    assert df.packet_rate_pps.eq(40).all()
    assert df.split.nunique() == 1
    assert report["usable"] == 6
    assert "src_ip" not in df and "protocol" not in df


def test_duplicates_invalid_and_conflicts(tmp_path):
    paths = [capture(tmp_path / "a.csv", [(10, 80, "BENIGN"), (0, 80, "Bot"), ("Inf", 80, "Bot"),
                                        (20, 90, "DDoS"), (1, 10, "")]),
             capture(tmp_path / "b.csv", [(10, 80, "BENIGN"), (10, 80, "DDoS")])]
    df, report = prepare(paths)
    assert report["input_rows"] == 7
    assert report["duplicates"] == 1 and report["conflict_rows"] == 2
    assert report["sources"]["a.csv"]["invalid"] == 2
    assert report["sources"]["a.csv"]["zero_duration"] == 1
    assert df.loc[df.split != "conflicts", "duration_us"].tolist() == [20]


def test_unrecognized_labels_fail_closed(tmp_path):
    with pytest.raises(ValueError, match="unknown labels"):
        prepare([capture(tmp_path / "unknown.csv", [(50, 80, "unknown")])])


def test_ddos_threshold_excludes_unacceptable_false_positives():
    import numpy as np
    from data.train_cicids_ddos import select_threshold, metrics

    y = np.array([0] * 100 + [1, 1])
    scores = np.array([0.1] * 99 + [0.8, 0.7, 0.9])
    threshold = select_threshold(y, scores)
    assert threshold == 0.9
    result = metrics(y, scores >= threshold)
    assert result["fp"] == 0 and result["recall"] == 0.5
    assert select_threshold(y, np.ones(len(y))) is None


def test_training_uses_serving_features_only(tmp_path, monkeypatch):
    from ai_models.common.model_registry import load_bot
    from data import train_cicids_ddos as training

    monkeypatch.setattr(training, "OUT", tmp_path)
    path = tmp_path / "train.csv"
    path.write_text("duration,total_packets,total_bytes,attack_type,split,dst_port\n"
                    "3,10,44,BENIGN,train,80\n3,10,44,DDOS,train,443\n5,2,10,BOT,train,1\n")
    extractor = load_bot("ddos_bot").feature_extractor
    matrix, labels = training.read_split("train", extractor)
    assert labels.tolist() == [0, 1]
    expected = extractor.to_vector({"duration": 3, "total_packets": 10, "total_bytes": 44})
    assert matrix.tolist() == [expected, expected]
