"""
Single-scene pipeline: LLM → DSL → Builder → Runner → Risk → DB.
支持自动选择天气、交通流、传感器干扰等未指定参数。
"""
import logging
import os
import random
import sys
import time
from typing import Any

logger = logging.getLogger("driveforge.pipeline")

# Add repo root so we can import scene_parser, scenario_builder, etc.
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


# CARLA 常用地图（随机选图时使用）
_DEFAULT_MAPS = ["Town01", "Town02", "Town03", "Town04", "Town05", "Town06", "Town07"]


def _auto_fill_params(dsl: dict) -> dict:
    """
    对 DSL 中缺失的地图、天气、交通流、传感器干扰等参数自动填入随机合理值。
    若 LLM 已输出某块内容则保留，仅补全缺失部分。
    """
    # 地图：未指定或为空时随机
    map_val = (dsl.get("map") or "").strip()
    if not map_val:
        dsl["map"] = random.choice(_DEFAULT_MAPS)

    # 天气：无或为空时随机
    if not dsl.get("weather") or not isinstance(dsl["weather"], dict):
        dsl["weather"] = {
            "rain": round(random.uniform(0, 0.6), 2),
            "cloudiness": round(random.uniform(0, 0.5), 2),
        }
    else:
        if "rain" not in dsl["weather"] or dsl["weather"]["rain"] is None:
            dsl["weather"]["rain"] = round(random.uniform(0, 0.6), 2)
        if "cloudiness" not in dsl["weather"] or dsl["weather"]["cloudiness"] is None:
            dsl["weather"]["cloudiness"] = round(random.uniform(0, 0.5), 2)

    # 交通流：无或为空时随机
    if not dsl.get("traffic_flow") or not isinstance(dsl["traffic_flow"], dict):
        dsl["traffic_flow"] = {
            "density": round(random.uniform(0.2, 0.6), 2),
            "aggressiveness": round(random.uniform(0, 0.35), 2),
        }
    else:
        if "density" not in dsl["traffic_flow"] or dsl["traffic_flow"]["density"] is None:
            dsl["traffic_flow"]["density"] = round(random.uniform(0.2, 0.6), 2)
        if "aggressiveness" not in dsl["traffic_flow"] or dsl["traffic_flow"]["aggressiveness"] is None:
            dsl["traffic_flow"]["aggressiveness"] = round(random.uniform(0, 0.35), 2)

    # 传感器干扰：无或为空时随机（可增加难度）
    if not dsl.get("sensor_disturbance") or not isinstance(dsl["sensor_disturbance"], dict):
        dsl["sensor_disturbance"] = {
            "camera_blur": round(random.uniform(0, 0.25), 2),
            "lidar_dropout": round(random.uniform(0, 0.2), 2),
            "gps_bias": round(random.uniform(0, 0.5), 2) if random.random() < 0.3 else 0,
        }
    else:
        if dsl["sensor_disturbance"].get("camera_blur") is None:
            dsl["sensor_disturbance"]["camera_blur"] = round(random.uniform(0, 0.25), 2)
        if dsl["sensor_disturbance"].get("lidar_dropout") is None:
            dsl["sensor_disturbance"]["lidar_dropout"] = round(random.uniform(0, 0.2), 2)
        if dsl["sensor_disturbance"].get("gps_bias") is None:
            dsl["sensor_disturbance"]["gps_bias"] = round(random.uniform(0, 0.5), 2) if random.random() < 0.3 else 0

    return dsl


