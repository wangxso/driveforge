"""
Unified metrics: TTC, min_distance, lane_departure, control_instability.
Computed from CARLA / ScenarioRunner callbacks or log parsing.
"""
import math
from typing import Any, Optional


def compute_ttc(distance: float, v_ego: float, v_actor: float) -> Optional[float]:
    """
    TTC = d / (v_ego - v_actor). Only when relative speed > 0 (closing).
    Returns None if not applicable.
    """
    relative_speed = v_ego - v_actor
    if relative_speed <= 0 or distance <= 0:
        return None
    return distance / relative_speed


def aggregate_min_ttc(ttc_samples: list[float]) -> Optional[float]:
    """Min TTC over a run (most critical moment)."""
    valid = [t for t in ttc_samples if t is not None and t > 0]
    return min(valid) if valid else None


def parse_metrics_from_log(log: str) -> dict[str, Any]:
    """
    Parse runner log for DRIVEFORGE_METRICS JSON line or similar.
    Returns dict with collision, min_ttc, min_distance, lane_departure, control_instability.
    """
    result = {
        "collision": False,
        "min_ttc": None,
        "min_distance": None,
        "lane_departure": None,
        "control_instability": None,
    }
    for line in log.splitlines():
        if "DRIVEFORGE_METRICS:" in line:
            try:
                import json
                json_str = line.split("DRIVEFORGE_METRICS:")[1].strip()
                data = json.loads(json_str)
                result["collision"] = data.get("collision", False)
                result["min_ttc"] = data.get("min_ttc")
                result["min_distance"] = data.get("min_distance")
                result["lane_departure"] = data.get("lane_departure")
                result["control_instability"] = data.get("control_instability")
            except Exception:
                pass
            break
    return result
