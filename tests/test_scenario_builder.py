"""Tests for scenario_builder: OSC2 generation + parsing round-trip."""
import json
import os
import pytest
from pathlib import Path

from scenario_builder.generator import generate_scenario_file, GENERATED_DIR
from scenario_builder.osc2_parser import parse_osc2, _parse_actors, _parse_ego


# ── Fixtures ──

@pytest.fixture
def sample_dsl():
    return {
        "map": "Town03",
        "risk_category": "cut_in_conflict",
        "ego": {"speed": 45},
        "actors": [
            {"type": "vehicle", "relative_position": "ahead", "behavior": "cut_in", "trigger_distance": 18},
            {"type": "vehicle", "relative_position": "left", "behavior": "lane_change", "trigger_distance": 12},
        ],
        "weather": {"rain": 0.35, "cloudiness": 0.2},
        "traffic_flow": {"density": 0.45, "aggressiveness": 0.1},
        "sensor_disturbance": {"camera_blur": 0.15, "lidar_dropout": 0.08, "gps_bias": 0.25},
    }


@pytest.fixture
def generated_osc(sample_dsl, tmp_path):
    """Generate an OSC2 file and return its path."""
    path = generate_scenario_file(sample_dsl, scene_id=777, suffix="_test")
    assert path is not None
    yield path
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


# ═══════════════════════ Generator ═══════════════════════

class TestGenerator:
    def test_generates_osc_file(self, sample_dsl):
        path = generate_scenario_file(sample_dsl, scene_id=888)
        assert path is not None
        assert path.endswith(".osc")
        assert Path(path).exists()
        os.unlink(path)

    def test_file_contains_map(self, generated_osc):
        text = Path(generated_osc).read_text()
        assert 'map: "Town03"' in text

    def test_file_contains_ego_speed(self, generated_osc):
        text = Path(generated_osc).read_text()
        assert "45kph" in text

    def test_file_contains_actors(self, generated_osc):
        text = Path(generated_osc).read_text()
        assert "actor_1" in text
        assert "actor_2" in text
        assert "cut_in" in text
        assert "lane_change" in text

    def test_file_contains_weather(self, generated_osc):
        text = Path(generated_osc).read_text()
        assert "rain: 0.35" in text
        assert "cloudiness: 0.2" in text

    def test_file_contains_traffic(self, generated_osc):
        text = Path(generated_osc).read_text()
        assert "density: 0.45" in text

    def test_file_contains_sensors(self, generated_osc):
        text = Path(generated_osc).read_text()
        assert "camera_blur: 0.15" in text

    def test_returns_none_for_missing_template(self, monkeypatch):
        """If template doesn't exist, should return None."""
        import scenario_builder.generator as gen
        monkeypatch.setattr(gen, "_env", gen.Environment(loader=gen.FileSystemLoader("/nonexistent")))
        result = generate_scenario_file({"map": "X", "ego": {}, "actors": []})
        assert result is None

    def test_minimal_dsl(self):
        """Minimal DSL should still produce a valid file."""
        dsl = {"ego": {}, "actors": [], "risk_category": "test"}
        path = generate_scenario_file(dsl, scene_id=999)
        assert path is not None
        text = Path(path).read_text()
        assert "scenario" in text
        os.unlink(path)


# ═══════════════════════ OSC2 Parser ═══════════════════════

class TestOsc2Parser:
    def test_roundtrip_map(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert config["map"] == "Town03"

    def test_roundtrip_ego_speed(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert config["ego_speed"] == pytest.approx(45.0)

    def test_roundtrip_actors_count(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert len(config["actors"]) == 2

    def test_roundtrip_actor_fields(self, generated_osc):
        config = parse_osc2(generated_osc)
        a1 = config["actors"][0]
        assert a1["relative_position"] == "ahead"
        assert a1["behavior"] == "cut_in"
        assert a1["trigger_distance"] == 18

    def test_roundtrip_weather(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert config["weather_rain"] == pytest.approx(0.35)
        assert config["weather_cloudiness"] == pytest.approx(0.2)

    def test_roundtrip_traffic(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert config["traffic_density"] == pytest.approx(0.45)
        assert config["traffic_aggressiveness"] == pytest.approx(0.1)

    def test_roundtrip_sensors(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert config["camera_blur"] == pytest.approx(0.15)
        assert config["lidar_dropout"] == pytest.approx(0.08)
        assert config["gps_bias"] == pytest.approx(0.25)

    def test_trigger_distance_from_first_actor(self, generated_osc):
        config = parse_osc2(generated_osc)
        assert config["trigger_distance"] == 18

    def test_parse_nonexistent_file(self):
        with pytest.raises(FileNotFoundError):
            parse_osc2("/nonexistent/file.osc")


# ═══════════════════════ Internal Helpers ═══════════════════════

class TestOsc2Internals:
    def test_parse_ego_block(self):
        text = """
    ego_vehicle: vehicle with:
        keep(it.name == "ego")
        keep(it.model == "vehicle.tesla.model3")
        keep(it.initial_speed == 60kph)
"""
        ego = _parse_ego(text)
        assert ego["speed"] == 60.0
        assert ego["model"] == "vehicle.tesla.model3"

    def test_parse_actors_block(self):
        text = """
    actor_1: vehicle with:
        keep(it.name == "actor_1")
        keep(it.type == "vehicle")
        keep(it.relative_position == "ahead")
        keep(it.behavior == "crossing")
        keep(it.trigger_distance == 20m)

    actor_2: vehicle with:
        keep(it.name == "actor_2")
        keep(it.type == "pedestrian")
        keep(it.relative_position == "right")
        keep(it.behavior == "jaywalking")
        keep(it.trigger_distance == 8m)
"""
        actors = _parse_actors(text)
        assert len(actors) == 2
        assert actors[0]["behavior"] == "crossing"
        assert actors[1]["type"] == "pedestrian"
        assert actors[1]["trigger_distance"] == 8
