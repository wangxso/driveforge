"""
Batch pipeline: one natural language + param ranges → Monte Carlo samples → multiple runs.
Includes background executor that actually runs each sample through CARLA + risk evaluation.
"""
import copy
import logging
import os
import random
import sys
import threading
import time
from typing import Any

logger = logging.getLogger("driveforge.batch")

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# ---------------------------------------------------------------------------
# Background executor: picks up pending runs and drives them through CARLA
# ---------------------------------------------------------------------------

_batch_lock = threading.Lock()
_running_batch: dict[str, Any] = {}          # current batch status exposed to API


def get_batch_status() -> dict:
    """Return snapshot of currently running batch (if any)."""
    with _batch_lock:
        return dict(_running_batch)


def _execute_single_run(
    run_id: int,
    carla_host: str,
    carla_port: int,
    timeout_seconds: int,
) -> None:
    """Execute one pending run: CARLA runner → risk engine → update DB."""
    from db.database import SessionLocal
    from db.models import RunModel, MetricModel
    from carla_runner.runner import run_scenario
    from risk_engine.risk_score import compute_risk

    db = SessionLocal()
    try:
        run = db.query(RunModel).filter(RunModel.id == run_id).first()
        if not run or run.status != "pending":
            return

        run.status = "running"
        db.commit()
        logger.info(f"  [run {run_id}] STARTED – scenario={os.path.basename(run.generated_scenario_path)}")

        run_result = run_scenario(
            scenario_path=run.generated_scenario_path,
            host=carla_host,
            port=carla_port,
            timeout_seconds=timeout_seconds,
            run_id=run_id,
            enable_recording=True,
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
        run.status = (
            "success" if run_result.get("success")
            else ("timeout" if run_result.get("timeout") else "failed")
        )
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

        logger.info(
            f"  [run {run_id}] DONE – status={run.status}, "
            f"risk={run.risk_score}, collision={run.collision}, "
            f"duration={run.duration}s"
        )
    except Exception as exc:
        logger.exception(f"  [run {run_id}] EXCEPTION: {exc}")
        try:
            run = db.query(RunModel).filter(RunModel.id == run_id).first()
            if run:
                run.status = "failed"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def _execute_batch_runs(
    run_ids: list[int],
    scene_id: int,
    carla_host: str,
    carla_port: int,
    timeout_seconds: int,
) -> None:
    """Background thread: sequentially execute all runs in a batch."""
    total = len(run_ids)
    logger.info(f"[BATCH EXECUTOR] Starting {total} runs for scene_id={scene_id}")

    with _batch_lock:
        _running_batch.update({
            "scene_id": scene_id,
            "total": total,
            "completed": 0,
            "failed": 0,
            "current_run_id": None,
            "status": "running",
        })

    completed = 0
    failed = 0
    batch_start = time.time()

    for idx, run_id in enumerate(run_ids):
        with _batch_lock:
            _running_batch["current_run_id"] = run_id
            _running_batch["completed"] = completed

        logger.info(f"[BATCH EXECUTOR] === Run {idx + 1}/{total} (run_id={run_id}) ===")
        try:
            _execute_single_run(run_id, carla_host, carla_port, timeout_seconds)
            completed += 1
        except Exception as exc:
            logger.exception(f"[BATCH EXECUTOR] run {run_id} failed: {exc}")
            failed += 1

    elapsed = time.time() - batch_start
    logger.info("=" * 60)
    logger.info(f"[BATCH EXECUTOR] ALL DONE in {elapsed:.1f}s")
    logger.info(f"  scene_id={scene_id}, completed={completed}, failed={failed}")
    logger.info("=" * 60)

    with _batch_lock:
        _running_batch.update({
            "completed": completed,
            "failed": failed,
            "current_run_id": None,
            "status": "done",
            "elapsed": round(elapsed, 1),
        })


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_batch(
    natural_text: str,
    num_samples: int = 50,
    param_ranges: dict[str, list[float]] | None = None,
    db=None,
    llm_provider: str | None = None,
    llm_api_key: str | None = None,
    llm_base_url: str | None = None,
    llm_model: str | None = None,
    map_override: str | None = None,
    carla_host: str = "localhost",
    carla_port: int = 2000,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    """
    Get base DSL from LLM once, then sample param_ranges num_samples times;
    for each sample create a scene variant and launch background execution.
    Returns scene_id (base scene), run_ids, status.
    """
    batch_start = time.time()
    param_ranges = param_ranges or {}
    
    logger.info("=" * 60)
    logger.info("BATCH START")
    logger.info(f"  Input: '{natural_text[:60]}{'...' if len(natural_text) > 60 else ''}'")
    logger.info(f"  Samples: {num_samples}, Param ranges: {list(param_ranges.keys())}")
    logger.info(f"  LLM: provider={llm_provider}, model={llm_model}")
    logger.info("=" * 60)
    
    try:
        from scene_parser.parser import parse_natural_language
        from scenario_builder.generator import generate_scenario_file
        from db.models import SceneModel, RunModel
    except ImportError as e:
        logger.exception(f"Import error: {e}")
        return {"scene_id": 0, "run_ids": [], "status": f"Import error: {e}"}

    # Step 1: Parse once to get base DSL
    logger.info("[1/4] Parsing natural language to base DSL...")
    step_start = time.time()
    parse_result = parse_natural_language(
        natural_text,
        prompt_version="v1",
        api_key=llm_api_key,
        provider=llm_provider,
        base_url=llm_base_url,
        model=llm_model,
    )
    logger.info(f"[1/4] Parse completed in {time.time() - step_start:.2f}s - success={parse_result.get('success')}")
    
    if not parse_result.get("success"):
        error_msg = parse_result.get("error", "Parse failed")
        logger.error(f"[1/4] Parse FAILED: {error_msg}")
        return {"scene_id": 0, "run_ids": [], "status": error_msg}
    base_dsl = copy.deepcopy(parse_result["dsl_json"])
    from orchestrator.app.services.pipeline_service import _auto_fill_params
    base_dsl = _auto_fill_params(base_dsl)
    if map_override and str(map_override).strip():
        base_dsl["map"] = str(map_override).strip()
        logger.info(f"[1/4] Map overridden by request: map={base_dsl.get('map')}")
    logger.info(f"[1/4] Base DSL: map={base_dsl.get('map')}, actors={len(base_dsl.get('actors', []))}, auto params applied")

    # Step 2: Save base scene
    logger.info("[2/4] Saving base scene to database...")
    step_start = time.time()
    scene = SceneModel(natural_text=natural_text, dsl_json=base_dsl, prompt_version="v1")
    db.add(scene)
    db.commit()
    db.refresh(scene)
    scene_id = scene.id
    logger.info(f"[2/4] Base scene saved in {time.time() - step_start:.2f}s - scene_id={scene_id}")

    # Step 3: Generate samples
    logger.info(f"[3/4] Generating {num_samples} scenario samples...")
    step_start = time.time()
    run_ids = []
    failed_samples = 0
    
    for i in range(num_samples):
        dsl = copy.deepcopy(base_dsl)
        
        for key, range_list in param_ranges.items():
            if len(range_list) >= 2:
                val = random.uniform(float(range_list[0]), float(range_list[1]))
                
                if key == "speed" and "ego" in dsl:
                    dsl["ego"] = dsl.get("ego") or {}
                    dsl["ego"]["speed"] = val
                elif key == "rain":
                    dsl["weather"] = dsl.get("weather") or {}
                    dsl["weather"]["rain"] = round(val, 2)
                elif key == "trigger_distance" and dsl.get("actors"):
                    for a in dsl["actors"]:
                        if "trigger_distance" in a:
                            a["trigger_distance"] = int(val)
                            break
                else:
                    dsl[key] = val

        gen_path = generate_scenario_file(dsl, scene_id=scene_id, suffix=f"_sample{i}")
        if not gen_path:
            failed_samples += 1
            logger.warning(f"  Sample {i}: scenario generation failed")
            continue
        
        run = RunModel(
            scene_id=scene_id,
            seed=i,
            generated_scenario_path=gen_path,
            status="pending",
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        run_ids.append(run.id)
        
        if (i + 1) % 10 == 0 or i == num_samples - 1:
            logger.info(f"  Progress: {i + 1}/{num_samples} samples created")

    gen_time = time.time() - step_start
    total_time = time.time() - batch_start
    
    logger.info(f"[3/4] Generation done in {gen_time:.2f}s ({gen_time/max(num_samples,1)*1000:.1f}ms per sample)")

    # Step 4: Launch background executor thread
    logger.info(f"[4/4] Launching background executor for {len(run_ids)} runs...")
    executor_thread = threading.Thread(
        target=_execute_batch_runs,
        args=(run_ids, scene_id, carla_host, carla_port, timeout_seconds),
        daemon=True,
        name=f"batch-exec-{scene_id}",
    )
    executor_thread.start()

    logger.info("=" * 60)
    logger.info(f"BATCH QUEUED in {total_time:.2f}s")
    logger.info(f"  scene_id={scene_id}, runs={len(run_ids)}/{num_samples}, failed_gen={failed_samples}")
    logger.info(f"  Background executor thread started – runs will execute sequentially")
    logger.info("=" * 60)

    return {"scene_id": scene_id, "run_ids": run_ids, "status": "running"}
