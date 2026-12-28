import json

import numpy as np
import pandas as pd
import pytest

from data.prepare_laptop import prepare
from data.prepare_multisource import collapse
from data.train_multisource import choose_threshold
from data.evaluate_multisource import summarize


def test_laptop_summary_boundary(tmp_path):
    window = dict(window_id="b"*32, bytes_in=700, bytes_out=300, pkts_in=20, pkts_out=10,
                  duration=30, summary=dict(sockets_seen=5, unique_peers=3, new_sockets=2,
                  samples=11, mean_observed_seconds=10, peak_segments_per_second=12,
                  segment_rate_stddev=1.3, truncated=False))
    path = tmp_path / "windows.jsonl"
    path.write_text((json.dumps(window) + "\n") * 2)
    frame = prepare([path])
    assert len(frame) == 1
    assert not {"window_id", "target", "label"}.intersection(frame)
    assert frame.iloc[0].new_sockets_per_minute == 4
    with path.open("a") as out:
        out.write(json.dumps(dict(window, peer="private")))
    with pytest.raises(ValueError):
        prepare([path])


def test_effective_inputs_and_multiplicity():
    frame = pd.DataFrame(dict(duration_us=[1, 90, 100, 200], total_packets=[2]*4,
                              total_bytes=[3]*4, label=["Syn", "Syn", "BENIGN", "BENIGN"],
                              source=["2019", "2019", "2017", "2017"]))
    compressed = collapse(frame)
    assert len(compressed) == 3
    assert compressed.group_id.nunique() == 2
    report = summarize(compressed, {"sample": np.array([True, True, False])})["sample"]
    assert report["tp"] == 2 and report["tn"] == report["fp"] == 1


def test_threshold_accounts_for_repeated_false_positives_by_year():
    frame = pd.DataFrame(dict(target=[0]*300, source=["2017"]*200 + ["2019"]*100,
                              weight=[1]*299+[90]))
    scores = np.array([0.02]*299+[0.91])
    assert choose_threshold(frame, scores) > 0.91
