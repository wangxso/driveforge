"""
OpenSCENARIO 2.0 (.osc) file parser.

Extracts scenario configuration from DriveForge-generated .osc files
into a flat dict consumable by the CARLA runner.
"""
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger("driveforge.osc2_parser")

# ── regex patterns for the structured blocks we emit ──

_RE_MAP = re.compile(r'^\s*map:\s*"([^"]+)"', re.MULTILINE)
_RE_TIME_OF_DAY = re.compile(r'^\s*time_of_day:\s*"([^"]+)"', re.MULTILINE)

_RE_KEEP = re.compile(
    r'keep\(it\.(\w+)\s*==\s*(?:"([^"]+)"|(-?\d+(?:\.\d+)?))',
)

_RE_WEATHER_RAIN = re.compile(r'^\s*rain:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_WEATHER_CLOUD = re.compile(r'^\s*cloudiness:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_WEATHER_FOG = re.compile(r'^\s*fog:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_WEATHER_WIND = re.compile(r'^\s*wind:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_SUN_ANGLE = re.compile(r'^\s*sun_altitude_angle:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)

_RE_TRAFFIC_DENSITY = re.compile(r'^\s*density:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_TRAFFIC_AGGR = re.compile(r'^\s*aggressiveness:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)

_RE_SENSOR_BLUR = re.compile(r'^\s*camera_blur:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_SENSOR_LIDAR = re.compile(r'^\s*lidar_dropout:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)
_RE_SENSOR_GPS = re.compile(r'^\s*gps_bias:\s*(-?\d+(?:\.\d+)?)', re.MULTILINE)


def _float(match, default: float = 0.0) -> float:
    if match:
        return float(match.group(1))
    return default


def _parse_actors(text: str) -> list[dict[str, Any]]:
    """Extract actor blocks from OSC2 text (vehicle, walker, bicycle, motorcycle)."""
    actors: list[dict[str, Any]] = []
    actor_pattern = re.compile(
        r'actor_\d+:\s*(?:vehicle|walker|bicycle|motorcycle)\s+with:\s*\n((?:\s+keep\(.*\)\s*\n)+)',
        re.MULTILINE,
    )
    for block_match in actor_pattern.finditer(text):
        block = block_match.group(1)
        actor: dict[str, Any] = {}
        for keep_match in _RE_KEEP.finditer(block):
            key = keep_match.group(1)
            str_val = keep_match.group(2)
            num_val = keep_match.group(3)
            if key == "name":
                continue
            if key == "initial_speed":
                # Normalize initial_speed → speed for runner compatibility
                actor["speed"] = float(num_val) if num_val else 40.0
                continue
            if key == "trigger_distance":
                actor["trigger_distance"] = float(num_val) if num_val else 15.0
                continue
            if str_val is not None:
                actor[key] = str_val
            elif num_val is not None:
                actor[key] = float(num_val) if "." in num_val else int(num_val)
        if actor:
            actors.append(actor)
    return actors


def _parse_ego(text: str) -> dict[str, Any]:
    """Extract ego vehicle config."""
    ego: dict[str, Any] = {}
    ego_pattern = re.compile(
        r'ego_vehicle:\s*vehicle\s+with:\s*\n((?:\s+keep\(.*\)\s*\n)+)',
        re.MULTILINE,
    )
    m = ego_pattern.search(text)
    if m:
        block = m.group(1)
        for keep_match in _RE_KEEP.finditer(block):
            key = keep_match.group(1)
            str_val = keep_match.group(2)
            num_val = keep_match.group(3)
            if key == "initial_speed":
                ego["speed"] = float(num_val) if num_val else 40
            elif key == "model":
                ego["model"] = str_val
            elif key == "lane":
                ego["lane"] = str_val
            elif key == "route":
                ego["route"] = str_val
    return ego


def parse_osc2(path: str) -> dict[str, Any]:
    """
    Parse a DriveForge-generated .osc file and return a config dict
    compatible with the CARLA runner's _load_scenario_config().
    """
    text = Path(path).read_text(encoding="utf-8")

    map_match = _RE_MAP.search(text)
    map_name = map_match.group(1) if map_match else "Town05"

    ego = _parse_ego(text)
    ego_speed = ego.get("speed", 40)

    actors = _parse_actors(text)
    trigger_distance = actors[0].get("trigger_distance", 15) if actors else 15

    time_match = _RE_TIME_OF_DAY.search(text)
    time_of_day = time_match.group(1) if time_match else None

    config: dict[str, Any] = {
        "map": map_name,
        "ego_speed": ego_speed,
        "trigger_distance": trigger_distance,
        "actors": actors,
        # weather
        "weather_rain": _float(_RE_WEATHER_RAIN.search(text)),
        "weather_cloudiness": _float(_RE_WEATHER_CLOUD.search(text)),
        "weather_fog": _float(_RE_WEATHER_FOG.search(text)),
        "weather_wind": _float(_RE_WEATHER_WIND.search(text)),
        "sun_altitude_angle": _float(_RE_SUN_ANGLE.search(text), 70.0),
        # traffic
        "traffic_density": _float(_RE_TRAFFIC_DENSITY.search(text), 0.3),
        "traffic_aggressiveness": _float(_RE_TRAFFIC_AGGR.search(text)),
        # sensor disturbance
        "camera_blur": _float(_RE_SENSOR_BLUR.search(text)),
        "lidar_dropout": _float(_RE_SENSOR_LIDAR.search(text)),
        "gps_bias": _float(_RE_SENSOR_GPS.search(text)),
    }

    if time_of_day:
        config["time_of_day"] = time_of_day
    if ego.get("lane"):
        config["ego_lane"] = ego["lane"]
    if ego.get("route"):
        config["ego_route"] = ego["route"]

    logger.info(
        f"Parsed OSC2: map={config['map']}, ego_speed={config['ego_speed']}, "
        f"ego_route={config.get('ego_route', 'straight')}, "
        f"actors={len(actors)}, rain={config['weather_rain']}, "
        f"fog={config['weather_fog']}, time={time_of_day or 'auto'}"
    )
    return config
