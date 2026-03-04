"""
Batch pipeline: single natural language + param ranges → Monte Carlo sampling → multiple runs.
Runs are created immediately and executed in a background thread.
"""
import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.database import get_db
from orchestrator.app.services.batch_service import run_batch, get_batch_status

logger = logging.getLogger("driveforge.api.batch")

router = APIRouter()


class ParamRange(BaseModel):
    min: float
    max: float


class BatchRequest(BaseModel):
    natural_text: str
    map: str | None = None
    num_samples: int = 50
    param_ranges: dict[str, list[float]] | None = None
    llm_provider: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None


class BatchResponse(BaseModel):
    scene_id: int
    run_ids: list[int]
    status: str


@router.post("/", response_model=BatchResponse)
def run_batch_pipeline(payload: BatchRequest, db: Session = Depends(get_db)):
    """Batch: parse once → generate N samples → start background execution."""
    from orchestrator.app.config import settings
    
    key_preview = f"****{payload.llm_api_key[-4:]}" if payload.llm_api_key and len(payload.llm_api_key) > 4 else "(not set)"
    logger.info(f"Batch request received:")
    logger.info(f"  Text: '{payload.natural_text[:60]}{'...' if len(payload.natural_text) > 60 else ''}'")
    logger.info(f"  Samples: {payload.num_samples}, Param ranges: {list((payload.param_ranges or {}).keys())}")
    logger.info(f"  LLM config: provider={payload.llm_provider or settings.llm_provider or 'default'}, model={payload.llm_model or settings.llm_model or 'default'}, key={key_preview}")
    
    result = run_batch(
        natural_text=payload.natural_text,
        num_samples=payload.num_samples,
        param_ranges=payload.param_ranges or {},
        db=db,
        llm_provider=payload.llm_provider or settings.llm_provider,
        llm_api_key=payload.llm_api_key or settings.llm_api_key,
        llm_base_url=payload.llm_base_url or settings.llm_base_url,
        llm_model=payload.llm_model or settings.llm_model,
        map_override=payload.map,
        carla_host=settings.carla_host,
        carla_port=settings.carla_port,
        timeout_seconds=settings.runner_timeout_seconds,
    )
    
    logger.info(f"Batch result: scene_id={result['scene_id']}, runs={len(result['run_ids'])}, status={result['status']}")
    
    return BatchResponse(
        scene_id=result["scene_id"],
        run_ids=result["run_ids"],
        status=result["status"],
    )


@router.get("/status")
def batch_status():
    """Query current batch execution progress."""
    return get_batch_status()


@router.post("/retry-pending")
def retry_pending_runs(scene_id: int | None = None, db: Session = Depends(get_db)):
    """Re-execute all pending runs (optionally filtered by scene_id)."""
    from orchestrator.app.config import settings
    from orchestrator.app.services.batch_service import _execute_batch_runs
    from db.models import RunModel
    import threading

    query = db.query(RunModel).filter(RunModel.status == "pending")
    if scene_id is not None:
        query = query.filter(RunModel.scene_id == scene_id)
    pending_runs = query.all()

    if not pending_runs:
        return {"message": "No pending runs found", "count": 0}

    run_ids = [r.id for r in pending_runs]
    sid = scene_id or pending_runs[0].scene_id

    logger.info(f"Retrying {len(run_ids)} pending runs (scene_id={sid})")
    t = threading.Thread(
        target=_execute_batch_runs,
        args=(run_ids, sid, settings.carla_host, settings.carla_port, settings.runner_timeout_seconds),
        daemon=True,
        name=f"batch-retry-{sid}",
    )
    t.start()

    return {"message": f"Started executing {len(run_ids)} pending runs", "count": len(run_ids), "run_ids": run_ids}


@router.post("/retry-interrupted")
def retry_interrupted_runs(scene_id: int | None = None, db: Session = Depends(get_db)):
    """
    Reset interrupted runs (status='running') back to 'pending' and re-execute them.
    Use this when the backend crashed/restarted during execution.
    """
    from orchestrator.app.config import settings
    from orchestrator.app.services.batch_service import _execute_batch_runs
    from db.models import RunModel
    import threading

    # Find runs stuck in 'running' status
    query = db.query(RunModel).filter(RunModel.status == "running")
    if scene_id is not None:
        query = query.filter(RunModel.scene_id == scene_id)
    interrupted_runs = query.all()

    if not interrupted_runs:
        return {"message": "No interrupted (running) runs found", "count": 0}

    # Reset status to pending
    run_ids = []
    for run in interrupted_runs:
        run.status = "pending"
        run_ids.append(run.id)
    db.commit()

    sid = scene_id or interrupted_runs[0].scene_id
    logger.info(f"Reset {len(run_ids)} interrupted runs to pending, starting execution (scene_id={sid})")

    # Start background execution
    t = threading.Thread(
        target=_execute_batch_runs,
        args=(run_ids, sid, settings.carla_host, settings.carla_port, settings.runner_timeout_seconds),
        daemon=True,
        name=f"batch-retry-interrupted-{sid}",
    )
    t.start()

    return {
        "message": f"Reset {len(run_ids)} interrupted runs and started execution",
        "count": len(run_ids),
        "run_ids": run_ids,
    }


@router.post("/reset-status")
def reset_run_status(
    run_id: int | None = None,
    scene_id: int | None = None,
    from_status: str = "running",
    to_status: str = "pending",
    db: Session = Depends(get_db),
):
    """
    Reset run status without immediately executing.
    Useful for manual recovery.
    """
    from db.models import RunModel

    query = db.query(RunModel).filter(RunModel.status == from_status)
    if run_id is not None:
        query = query.filter(RunModel.id == run_id)
    if scene_id is not None:
        query = query.filter(RunModel.scene_id == scene_id)

    runs = query.all()
    if not runs:
        return {"message": f"No runs with status='{from_status}' found", "count": 0}

    run_ids = []
    for run in runs:
        run.status = to_status
        run_ids.append(run.id)
    db.commit()

    logger.info(f"Reset {len(run_ids)} runs from '{from_status}' to '{to_status}'")
    return {
        "message": f"Reset {len(run_ids)} runs from '{from_status}' to '{to_status}'",
        "count": len(run_ids),
        "run_ids": run_ids,
    }
