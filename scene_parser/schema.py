"""
JSON Schema for Scene DSL. Used for validation and LLM structured output.
"""
SCENE_DSL_SCHEMA = {
    "type": "object",
    "required": ["ego", "actors"],
    "properties": {
        "map": {"type": "string", "description": "CARLA map name, e.g. Town05. Optional; if omitted, system will auto-select."},
        "junction": {"type": "boolean", "description": "Whether scenario is at junction"},
        "time_of_day": {"type": "string", "enum": ["dawn", "morning", "noon", "afternoon", "dusk", "night"]},
        "weather": {
            "type": "object",
            "properties": {
                "rain": {"type": "number", "minimum": 0, "maximum": 1},
                "cloudiness": {"type": "number", "minimum": 0, "maximum": 1},
                "fog": {"type": "number", "minimum": 0, "maximum": 1},
                "wind": {"type": "number", "minimum": 0, "maximum": 1},
                "sun_altitude_angle": {"type": "number", "minimum": -90, "maximum": 90},
            },
        },
        "ego": {
            "type": "object",
            "properties": {
                "speed": {"type": "number", "minimum": 0},
                "lane": {"type": "string"},
                "route": {
                    "type": "string",
                    "enum": ["straight", "turn_left", "turn_right", "merge", "yield", "u_turn"],
                    "description": "Intended maneuver at next junction. Use 'turn_left' when ego turns left, etc.",
                },
            },
        },
        "actors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["vehicle", "pedestrian", "cyclist", "motorcycle"]},
                    "relative_position": {"type": "string"},
                    "behavior": {"type": "string"},
                    "trigger_distance": {"type": "number"},
                    "speed": {"type": "number"},
                    "model": {"type": "string"},
                },
            },
        },
        "risk_category": {"type": "string"},
        "traffic_flow": {
            "type": "object",
            "properties": {
                "density": {"type": "number", "minimum": 0, "maximum": 1},
                "aggressiveness": {"type": "number", "minimum": 0, "maximum": 1},
            },
        },
        "sensor_disturbance": {
            "type": "object",
            "properties": {
                "camera_blur": {"type": "number", "minimum": 0, "maximum": 1},
                "lidar_dropout": {"type": "number", "minimum": 0, "maximum": 1},
                "gps_bias": {"type": "number"},
            },
        },
        "ad_system": {
            "type": "object",
            "description": "Autonomous driving system configuration",
            "properties": {
                "type": {
                    "type": "string",
                    "enum": ["autopilot", "apollo", "autoware", "custom"],
                    "description": "AD system type: autopilot (CARLA built-in), apollo, autoware"
                },
                "config": {
                    "type": "object",
                    "description": "System-specific configuration",
                    "properties": {
                        "apollo_root": {"type": "string"},
                        "cyber_master_ip": {"type": "string"},
                        "autoware_root": {"type": "string"},
                        "ros_domain_id": {"type": "integer"},
                        "map_path": {"type": "string"},
                        "target_speed": {"type": "number"},
                    },
                },
                "sensors": {
                    "type": "array",
                    "description": "Custom sensor configuration",
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string"},
                            "id": {"type": "string"},
                            "location": {"type": "object"},
                            "rotation": {"type": "object"},
                            "attributes": {"type": "object"},
                        },
                    },
                },
            },
        },
        "destination": {
            "type": "object",
            "description": "Navigation destination for AD system",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
                "z": {"type": "number"},
                "yaw": {"type": "number"},
            },
        },
    },
    "additionalProperties": True,
}


def validate_dsl(d: dict) -> tuple[bool, str]:
    """Validate DSL dict against schema. Returns (ok, error_message)."""
    if not isinstance(d, dict):
        return False, "DSL must be a dict"
    # map is optional; pipeline will auto-fill if missing
    if "ego" not in d:
        return False, "Missing 'ego'"
    if "actors" not in d or not isinstance(d["actors"], list):
        return False, "Missing or invalid 'actors'"
    if d.get("weather"):
        w = d["weather"]
        if "rain" in w and not (0 <= w["rain"] <= 1):
            return False, "weather.rain must be in [0,1]"
    for i, a in enumerate(d["actors"]):
        if not isinstance(a, dict):
            return False, f"actors[{i}] must be object"
        if "type" not in a:
            return False, f"actors[{i}] missing 'type'"
    return True, ""
