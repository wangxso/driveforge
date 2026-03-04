"""
Traffic flow: map DSL traffic_flow { density, aggressiveness } to CARLA TrafficManager.
density 0.2 -> ~20 vehicles, 0.8 -> ~80; aggressiveness -> distance_to_leading and speed_difference.
"""
from typing import Any, Optional

# Density [0, 1] -> approximate vehicle count (linear interpolation)
DENSITY_MIN, DENSITY_MAX = 20, 80


def density_to_vehicle_count(density: float) -> int:
    return int(DENSITY_MIN + (DENSITY_MAX - DENSITY_MIN) * max(0, min(1, density)))


def aggressiveness_to_tm_params(aggressiveness: float) -> dict[str, float]:
    """
    aggressiveness in [0, 1] -> distance_to_leading_vehicle (m), percentage_speed_difference.
    Higher aggressiveness = smaller distance, higher speed variance.
    """
    ag = max(0, min(1, aggressiveness))
    # distance_to_leading: 2.5 (calm) -> 1.0 (aggressive)
    distance = 2.5 - 1.5 * ag
    # percentage_speed_difference: 0 -> 40 (more variance when aggressive)
    speed_diff = 40 * ag
    return {"distance_to_leading_vehicle": distance, "percentage_speed_difference": speed_diff}


def apply_traffic_flow(tm: Any, dsl_traffic_flow: dict, seed: Optional[int] = None) -> int:
    """
    Apply traffic_flow from DSL to CARLA TrafficManager.
    tm: client.get_trafficmanager(port)
    dsl_traffic_flow: { "density": 0.8, "aggressiveness": 0.7 }
    Returns vehicle count to spawn.
    """
    density = dsl_traffic_flow.get("density", 0.3)
    aggressiveness = dsl_traffic_flow.get("aggressiveness", 0.0)
    if seed is not None:
        tm.set_random_device_seed(seed)
    params = aggressiveness_to_tm_params(aggressiveness)
    tm.set_global_distance_to_leading_vehicle(params["distance_to_leading_vehicle"])
    tm.global_percentage_speed_difference(params["percentage_speed_difference"])
    return density_to_vehicle_count(density)


# Example usage (when CARLA client available):
# tm = client.get_trafficmanager(port)
# n = apply_traffic_flow(tm, dsl.get("traffic_flow", {}), seed=42)
# # Then spawn n vehicles and let TM control them
