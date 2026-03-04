"""Tests for scene_parser/schema.py: validate_dsl boundary cases."""
import pytest
from scene_parser.schema import validate_dsl


class TestValidateDsl:
    def test_minimal_valid(self):
        dsl = {"ego": {"speed": 40}, "actors": [{"type": "vehicle"}]}
        ok, msg = validate_dsl(dsl)
        assert ok is True
        assert msg == ""

    def test_not_a_dict(self):
        ok, msg = validate_dsl("not a dict")
        assert ok is False
        assert "dict" in msg.lower()

    def test_none_input(self):
        ok, msg = validate_dsl(None)
        assert ok is False

    def test_missing_ego(self):
        ok, msg = validate_dsl({"actors": [{"type": "vehicle"}]})
        assert ok is False
        assert "ego" in msg.lower()

    def test_missing_actors(self):
        ok, msg = validate_dsl({"ego": {"speed": 30}})
        assert ok is False
        assert "actors" in msg.lower()

    def test_actors_not_list(self):
        ok, msg = validate_dsl({"ego": {}, "actors": "not a list"})
        assert ok is False
        assert "actors" in msg.lower()

    def test_actor_not_dict(self):
        ok, msg = validate_dsl({"ego": {}, "actors": ["string"]})
        assert ok is False
        assert "actors[0]" in msg

    def test_actor_missing_type(self):
        ok, msg = validate_dsl({"ego": {}, "actors": [{"behavior": "cut_in"}]})
        assert ok is False
        assert "type" in msg.lower()

    def test_weather_rain_out_of_range(self):
        dsl = {
            "ego": {},
            "actors": [{"type": "vehicle"}],
            "weather": {"rain": 1.5},
        }
        ok, msg = validate_dsl(dsl)
        assert ok is False
        assert "rain" in msg.lower()

    def test_weather_rain_valid(self):
        dsl = {
            "ego": {},
            "actors": [{"type": "vehicle"}],
            "weather": {"rain": 0.5},
        }
        ok, msg = validate_dsl(dsl)
        assert ok is True

    def test_map_is_optional(self):
        """Map can be omitted — pipeline auto-fills it."""
        dsl = {"ego": {"speed": 30}, "actors": [{"type": "vehicle"}]}
        ok, msg = validate_dsl(dsl)
        assert ok is True

    def test_full_dsl(self):
        dsl = {
            "map": "Town03",
            "ego": {"speed": 50},
            "actors": [
                {"type": "vehicle", "relative_position": "ahead", "behavior": "crossing", "trigger_distance": 20},
                {"type": "pedestrian", "relative_position": "right", "behavior": "jaywalking", "trigger_distance": 10},
            ],
            "weather": {"rain": 0.3, "cloudiness": 0.5},
            "traffic_flow": {"density": 0.5, "aggressiveness": 0.2},
            "sensor_disturbance": {"camera_blur": 0.1, "lidar_dropout": 0.05, "gps_bias": 0.3},
            "risk_category": "intersection_conflict",
        }
        ok, msg = validate_dsl(dsl)
        assert ok is True

    def test_empty_actors_list(self):
        """Empty actor list should still be valid (no actors is odd but not invalid structurally)."""
        dsl = {"ego": {}, "actors": []}
        ok, msg = validate_dsl(dsl)
        assert ok is True

    def test_multiple_actors_one_bad(self):
        dsl = {
            "ego": {},
            "actors": [
                {"type": "vehicle"},
                {"behavior": "lane_change"},  # missing type
            ],
        }
        ok, msg = validate_dsl(dsl)
        assert ok is False
        assert "actors[1]" in msg
