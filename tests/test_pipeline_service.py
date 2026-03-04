"""Tests for pipeline_service: _auto_fill_params and map_override logic."""
import pytest
from orchestrator.app.services.pipeline_service import _auto_fill_params


class TestAutoFillParams:
    def test_fills_missing_map(self):
        dsl = {"ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert result["map"] in [f"Town0{i}" for i in range(1, 8)]

    def test_keeps_existing_map(self):
        dsl = {"map": "Town03", "ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert result["map"] == "Town03"

    def test_fills_weather_when_missing(self):
        dsl = {"ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert "weather" in result
        assert 0 <= result["weather"]["rain"] <= 0.6
        assert 0 <= result["weather"]["cloudiness"] <= 0.5

    def test_keeps_existing_weather(self):
        dsl = {"ego": {}, "actors": [], "weather": {"rain": 0.9, "cloudiness": 0.1}}
        result = _auto_fill_params(dsl)
        assert result["weather"]["rain"] == 0.9
        assert result["weather"]["cloudiness"] == 0.1

    def test_fills_partial_weather(self):
        dsl = {"ego": {}, "actors": [], "weather": {"rain": 0.5}}
        result = _auto_fill_params(dsl)
        assert result["weather"]["rain"] == 0.5
        assert "cloudiness" in result["weather"]

    def test_fills_traffic_flow(self):
        dsl = {"ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert "traffic_flow" in result
        assert 0.2 <= result["traffic_flow"]["density"] <= 0.6

    def test_fills_sensor_disturbance(self):
        dsl = {"ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert "sensor_disturbance" in result
        assert result["sensor_disturbance"]["camera_blur"] is not None

    def test_empty_map_string(self):
        dsl = {"map": "", "ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert result["map"] != ""

    def test_whitespace_map(self):
        dsl = {"map": "  ", "ego": {}, "actors": []}
        result = _auto_fill_params(dsl)
        assert result["map"].strip() != ""

    def test_idempotent(self):
        """Running twice should not change already-filled values."""
        dsl = {"ego": {}, "actors": []}
        first = _auto_fill_params(dsl)
        map1 = first["map"]
        rain1 = first["weather"]["rain"]
        second = _auto_fill_params(first)
        assert second["map"] == map1
        assert second["weather"]["rain"] == rain1
