"""
Risk assessment engine – V2: industry-aligned scoring.

评分体系 (0-100, 越高越安全):
- 碰撞判定为灾难性事件，分数直接限制到 0-15
- TTC 阈值参考 Euro NCAP FCW / ISO 22839
- 最小距离参考 RSS (Responsibility-Sensitive Safety) 安全距离模型
- 车道偏离基于标准车道宽度 3.5 m
- TTC 与距离存在强相关，使用合并策略避免双重计数

风险等级:
  80-100  低风险 (low)
  50-80   中风险 (medium)
  20-50   较高风险 (high)
  0-20    极高风险 / 碰撞 (critical)
"""
import logging
import math
from typing import Any, Optional

logger = logging.getLogger("driveforge.risk")

# ---------------------------------------------------------------------------
# Risk level thresholds
# ---------------------------------------------------------------------------
SCORE_LOW_RISK = 80
SCORE_MEDIUM_RISK = 50
SCORE_HIGH_RISK = 20

# ---------------------------------------------------------------------------
# Deduction budgets (non-collision scenario, total 70 points max)
# ---------------------------------------------------------------------------
PROXIMITY_MAX_DEDUCT = 35   # TTC + 距离合并后的近距扣分
LANE_MAX_DEDUCT = 20        # 车道偏离扣分
CONTROL_MAX_DEDUCT = 15     # 控制稳定性扣分


# ========================== 单因素 → 风险度映射 ============================

def _ttc_risk(min_ttc: Optional[float]) -> float:
    """
    TTC → risk ∈ [0, 1].
    基于 Euro NCAP FCW 分级阈值:
      ≤ 0.5s  临界 (1.0)
      0.5-1.5s  高危 (0.6 – 1.0)
      1.5-3.0s  警戒 (0.2 – 0.6)
      3.0-5.0s  注意 (0.02 – 0.2)
      > 5.0s   安全 (≈0)
    """
    if min_ttc is None or min_ttc >= 999:
        return 0.0
    if min_ttc <= 0:
        return 1.0
    if min_ttc <= 0.5:
        return 1.0
    if min_ttc <= 1.5:
        return 0.6 + 0.4 * (1.5 - min_ttc) / 1.0
    if min_ttc <= 3.0:
        return 0.2 + 0.4 * (3.0 - min_ttc) / 1.5
    if min_ttc <= 5.0:
        return 0.02 + 0.18 * (5.0 - min_ttc) / 2.0
    return max(0.0, 0.02 * math.exp(-(min_ttc - 5.0) / 3.0))


def _distance_risk(min_distance: Optional[float]) -> float:
    """
    最小距离 → risk ∈ [0, 1].
    RSS 安全距离启发 (简化版):
      < 1 m   临界 (1.0)
      1-3 m   高危 (0.5 – 1.0)
      3-8 m   中度 (0.1 – 0.5)
      8-15 m  轻微 (0.0 – 0.1)
      ≥ 15 m  安全 (0)
    """
    if min_distance is None or min_distance >= 100:
        return 0.0
    if min_distance < 1:
        return 1.0
    if min_distance < 3:
        return 0.5 + 0.5 * (3.0 - min_distance) / 2.0
    if min_distance < 8:
        return 0.1 + 0.4 * (8.0 - min_distance) / 5.0
    if min_distance < 15:
        return 0.1 * (15.0 - min_distance) / 7.0
    return 0.0


def _lane_risk(lane_departure: Optional[float]) -> float:
    """
    车道偏离 → risk ∈ [0, 1].
    标准车道宽 3.5 m，中心到边缘约 1.75 m:
      > 1.75 m 越线 (0.8 – 1.0)
      1.0-1.75 m 逼近边缘 (0.3 – 0.8)
      0.5-1.0 m 轻微偏移 (0.05 – 0.3)
      ≤ 0.5 m  正常循迹 (≈0)
    """
    if lane_departure is None or lane_departure <= 0:
        return 0.0
    if lane_departure > 1.75:
        return min(1.0, 0.8 + 0.2 * (lane_departure - 1.75))
    if lane_departure > 1.0:
        return 0.3 + 0.5 * (lane_departure - 1.0) / 0.75
    if lane_departure > 0.5:
        return 0.05 + 0.25 * (lane_departure - 0.5) / 0.5
    return 0.0


