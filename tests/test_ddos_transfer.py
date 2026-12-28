import numpy as np
import pytest

from data.evaluate_ddos_transfer import load_capture, score_capture


def test_capture_filters_rows_and_weights_repeated_inputs(tmp_path):
    path = tmp_path / "flows.csv"
    path.write_text("Flow Duration, Total Fwd Packets, Total Backward Packets,"
                    " Total Length of Fwd Packets, Total Length of Bwd Packets, Label\n"
                    "1000,1,2,40,30,Syn\n1000,1,2,40,30,Syn\n"
                    "1000,1,2,40,30,BENIGN\n0,1,1,1,1,Syn\nInf,1,1,1,1,BENIGN\n")
    df, info = load_capture(path)
    assert info["excluded"] == 2
    assert df.iloc[0].duration == 0.001

    class Positive:
        decision_threshold = 0.9

        def to_vector(self, row):
            assert row == {"duration": 0.001, "total_packets": 3, "total_bytes": 70}
            return [row["duration"]]

        def predict_proba(self, x):
            assert len(x) == 1
            return np.array([[0.1, 0.9]])

    bot = Positive()
    bot.model = bot.feature_extractor = bot
    report = score_capture(df, {"baseline": bot})
    assert report["Syn"]["positive"]["baseline"] == 2
    assert report["Syn"]["distinct_positive"]["baseline"] == 1
    assert report["BENIGN"]["positive"]["baseline"] == 1
    path.write_text(path.read_text().replace("Syn", "unknown"))
    with pytest.raises(ValueError, match="label"):
        load_capture(path)
