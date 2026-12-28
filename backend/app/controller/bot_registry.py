import math
import requests
from typing import Dict, Any, List
from app.utils.logger import setup_logger
from app.config import settings  # Load environment settings before constructing the registry.

logger = setup_logger(__name__)

def timing_sample(flow):
    """Two observed intervals are the minimum needed to measure variation."""
    for data in (flow, flow.get("extra_metadata") or {}):
        if not isinstance(data, dict):
            continue
        for key in ("inter_arrival_times", "intervals", "timestamps"):
            values = data.get(key)
            minimum = 3 if key == "timestamps" else 2
            if not isinstance(values, list) or len(values) < minimum:
                continue
            if not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in values):
                continue
            if (max(values) > min(values) if key == "timestamps" else any(values)):
                return {key: values}
    return None


class BotRegistry:
    def __init__(self):
        self.ai_service_url = settings.AI_SERVICE_URL
        self.active_bots = [
            "ddos_bot",
            "beaconing_bot", 
            "dga_dns_bot",
            "encrypted_malware_bot",
            "scanning_bot",
            "exfiltration_bot"
        ]

    def eligible_bots(self, flow_data):
        if (flow_data.get("extra_metadata") or {}).get("source") == "laptop_totals":
            return ["ddos_bot", "exfiltration_bot"]
        return [name for name in self.active_bots
                if name != "beaconing_bot" or timing_sample(flow_data) is not None]

    def dispatch_to_bots(self, flow_data: Dict[str, Any], *, only=None) -> List[Dict[str, Any]]:
        """
        Send a flow or aggregated window to all registered bots for inference.
        Returns a list of predictions.
        """
        import concurrent.futures
        predictions = []

        def call_single_bot(bot_name: str):
            payload = flow_data
            if bot_name == "beaconing_bot":
                payload = timing_sample(flow_data)
                if payload is None:
                    return None
            try:
                response = requests.post(
                    f"{self.ai_service_url}/predict/{bot_name}", 
                    json=payload,
                    timeout=5.0
                )
                if response.status_code == 200:
                    res = response.json()
                    res["bot_name"] = bot_name
                    return res
                else:
                    logger.error(f"Failed to get prediction for {bot_name}: {response.status_code}")
            except Exception as e:
                logger.error(f"Error dispatching to {bot_name}: {e}")
            return None

        bots = [name for name in self.eligible_bots(flow_data) if only is None or name in only]
        if not bots:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(bots)) as executor:
            results = executor.map(call_single_bot, bots)
            for res in results:
                if res:
                    predictions.append(res)
                    
        return predictions

bot_registry = BotRegistry()
