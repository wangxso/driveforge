"""Tests for risk_engine: compute_risk, compute_ttc, aggregate_min_ttc, parse_metrics_from_log."""
import math
import pytest

from risk_engine.risk_score import (
    compute_risk,
    _ttc_risk,
    _distance_risk,
    _lane_risk,
    _control_risk,
    SCORE_LOW_RISK,
    SCORE_MEDIUM_RISK,
    SCORE_HIGH_RISK,
)
from risk_engine.metrics import compute_ttc, aggregate_min_ttc, parse_metrics_from_log


# ═══════════════════════ _ttc_risk ═══════════════════════

class TestTtcRisk:
    def test_none_returns_zero(self):
        assert _ttc_risk(None) == 0.0

    def test_inf_returns_zero(self):
        assert _ttc_risk(999) == 0.0

    def test_critical_below_half_second(self):
        assert _ttc_risk(0.3) == 1.0
        assert _ttc_risk(0.0) == 1.0
        assert _ttc_risk(-1) == 1.0

    def test_high_danger_zone(self):
        r = _ttc_risk(1.0)
        assert 0.6 <= r <= 1.0

    def test_warning_zone(self):
        r = _ttc_risk(2.0)
        assert 0.2 <= r <= 0.6

    def test_caution_zone(self):
        r = _ttc_risk(4.0)
        assert 0.02 <= r <= 0.2

    def test_safe_zone(self):
        r = _ttc_risk(10.0)
        assert r < 0.05

    def test_monotone_decreasing(self):
        values = [0.1, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0]
        risks = [_ttc_risk(v) for v in values]
        for i in range(len(risks) - 1):
            assert risks[i] >= risks[i + 1], f"Not monotone at {values[i]}->{values[i+1]}"


# ═══════════════════════ _distance_risk ═══════════════════════

class TestDistanceRisk:
    def test_none_returns_zero(self):
        assert _distance_risk(None) == 0.0

    def test_very_far_returns_zero(self):
        assert _distance_risk(100) == 0.0
        assert _distance_risk(20) == 0.0

    def test_critical_under_1m(self):
        assert _distance_risk(0.5) == 1.0

    def test_high_zone(self):
        r = _distance_risk(2.0)
        assert 0.5 <= r <= 1.0

    def test_moderate_zone(self):
        r = _distance_risk(5.0)
        assert 0.1 <= r <= 0.5

    def test_low_zone(self):
        r = _distance_risk(12.0)
        assert 0.0 < r <= 0.1

    def test_monotone_decreasing(self):
        values = [0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 20.0]
        risks = [_distance_risk(v) for v in values]
        for i in range(len(risks) - 1):
            assert risks[i] >= risks[i + 1]


# ═══════════════════════ _lane_risk ═══════════════════════

class TestLaneRisk:
    def test_zero_or_none(self):
        assert _lane_risk(None) == 0.0
        assert _lane_risk(0.0) == 0.0
        assert _lane_risk(-1) == 0.0

    def test_normal_tracking(self):
        assert _lane_risk(0.3) == 0.0

    def test_mild_drift(self):
        r = _lane_risk(0.8)
        assert 0.05 <= r <= 0.3

    def test_near_edge(self):
        r = _lane_risk(1.5)
        assert 0.3 <= r <= 0.8

    def test_leaving_lane(self):
        r = _lane_risk(2.0)
        assert r >= 0.8


# ═══════════════════════ _control_risk ═══════════════════════

class TestControlRisk:
    def test_none_returns_zero(self):
        assert _control_risk(None) == 0.0
        assert _control_risk(0.0) == 0.0

    def test_clamp_at_one(self):
        assert _control_risk(1.5) <= 1.0

    def test_positive_for_nonzero(self):
        assert _control_risk(0.1) > 0.0
        assert _control_risk(0.5) > 0.0


# ═══════════════════════ compute_risk ═══════════════════════

