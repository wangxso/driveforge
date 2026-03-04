"""Tests for carla_runner: simulate mode and config loading."""
import os
import pytest
from pathlib import Path
from unittest.mock import patch

from scenario_builder.generator import generate_scenario_file
from scenario_builder.osc2_parser import parse_osc2


# ═══════════════════════ _load_scenario_config ═══════════════════════

class TestLoadScenarioConfig:
    @pytest.fixture
    def osc_file(self, tmp_path):
        dsl = {
            "map": "Town02",
            "risk_category": "test_scenario",
            "ego": {"speed": 50},
            "actors": [{"type": "vehicle", "relative_position": "ahead", "behavior": "driving", "trigger_distance": 15}],
            "weather": {"rain": 0.2, "cloudiness": 0.1},
            "traffic_flow": {"density": 0.3, "aggressiveness": 0.0},
            "sensor_disturbance": {"camera_blur": 0, "lidar_dropout": 0, "gps_bias": 0},
        }
        path = generate_scenario_file(dsl, scene_id=1000)
        yield path
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass

    def test_load_osc(self, osc_file):
        from carla_runner.runner import _load_scenario_config
        config = _load_scenario_config(osc_file)
        assert config["map"] == "Town02"
        assert config["ego_speed"] == pytest.approx(50)

    def test_load_legacy_py(self, tmp_path):
        """Legacy .py files with get_config() should still work."""
        py_file = tmp_path / "test_scenario.py"
        py_file.write_text('''
def get_config():
    return {"map": "Town04", "ego_speed": 60}
''')
        from carla_runner.runner import _load_scenario_config
        config = _load_scenario_config(str(py_file))
        assert config["map"] == "Town04"
        assert config["ego_speed"] == 60

    def test_load_nonexistent(self):
        from carla_runner.runner import _load_scenario_config
        config = _load_scenario_config("/nonexistent/file.osc")
        assert config == {}


# ═══════════════════════ run_scenario (simulate mode) ═══════════════════════

class TestRunScenarioSimulate:
    @pytest.fixture
    def osc_file(self):
        dsl = {
            "map": "Town05",
            "risk_category": "sim_test",
            "ego": {"speed": 40},
            "actors": [{"type": "vehicle", "relative_position": "ahead", "behavior": "driving", "trigger_distance": 15}],
            "weather": {"rain": 0.0, "cloudiness": 0.0},
            "traffic_flow": {"density": 0.3, "aggressiveness": 0.0},
            "sensor_disturbance": {"camera_blur": 0, "lidar_dropout": 0, "gps_bias": 0},
        }
        path = generate_scenario_file(dsl, scene_id=2000)
        yield path
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass

    @patch.dict(os.environ, {"CARLA_MODE": "simulate"})
    def test_simulate_returns_success(self, osc_file):
        from carla_runner.runner import run_scenario
        result = run_scenario(osc_file, timeout_seconds=10)
        assert result["success"] is True
        assert result["timeout"] is False
        assert "metrics" in result

    @patch.dict(os.environ, {"CARLA_MODE": "simulate"})
    def test_simulate_has_metrics(self, osc_file):
        from carla_runner.runner import run_scenario
        result = run_scenario(osc_file, timeout_seconds=10)
        m = result["metrics"]
        for key in ["collision", "min_ttc", "min_distance", "lane_departure", "control_instability"]:
            assert key in m

    @patch.dict(os.environ, {"CARLA_MODE": "simulate"})
    def test_simulate_metrics_in_range(self, osc_file):
        from carla_runner.runner import run_scenario
        result = run_scenario(osc_file, timeout_seconds=10)
        m = result["metrics"]
        assert isinstance(m["collision"], bool)
        assert m["min_ttc"] >= 0
        assert m["min_distance"] >= 0
        assert 0 <= m["lane_departure"] <= 5
        assert 0 <= m["control_instability"] <= 1

    def test_nonexistent_file(self):
        from carla_runner.runner import run_scenario
        result = run_scenario("/nonexistent/scenario.osc")
        assert result["success"] is False

    @patch.dict(os.environ, {"CARLA_MODE": "simulate"})
    def test_has_duration(self, osc_file):
        from carla_runner.runner import run_scenario
        result = run_scenario(osc_file, timeout_seconds=10)
        assert result["duration"] > 0