def rerun_from_scene(
    scene_id: int,
    db,
    carla_host: str = "localhost",
    carla_port: int = 2000,
    timeout_seconds: int = 300,
    ad_system: str | None = None,
    ad_config: dict | None = None,
) -> dict[str, Any]:
    """
    Re-run an existing scene: skip LLM parsing, reuse stored DSL.
    generate → run → evaluate → save new run under the same scene.
    """
    import copy
    pipeline_start = time.time()

    try:
        from scenario_builder.generator import generate_scenario_file
        from carla_runner.runner import run_scenario
        from carla_runner.ad_runner import run_scenario_with_ad
        from risk_engine.risk_score import compute_risk
        from db.models import SceneModel, RunModel, MetricModel
    except ImportError as e:
        logger.exception(f"Import error: {e}")
        return {"error": f"Import error: {e}", "scene_id": scene_id, "run_id": 0, "status": "failed"}

    scene = db.query(SceneModel).filter(SceneModel.id == scene_id).first()
    if not scene:
        return {"error": f"Scene {scene_id} not found", "scene_id": scene_id, "run_id": 0, "status": "failed"}

    dsl = copy.deepcopy(scene.dsl_json) if isinstance(scene.dsl_json, dict) else {}
    dsl = _auto_fill_params(dsl)

    logger.info("=" * 60)
    logger.info(f"RERUN scene_id={scene_id}")
    logger.info(f"  map={dsl.get('map')}, actors={len(dsl.get('actors', []))}")
    logger.info("=" * 60)

    gen_path = generate_scenario_file(dsl, scene_id=scene_id, suffix="_rerun")
    if not gen_path:
        return {"error": "Scenario generation failed", "scene_id": scene_id, "run_id": 0, "status": "failed"}

    use_ad_runner = ad_system and ad_system.lower() in ("apollo", "autoware")
    run = RunModel(scene_id=scene_id, generated_scenario_path=gen_path, status="running")
    db.add(run)
    db.commit()
    db.refresh(run)
    run_id = run.id

    if use_ad_runner:
        run_result = run_scenario_with_ad(
            scenario_path=gen_path, ad_system=ad_system, ad_config=ad_config or {},
            carla_host=carla_host, carla_port=carla_port, timeout_seconds=timeout_seconds,
        )
    else:
        run_result = run_scenario(
            scenario_path=gen_path, host=carla_host, port=carla_port,
            timeout_seconds=timeout_seconds, run_id=run_id, enable_recording=True,
        )

    raw = run_result.get("metrics") or {}
    risk_out = compute_risk(
        collision=raw.get("collision", False),
        min_ttc=raw.get("min_ttc"),
        min_distance=raw.get("min_distance"),
        lane_departure=raw.get("lane_departure"),
        control_instability=raw.get("control_instability"),
    )

    run.risk_score = risk_out.get("risk_score")
    run.collision = risk_out.get("collision", False)
    run.duration = run_result.get("duration")
    run.status = "success" if run_result.get("success") else ("timeout" if run_result.get("timeout") else "failed")
    db.commit()

    metric = MetricModel(
        run_id=run_id, min_ttc=raw.get("min_ttc"), min_distance=raw.get("min_distance"),
        lane_departure=raw.get("lane_departure"), control_instability=raw.get("control_instability"),
        extra=risk_out,
    )
    db.add(metric)
    db.commit()

    elapsed = time.time() - pipeline_start
    logger.info(f"RERUN COMPLETE in {elapsed:.1f}s – run_id={run_id}, risk={run.risk_score}, collision={run.collision}")

    return {
        "scene_id": scene_id,
        "run_id": run_id,
        "status": run.status,
        "risk_score": run.risk_score,
        "collision": run.collision,
    }


