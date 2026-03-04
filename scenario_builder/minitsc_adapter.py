"""
场景类型选择器：根据 DSL 智能选择场景类型并补全参数，不依赖任何外部 miniTSC 代码或目录。

本模块完全自包含于 DriveForge，仅提供：
1. 场景类型索引（关键词、描述）
2. 根据 DSL 选择最匹配的场景类型
3. 按类型补全/修正 DSL（如缺省 relative_position、speed 等）
4. 调用本项目的 Jinja2 模板生成 OSC2（不读取 miniTSC 文件夹）
"""
import copy
import logging
import random
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("driveforge.scenario_selector")


@dataclass
class ScenarioTemplate:
    """场景类型元数据，仅用于匹配与补全，不依赖外部文件。"""
    name: str
    category: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)
    keywords: list[str] = field(default_factory=list)


# 场景类型索引（纯数据，无外部依赖）
SCENARIO_INDEX: list[ScenarioTemplate] = [
    ScenarioTemplate(
        name="vehicle_cut_in",
        category="cut_in",
        description="车辆从相邻车道切入",
        parameters={
            "cut_in_side": ["left", "right"],
            "cut_in_speed_range": (20, 120),
            "time_gap_range": (0.5, 3.0),
        },
        keywords=["cut_in", "merge", "lane_change", "插入", "变道", "加塞"],
    ),
    ScenarioTemplate(
        name="vehicle_cut_out",
        category="cut_out",
        description="前车切出暴露障碍",
        parameters={"speed_range": (30, 100)},
        keywords=["cut_out", "reveal", "obstacle", "突然", "躲避"],
    ),
    ScenarioTemplate(
        name="lead_vehicle",
        category="lead_vehicle",
        description="前车减速/刹车",
        parameters={
            "lead_speed_start": (20, 100),
            "lead_speed_end": (0, 80),
            "time_gap": (1, 5),
        },
        keywords=["lead", "front", "brake", "slow", "stop", "前车", "刹车", "减速"],
    ),
    ScenarioTemplate(
        name="following_vehicle",
        category="following_vehicle",
        description="后车跟车/追尾风险",
        parameters={"speed_range": (30, 120), "time_gap": (0.5, 3)},
        keywords=["following", "tailgate", "rear", "后车", "跟车", "追尾"],
    ),
    ScenarioTemplate(
        name="oncoming_vehicle",
        category="oncoming",
        description="对向来车",
        parameters={
            "oncoming_speed": (30, 80),
            "dist_at_start": (30, 100),
        },
        keywords=["oncoming", "opposite", "对向", "迎面", "双向"],
    ),
    ScenarioTemplate(
        name="junction",
        category="junction",
        description="路口穿越（无冲突车）",
        parameters={"ego_speed": (20, 50)},
        keywords=["junction", "intersection", "路口", "交叉口"],
    ),
    ScenarioTemplate(
        name="junction_conflict",
        category="junction_conflict",
        description="路口与车辆冲突（如左转对向直行）",
        parameters={
            "ego_speed": (20, 50),
            "npc_speed": (20, 50),
        },
        keywords=["junction", "conflict", "turn", "left_turn", "right_turn", "路口", "左转", "右转", "冲突"],
    ),
    ScenarioTemplate(
        name="junction_traffic_light",
        category="junction_traffic_light",
        description="信号灯路口",
        parameters={"ego_speed": (20, 50)},
        keywords=["traffic_light", "signal", "红绿灯", "信号灯"],
    ),
    ScenarioTemplate(
        name="crossing_vru",
        category="vru",
        description="行人/自行车横穿",
        parameters={"vru_speed": (1, 6), "crossing_side": ["left", "right"]},
        keywords=["pedestrian", "cyclist", "vru", "crossing", "行人", "自行车", "横穿"],
    ),
    ScenarioTemplate(
        name="stationary_object",
        category="stationary",
        description="静止障碍物",
        parameters={"distance": (30, 100), "lateral_offset": (-1, 1)},
        keywords=["stationary", "obstacle", "parked", "stopped", "静止", "障碍物", "停止"],
    ),
    ScenarioTemplate(
        name="roundabout",
        category="roundabout",
        description="环岛",
        parameters={"ego_speed": (15, 40)},
        keywords=["roundabout", "circle", "环岛", "转盘"],
    ),
    ScenarioTemplate(
        name="ego_merge",
        category="merge",
        description="匝道/汇入",
        parameters={"merge_speed": (60, 100), "gap": (2, 6)},
        keywords=["merge", "highway", "ramp", "匝道", "汇入", "高速"],
    ),
    ScenarioTemplate(
        name="free_drive",
        category="free_drive",
        description="自由行驶（基线）",
        parameters={"ego_speed": (20, 120)},
        keywords=["free", "drive", "normal", "自由", "正常"],
    ),
]


