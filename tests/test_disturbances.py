"""Tests for disturbances: traffic_flow and sensor_attack."""
import pytest
from unittest.mock import MagicMock

from disturbances.traffic_flow import (
    density_to_vehicle_count,
    aggressiveness_to_tm_params,
    apply_traffic_flow,
    DENSITY_MIN,
    DENSITY_MAX,
)
from disturbances.sensor_attack import (
    apply_camera_blur,
    apply_lidar_dropout,
    apply_gps_bias,
    apply_sensor_disturbance,
)


# ═══════════════════════ density_to_vehicle_count ═══════════════════════

class TestDensityToVehicleCount:
    def test_zero_density(self):
        assert density_to_vehicle_count(0.0) == DENSITY_MIN

    def test_full_density(self):
        assert density_to_vehicle_count(1.0) == DENSITY_MAX

    def test_half_density(self):
        expected = int(DENSITY_MIN + (DENSITY_MAX - DENSITY_MIN) * 0.5)
        assert density_to_vehicle_count(0.5) == expected

    def test_clamps_above_one(self):
        assert density_to_vehicle_count(2.0) == DENSITY_MAX

    def test_clamps_below_zero(self):
        assert density_to_vehicle_count(-0.5) == DENSITY_MIN

    def test_returns_int(self):
        assert isinstance(density_to_vehicle_count(0.33), int)


# ═══════════════════════ aggressiveness_to_tm_params ═══════════════════════

class TestAggressivenessToTmParams:
    def test_calm(self):
        params = aggressiveness_to_tm_params(0.0)
        assert params["distance_to_leading_vehicle"] == pytest.approx(2.5)
        assert params["percentage_speed_difference"] == pytest.approx(0.0)

    def test_aggressive(self):
        params = aggressiveness_to_tm_params(1.0)
        assert params["distance_to_leading_vehicle"] == pytest.approx(1.0)
        assert params["percentage_speed_difference"] == pytest.approx(40.0)

    def test_mid(self):
        params = aggressiveness_to_tm_params(0.5)
        assert 1.0 < params["distance_to_leading_vehicle"] < 2.5
        assert 0.0 < params["percentage_speed_difference"] < 40.0

    def test_clamp_above(self):
        p = aggressiveness_to_tm_params(5.0)
        assert p["distance_to_leading_vehicle"] == pytest.approx(1.0)

    def test_clamp_below(self):
        p = aggressiveness_to_tm_params(-1.0)
        assert p["distance_to_leading_vehicle"] == pytest.approx(2.5)


# ═══════════════════════ apply_traffic_flow ═══════════════════════

class TestApplyTrafficFlow:
    def test_sets_tm_params(self):
        tm = MagicMock()
        dsl = {"density": 0.5, "aggressiveness": 0.3}
        n = apply_traffic_flow(tm, dsl, seed=42)
        tm.set_random_device_seed.assert_called_once_with(42)
        tm.set_global_distance_to_leading_vehicle.assert_called_once()
        tm.global_percentage_speed_difference.assert_called_once()
        assert DENSITY_MIN <= n <= DENSITY_MAX

    def test_defaults_when_empty(self):
        tm = MagicMock()
        n = apply_traffic_flow(tm, {})
        assert n == density_to_vehicle_count(0.3)

    def test_no_seed(self):
        tm = MagicMock()
        apply_traffic_flow(tm, {"density": 0.5}, seed=None)
        tm.set_random_device_seed.assert_not_called()


# ═══════════════════════ sensor_attack ═══════════════════════

class TestSensorAttack:
    def test_camera_blur_calls_set_attribute(self):
        cam = MagicMock()
        apply_camera_blur(cam, 0.5)
        cam.set_attribute.assert_called_once()

    def test_camera_blur_clamps(self):
        cam = MagicMock()
        apply_camera_blur(cam, 1.5)
        args = cam.set_attribute.call_args[0]
        assert float(args[1]) <= 1.0

    def test_camera_blur_none_camera(self):
        apply_camera_blur(None, 0.5)  # should not raise

    def test_lidar_dropout_calls(self):
        lidar = MagicMock()
        apply_lidar_dropout(lidar, 0.3)
        lidar.set_attribute.assert_called_once()

    def test_gps_bias_zero_skips(self):
        gps = MagicMock()
        apply_gps_bias(gps, 0)
        gps.set_attribute.assert_not_called()

    def test_gps_bias_nonzero(self):
        gps = MagicMock()
        apply_gps_bias(gps, 0.5)
        gps.set_attribute.assert_called_once()


class TestApplySensorDisturbance:
    def test_all_sensors(self):
        cam, lidar, gps = MagicMock(), MagicMock(), MagicMock()
        dsl = {"camera_blur": 0.3, "lidar_dropout": 0.2, "gps_bias": 0.5}
        apply_sensor_disturbance(dsl, camera=cam, lidar=lidar, gps=gps)
        cam.set_attribute.assert_called_once()
        lidar.set_attribute.assert_called_once()
        gps.set_attribute.assert_called_once()

    def test_empty_dsl(self):
        apply_sensor_disturbance({})  # no error

    def test_none_dsl(self):
        apply_sensor_disturbance(None)  # no error