class TestComputeRisk:
    def test_perfect_scenario(self):
        result = compute_risk(collision=False, min_ttc=999, min_distance=100)
        assert result["risk_score"] == 100.0
        assert result["risk_level"] == "low"

    def test_collision_caps_at_15(self):
        result = compute_risk(collision=True, min_ttc=5.0, min_distance=10.0)
        assert result["risk_score"] <= 15.0
        assert result["risk_level"] == "critical"

    def test_collision_with_terrible_metrics_near_zero(self):
        result = compute_risk(
            collision=True, min_ttc=0.1, min_distance=0.3,
            lane_departure=2.0, control_instability=0.9,
        )
        assert result["risk_score"] < 5.0

    def test_low_ttc_reduces_score(self):
        safe = compute_risk(collision=False, min_ttc=20.0, min_distance=50.0)
        dangerous = compute_risk(collision=False, min_ttc=1.0, min_distance=50.0)
        assert dangerous["risk_score"] < safe["risk_score"]

    def test_low_distance_reduces_score(self):
        far = compute_risk(collision=False, min_ttc=20.0, min_distance=30.0)
        close = compute_risk(collision=False, min_ttc=20.0, min_distance=2.0)
        assert close["risk_score"] < far["risk_score"]

    def test_lane_departure_reduces_score(self):
        clean = compute_risk(collision=False, lane_departure=0.0)
        drifted = compute_risk(collision=False, lane_departure=1.8)
        assert drifted["risk_score"] < clean["risk_score"]

    def test_score_in_range(self):
        for collision in [True, False]:
            for ttc in [None, 0.1, 1.0, 5.0, 999.0]:
                for dist in [None, 0.5, 3.0, 20.0]:
                    r = compute_risk(collision=collision, min_ttc=ttc, min_distance=dist)
                    assert 0.0 <= r["risk_score"] <= 100.0

    def test_risk_levels_match_thresholds(self):
        r = compute_risk(collision=False, min_ttc=999, min_distance=100)
        assert r["risk_score"] >= SCORE_LOW_RISK
        assert r["risk_level"] == "low"

    def test_result_keys(self):
        r = compute_risk()
        for key in ["collision", "min_ttc", "risk_score", "risk_level", "risk_level_cn", "components"]:
            assert key in r

    def test_ttc_distance_no_double_count(self):
        """TTC and distance are correlated; score should not drop below ~30 from proximity alone."""
        result = compute_risk(collision=False, min_ttc=0.3, min_distance=0.5)
        assert result["risk_score"] >= 25.0, "Proximity alone shouldn't drop below ~25"


# ═══════════════════════ compute_ttc ═══════════════════════

class TestComputeTtc:
    def test_closing(self):
        ttc = compute_ttc(distance=30, v_ego=20, v_actor=10)
        assert ttc == pytest.approx(3.0)

    def test_not_closing(self):
        assert compute_ttc(distance=30, v_ego=10, v_actor=20) is None

    def test_same_speed(self):
        assert compute_ttc(distance=30, v_ego=10, v_actor=10) is None

    def test_zero_distance(self):
        assert compute_ttc(distance=0, v_ego=10, v_actor=5) is None


# ═══════════════════════ aggregate_min_ttc ═══════════════════════

class TestAggregateMinTtc:
    def test_basic(self):
        assert aggregate_min_ttc([3.0, 1.5, 5.0]) == 1.5

    def test_empty(self):
        assert aggregate_min_ttc([]) is None

    def test_with_none(self):
        assert aggregate_min_ttc([None, 2.0, None, 1.0]) == 1.0

    def test_all_none(self):
        assert aggregate_min_ttc([None, None]) is None

    def test_negative_filtered(self):
        assert aggregate_min_ttc([-1, 0, 3.0]) == 3.0


# ═══════════════════════ parse_metrics_from_log ═══════════════════════

class TestParseMetricsFromLog:
    def test_with_valid_json(self):
        log = 'some output\nDRIVEFORGE_METRICS: {"collision": true, "min_ttc": 1.2}\nmore output'
        m = parse_metrics_from_log(log)
        assert m["collision"] is True
        assert m["min_ttc"] == 1.2

    def test_no_metrics_line(self):
        m = parse_metrics_from_log("no metrics here")
        assert m["collision"] is False
        assert m["min_ttc"] is None

    def test_empty_log(self):
        m = parse_metrics_from_log("")
        assert m["collision"] is False

    def test_malformed_json(self):
        log = "DRIVEFORGE_METRICS: {bad json}"
        m = parse_metrics_from_log(log)
        assert m["collision"] is False