def _control_risk(control_instability: Optional[float]) -> float:
    """
    控制稳定性 → risk ∈ [0, 1].
    输入已归一化到 [0, 1]；用 S 形拉伸使低值更平缓:
      > 0.7  高不稳定 (0.7 – 1.0)
      0.3-0.7 中度 (0.15 – 0.7)
      < 0.3  正常 (0 – 0.15)
    """
    if control_instability is None or control_instability <= 0:
        return 0.0
    c = min(control_instability, 1.0)
    # 使用幂函数让低值区域更平缓
    return c ** 0.8


# ========================== 综合评分 ======================================

def compute_risk(
    collision: bool = False,
    min_ttc: Optional[float] = None,
    min_distance: Optional[float] = None,
    lane_departure: Optional[float] = None,
    control_instability: Optional[float] = None,
    weights: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """
    计算安全评分 (0-100)。

    评分规则:
    - 碰撞: 分数直接限制在 0-15（灾难性事件）
    - 非碰撞: 基于近距风险、车道纪律、控制质量三维度扣分
      * 近距风险 = TTC 与距离的合并值 (避免双重计数)
      * 每个维度有独立扣分上限

    Returns:
        dict with risk_score (0-100), risk_level, risk_level_cn,
        collision, min_ttc, min_distance, lane_departure,
        control_instability, components (说明).
    """
    logger.debug(
        f"compute_risk: collision={collision}, min_ttc={min_ttc}, "
        f"min_distance={min_distance}, lane_departure={lane_departure}, "
        f"control_instability={control_instability}"
    )

    # --- 计算各子风险度 ---
    ttc_r = _ttc_risk(min_ttc)
    dist_r = _distance_risk(min_distance)
    lane_r = _lane_risk(lane_departure)
    ctrl_r = _control_risk(control_instability)

    components = []

    if collision:
        # ===== 碰撞模式 =====
        # 碰撞是灾难性事件，分数上限 15 分
        # 其余因素越差，越趋近 0
        other_severity = 0.4 * ttc_r + 0.3 * dist_r + 0.2 * lane_r + 0.1 * ctrl_r
        score = round(15.0 * (1.0 - other_severity), 1)
        score = max(0.0, score)
        components.append(f"碰撞: 分数上限15")
        if ttc_r > 0:
            components.append(f"TTC({min_ttc:.2f}s→{ttc_r:.2f})")
        if dist_r > 0:
            components.append(f"距离({min_distance:.2f}m→{dist_r:.2f})")
    else:
        # ===== 非碰撞模式 =====
        # TTC 与距离存在强相关，合并策略:
        #   取较大风险为主 (70%)，较小的为辅 (30%)
        primary = max(ttc_r, dist_r)
        secondary = min(ttc_r, dist_r)
        proximity_combined = primary * 0.7 + secondary * 0.3

        proximity_deduct = proximity_combined * PROXIMITY_MAX_DEDUCT
        lane_deduct = lane_r * LANE_MAX_DEDUCT
        ctrl_deduct = ctrl_r * CONTROL_MAX_DEDUCT

        score = 100.0 - proximity_deduct - lane_deduct - ctrl_deduct
        score = round(max(0.0, min(100.0, score)), 1)

        if proximity_deduct > 0.5:
            components.append(
                f"近距风险(TTC={ttc_r:.2f},距离={dist_r:.2f}→合并{proximity_combined:.2f}): -{proximity_deduct:.1f}"
            )
        if lane_deduct > 0.5:
            components.append(f"车道偏离({lane_departure:.2f}m→{lane_r:.2f}): -{lane_deduct:.1f}")
        if ctrl_deduct > 0.5:
            components.append(f"控制不稳({control_instability:.2f}→{ctrl_r:.2f}): -{ctrl_deduct:.1f}")

    # --- 风险等级 ---
    if score >= SCORE_LOW_RISK:
        risk_level, risk_level_cn = "low", "低风险"
    elif score >= SCORE_MEDIUM_RISK:
        risk_level, risk_level_cn = "medium", "中风险"
    elif score >= SCORE_HIGH_RISK:
        risk_level, risk_level_cn = "high", "较高风险"
    else:
        risk_level, risk_level_cn = "critical", "极高风险"

    logger.info(
        f"Risk computed: {', '.join(components) if components else '全部良好'} "
        f"=> 评分={score:.1f}分 ({risk_level_cn})"
    )

    return {
        "collision": collision,
        "min_ttc": min_ttc,
        "min_distance": min_distance,
        "lane_departure": lane_departure,
        "control_instability": control_instability,
        "risk_score": score,
        "risk_level": risk_level,
        "risk_level_cn": risk_level_cn,
        "components": components,
    }