def run_pipeline(
    natural_text: str,
    db,
    openai_api_key: str | None = None,
    prompt_version: str = "v1",
    carla_host: str = "localhost",
    carla_port: int = 2000,
    timeout_seconds: int = 300,
    llm_provider: str | None = None,
    llm_api_key: str | None = None,
    llm_base_url: str | None = None,
    llm_model: str | None = None,
    ad_system: str | None = None,
    ad_config: dict | None = None,
    map_override: str | None = None,
    scenario_mode: str | None = None,
) -> dict[str, Any]:
    """
    Run full pipeline: parse → build → run (sync or async) → evaluate → save.
    支持多 LLM 后端：通过 llm_provider / llm_api_key / llm_base_url / llm_model 传入。
    支持多 AD 系统：通过 ad_system / ad_config 传入 (apollo, autoware, autopilot)。
    Returns dict with scene_id, run_id, status, risk_score, collision, ad_status, or error.
    """
    pipeline_start = time.time()
    logger.info("=" * 60)
    logger.info("PIPELINE START")
    logger.info(f"  Input: '{natural_text[:80]}{'...' if len(natural_text) > 80 else ''}'")
    logger.info(f"  LLM: provider={llm_provider}, model={llm_model}, base_url={llm_base_url}")
    logger.info(f"  CARLA: host={carla_host}, port={carla_port}, timeout={timeout_seconds}s")
    logger.info(f"  AD System: {ad_system or 'autopilot'}")
    logger.info("=" * 60)
    
    try:
        from scene_parser.parser import parse_natural_language
        from scenario_builder.generator import generate_scenario_file
        from carla_runner.runner import run_scenario
        from carla_runner.ad_runner import run_scenario_with_ad
        from risk_engine.risk_score import compute_risk
    except ImportError as e:
        logger.exception(f"Import error: {e}")
        return {"error": f"Import error: {e}", "scene_id": 0, "run_id": 0, "status": "failed"}
    
    # Determine which runner to use
    use_ad_runner = ad_system and ad_system.lower() in ("apollo", "autoware")

    # Step 1: Parse natural language → DSL
    logger.info("[1/6] Parsing natural language to DSL...")
    step_start = time.time()
    api_key = llm_api_key or openai_api_key
    parse_result = parse_natural_language(
        natural_text,
        api_key=api_key,
        prompt_version=prompt_version,
        provider=llm_provider,
        base_url=llm_base_url,
        model=llm_model,
    )
    logger.info(f"[1/6] Parse completed in {time.time() - step_start:.2f}s - success={parse_result.get('success')}")
    
    if not parse_result.get("success"):
        error_msg = parse_result.get("error", "Parse failed")
        logger.error(f"[1/6] Parse FAILED: {error_msg}")
        return {
            "error": error_msg,
            "scene_id": 0,
            "run_id": 0,
            "status": "failed",
        }
    dsl = parse_result["dsl_json"]
    logger.info(f"[1/6] DSL generated: map={dsl.get('map')}, actors={len(dsl.get('actors', []))}, risk_category={dsl.get('risk_category')}")

    # 自动补全天气、交通流、传感器干扰等未指定参数
    dsl = _auto_fill_params(dsl)
    if map_override and str(map_override).strip():
        dsl["map"] = str(map_override).strip()
        logger.info(f"[1/6] Map overridden by request: map={dsl.get('map')}")
    logger.info(f"[1/6] Auto-filled params: map={dsl.get('map')}, weather.rain={dsl.get('weather', {}).get('rain')}, traffic_flow.density={dsl.get('traffic_flow', {}).get('density')}")

    # Step 2: Save scene
    logger.info("[2/6] Saving scene to database...")
    step_start = time.time()
    from db.models import SceneModel
    scene = SceneModel(natural_text=natural_text, dsl_json=dsl, prompt_version=prompt_version)
    db.add(scene)
    db.commit()
    db.refresh(scene)
    scene_id = scene.id
    logger.info(f"[2/6] Scene saved in {time.time() - step_start:.2f}s - scene_id={scene_id}")

    # Step 3: Generate scenario Python file
    logger.info("[3/6] Generating scenario file...")
    step_start = time.time()
    gen_path = generate_scenario_file(dsl, scene_id=scene_id, mode=scenario_mode)
    if not gen_path:
        logger.error("[3/6] Scenario generation FAILED")
        return {"error": "Scenario generation failed", "scene_id": scene_id, "run_id": 0, "status": "failed"}
    mode_info = f", mode={scenario_mode}" if scenario_mode else ""
    logger.info(f"[3/6] Scenario file generated in {time.time() - step_start:.2f}s - path={gen_path}{mode_info}")

    # Step 4: Create run record
    logger.info("[4/6] Creating run record...")
    step_start = time.time()
    from db.models import RunModel, MetricModel
    run = RunModel(
        scene_id=scene_id,
        generated_scenario_path=gen_path,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    run_id = run.id
    logger.info(f"[4/6] Run record created in {time.time() - step_start:.2f}s - run_id={run_id}")

    # Step 5: Execute scenario
    logger.info(f"[5/6] Executing scenario (CARLA {carla_host}:{carla_port}, AD={ad_system or 'autopilot'})...")
    step_start = time.time()
    
    if use_ad_runner:
        # Use AD system runner (Apollo/Autoware)
        logger.info(f"[5/6] Using AD Runner with {ad_system}")
        run_result = run_scenario_with_ad(
            scenario_path=gen_path,
            ad_system=ad_system,
            ad_config=ad_config or {},
            carla_host=carla_host,
            carla_port=carla_port,
            timeout_seconds=timeout_seconds,
        )
    else:
        # Use standard CARLA runner (autopilot or simulate mode)
        run_result = run_scenario(
            scenario_path=gen_path,
            host=carla_host,
            port=carla_port,
            timeout_seconds=timeout_seconds,
            run_id=run_id,
            enable_recording=True,
        )
    
    logger.info(f"[5/6] Scenario executed in {time.time() - step_start:.2f}s - success={run_result.get('success')}, timeout={run_result.get('timeout')}")
    if run_result.get("ad_status"):
        logger.info(f"[5/6] AD Status: {run_result.get('ad_status')}")
    if run_result.get("log"):
        log_preview = run_result["log"][:500] if len(run_result.get("log", "")) > 500 else run_result.get("log", "")
        logger.debug(f"[5/6] Runner log: {log_preview}")

    # Step 6: Compute risk and save metrics
    logger.info("[6/6] Computing risk and saving metrics...")
    step_start = time.time()
    raw = run_result.get("metrics") or {}
    logger.debug(f"[6/6] Raw metrics: {raw}")
    
    risk_out = compute_risk(
        collision=raw.get("collision", False),
        min_ttc=raw.get("min_ttc"),
        min_distance=raw.get("min_distance"),
        lane_departure=raw.get("lane_departure"),
        control_instability=raw.get("control_instability"),
    )
    
    run.risk_score = risk_out.get("risk_score")
    run.collision = risk_out.get("collision", False)
    run.duration = run_result.get("duration")
    run.status = "success" if run_result.get("success") else ("timeout" if run_result.get("timeout") else "failed")
    db.commit()

    metric = MetricModel(
        run_id=run_id,
        min_ttc=raw.get("min_ttc"),
        min_distance=raw.get("min_distance"),
        lane_departure=raw.get("lane_departure"),
        control_instability=raw.get("control_instability"),
        extra=risk_out,
    )
    db.add(metric)
    db.commit()
    logger.info(f"[6/6] Metrics saved in {time.time() - step_start:.2f}s - risk_score={run.risk_score}, collision={run.collision}")

    total_time = time.time() - pipeline_start
    logger.info("=" * 60)
    logger.info(f"PIPELINE COMPLETE in {total_time:.2f}s")
    logger.info(f"  scene_id={scene_id}, run_id={run_id}, status={run.status}")
    logger.info(f"  risk_score={run.risk_score}, collision={run.collision}")
    logger.info("=" * 60)

    return {
        "scene_id": scene_id,
        "run_id": run_id,
        "status": run.status,
        "risk_score": run.risk_score,
        "collision": run.collision,
        "ad_status": run_result.get("ad_status", {}),
    }
