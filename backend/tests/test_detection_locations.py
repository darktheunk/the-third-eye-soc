from unittest.mock import Mock

from app.controller import main_controller


def test_fusion_keeps_reported_locations(monkeypatch):
    monkeypatch.setattr(main_controller.notification_service, "notify_alert_background", Mock())
    flow = {
        "src_ip": "192.0.2.1", "dst_ip": "10.0.0.5",
        "extra_metadata": {"src_geo": {"latitude": "12", "longitude": "0"}},
        "dst_lat": 10, "dst_lon": 20,
    }
    alert = main_controller.evaluate_flow_fusion(
        flow, {"test": {"malicious": True, "confidence": 0.92}}, Mock()
    )
    assert alert.evidence["source_geo"] == {"lat": 12, "lon": 0}
    assert alert.evidence["target_geo"] == {"lat": 10, "lon": 20}
    assert alert.evidence["fused_confidence"] == 0.92


def test_missing_or_invalid_locations_are_omitted():
    assert main_controller.location_evidence({"src_lat": 100, "src_lon": 40}) == {}
    assert main_controller.location_evidence({"src_ip": "192.0.2.1"}) == {}