def select_scenario_template(dsl: dict) -> ScenarioTemplate | None:
    """
    根据 DSL 内容选择最匹配的场景类型。
    仅使用 DSL 与 SCENARIO_INDEX 的关键词和启发式，无外部依赖。
    """
    risk_category = (dsl.get("risk_category") or "").lower().replace("_", " ").replace("-", " ")
    natural_text = (dsl.get("natural_text") or "").lower()
    ego_route = (dsl.get("ego", {}).get("route") or "").lower()
    actors = dsl.get("actors", [])
    is_junction = dsl.get("junction", False)

    scores: list[tuple[ScenarioTemplate, int]] = []

    for template in SCENARIO_INDEX:
        score = 0
        for kw in template.keywords:
            if kw in risk_category:
                score += 10
            if kw in natural_text:
                score += 5

        if template.category == "junction_conflict" and is_junction:
            score += 8
            if ego_route in ("turn_left", "turn_right"):
                score += 5

        if template.category == "oncoming":
            for actor in actors:
                if actor.get("relative_position") == "oncoming":
                    score += 15

        if template.category == "cut_in":
            for actor in actors:
                behavior = (actor.get("behavior") or "").lower()
                pos = (actor.get("relative_position") or "").lower()
                if "cut_in" in behavior or pos in ("left", "right", "adjacent_left", "adjacent_right"):
                    score += 12

        if template.category == "lead_vehicle":
            for actor in actors:
                behavior = (actor.get("behavior") or "").lower()
                pos = (actor.get("relative_position") or "").lower()
                if pos == "ahead" or "brake" in behavior or "slow" in behavior:
                    score += 10

        if template.category == "vru":
            for actor in actors:
                atype = (actor.get("type") or "").lower()
                if atype in ("pedestrian", "walker", "cyclist", "bicycle"):
                    score += 15

        if template.category == "stationary":
            for actor in actors:
                behavior = (actor.get("behavior") or "").lower()
                if behavior in ("stopped", "parked", "stationary"):
                    score += 12

        scores.append((template, score))

    scores.sort(key=lambda x: x[1], reverse=True)

    if scores and scores[0][1] > 0:
        chosen = scores[0][0]
        logger.info(f"Selected scenario type: {chosen.name} (score={scores[0][1]})")
        return chosen

    for t in SCENARIO_INDEX:
        if t.category == "free_drive":
            logger.info(f"Fallback to scenario type: {t.name}")
            return t

    return None


def _sample(param_def: Any) -> Any:
    if isinstance(param_def, list):
        return random.choice(param_def)
    if isinstance(param_def, tuple) and len(param_def) == 2:
        low, high = param_def
        if isinstance(low, int) and isinstance(high, int):
            return random.randint(low, high)
        return round(random.uniform(low, high), 2)
    return param_def


def enrich_dsl_for_template(dsl: dict, template: ScenarioTemplate) -> dict:
    """
    根据所选场景类型补全 DSL 缺省（如 actors 的 speed、trigger_distance、relative_position）。
    不修改原有字段，返回新 dict。
    """
    enriched = copy.deepcopy(dsl)
    ego = enriched.setdefault("ego", {})
    if "speed" not in ego and "ego_speed" in str(template.parameters):
        ego["speed"] = _sample(template.parameters.get("ego_speed", (30, 80)))
    elif "speed" not in ego:
        ego["speed"] = 40

    actors = enriched.get("actors", [])
    for i, actor in enumerate(actors):
        if actor.get("speed") is None:
            if template.category == "oncoming":
                actor["speed"] = _sample(template.parameters.get("oncoming_speed", (40, 70)))
            elif template.category == "lead_vehicle":
                actor["speed"] = _sample(template.parameters.get("lead_speed_start", (30, 80)))
            elif template.category == "cut_in":
                actor["speed"] = _sample(template.parameters.get("cut_in_speed_range", (50, 100)))
            else:
                actor["speed"] = 40
        if actor.get("trigger_distance") is None:
            actor["trigger_distance"] = 20
        if template.category == "junction_conflict" and actor.get("relative_position") == "oncoming":
            if "route" not in ego:
                ego["route"] = "turn_left"

    enriched["_selected_scenario_type"] = template.name
    return enriched


def generate_minitsc_scenario(dsl: dict, scene_id: int | None = None) -> str | None:
    """
    根据 DSL 选择场景类型、补全参数，并用本项目自带的 Jinja2 模板生成 OSC2。
    不读取、不依赖 miniTSC 目录；生成的文件与「简单模式」格式一致，由本项目的 runner 与 parser 使用。
    返回生成后的 .osc 文件路径，失败返回 None。
    """
    template = select_scenario_template(dsl)
    if not template:
        logger.warning("No scenario type matched, using DSL as-is")
        enriched = copy.deepcopy(dsl)
    else:
        enriched = enrich_dsl_for_template(dsl, template)

    # 使用本项目 generator 的简单模式生成（只依赖 scenario_builder/templates/scenario.osc.j2）
    try:
        from scenario_builder.generator import generate_scenario_file
        path = generate_scenario_file(enriched, scene_id=scene_id, suffix="_rich", mode="simple")
        if path:
            type_name = template.name if template else "unknown"
            logger.info(f"Generated scenario (rich type={type_name}): {path}")
        return path
    except Exception as e:
        logger.exception(f"Scenario generation failed: {e}")
        return None


def list_available_templates() -> list[dict]:
    """列出所有场景类型（名称、类别、描述、关键词），供配置/前端展示。"""
    return [
        {
            "name": t.name,
            "category": t.category,
            "description": t.description,
            "keywords": t.keywords,
        }
        for t in SCENARIO_INDEX
    ]
