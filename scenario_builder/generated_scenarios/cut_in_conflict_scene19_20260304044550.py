"""
Generated cut-in / junction scenario. Compatible with ScenarioRunner pattern.
Map: Town05, Ego: 40 km/h, Rain: 0.8
"""
# Placeholder values for ScenarioRunner / CARLA - replace with actual API when integrating
SCENARIO_MAP = "Town05"
EGO_SPEED = 40
TRIGGER_DISTANCE = 15
RAIN = 0.8
ACTORS_SPEC = [{"type": "vehicle", "relative_position": "left", "behavior": "sudden_right_turn", "trigger_distance": 15}]

# TrafficManager params from traffic_flow
TRAFFIC_DENSITY = 0.6
TRAFFIC_AGGRESSIVENESS = 0.5

# Sensor disturbance
SENSOR_CAMERA_BLUR = 0.3
SENSOR_LIDAR_DROPOUT = 0
SENSOR_GPS_BIAS = 0

def get_config():
    return {
        "map": SCENARIO_MAP,
        "ego_speed": EGO_SPEED,
        "trigger_distance": TRIGGER_DISTANCE,
        "weather_rain": RAIN,
        "actors": ACTORS_SPEC,
        "traffic_density": TRAFFIC_DENSITY,
        "traffic_aggressiveness": TRAFFIC_AGGRESSIVENESS,
        "camera_blur": SENSOR_CAMERA_BLUR,
        "lidar_dropout": SENSOR_LIDAR_DROPOUT,
        "gps_bias": SENSOR_GPS_BIAS,
    }