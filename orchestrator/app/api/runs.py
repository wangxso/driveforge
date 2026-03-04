"""
Runs CRUD API.
"""
import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from db.database import get_db
from db.models import RunModel, RunCreate, RunRead, RunReadWithMetrics, RunUpdate, MetricModel, MetricRead

logger = logging.getLogger("driveforge.api.runs")

router = APIRouter()


def _run_to_dict_with_metrics(run: RunModel) -> dict:
    """Convert run model to dict with metrics included."""
    data = {
        "id": run.id,
        "scene_id": run.scene_id,
        "seed": run.seed,
        "risk_score": run.risk_score,
        "collision": run.collision,
        "duration": run.duration,
        "status": run.status,
        "generated_scenario_path": run.generated_scenario_path,
        "created_at": run.created_at,
        "min_ttc": None,
        "min_distance": None,
        "lane_departure": None,
        "control_instability": None,
    }
    if run.metrics:
        data["min_ttc"] = run.metrics.min_ttc
        data["min_distance"] = run.metrics.min_distance
        data["lane_departure"] = run.metrics.lane_departure
        data["control_instability"] = run.metrics.control_instability
    return data


@router.post("/", response_model=RunRead)
def create_run(payload: RunCreate, db: Session = Depends(get_db)):
    run = RunModel(
        scene_id=payload.scene_id,
        seed=payload.seed,
        generated_scenario_path=payload.generated_scenario_path,
        status="pending",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


@router.get("/{run_id}", response_model=RunReadWithMetrics)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.query(RunModel).options(joinedload(RunModel.metrics)).filter(RunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return _run_to_dict_with_metrics(run)


@router.patch("/{run_id}", response_model=RunRead)
def update_run(run_id: int, payload: RunUpdate, db: Session = Depends(get_db)):
    run = db.query(RunModel).filter(RunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if payload.risk_score is not None:
        run.risk_score = payload.risk_score
    if payload.collision is not None:
        run.collision = payload.collision
    if payload.duration is not None:
        run.duration = payload.duration
    if payload.status is not None:
        run.status = payload.status
    db.commit()
    db.refresh(run)
    return run


@router.get("/{run_id}/metrics", response_model=MetricRead | None)
def get_run_metrics(run_id: int, db: Session = Depends(get_db)):
    m = db.query(MetricModel).filter(MetricModel.run_id == run_id).first()
    return m


@router.get("/", response_model=list[RunReadWithMetrics])
def list_runs(scene_id: int | None = None, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    q = db.query(RunModel).options(joinedload(RunModel.metrics)).order_by(RunModel.id.desc())
    if scene_id is not None:
        q = q.filter(RunModel.scene_id == scene_id)
    runs = q.offset(skip).limit(limit).all()
    return [_run_to_dict_with_metrics(r) for r in runs]


@router.delete("/{run_id}")
def delete_run(run_id: int, db: Session = Depends(get_db)):
    """
    删除单个运行记录及其关联的指标。
    """
    run = db.query(RunModel).filter(RunModel.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    # 删除关联的指标
    deleted_metrics = db.query(MetricModel).filter(MetricModel.run_id == run_id).delete(synchronize_session=False)
    logger.info(f"Deleted {deleted_metrics} metrics for run {run_id}")
    
    # 删除运行记录
    db.delete(run)
    db.commit()
    
    logger.info(f"Run {run_id} deleted successfully")
    return {
        "message": f"Run {run_id} deleted",
        "deleted_metrics": deleted_metrics,
    }


@router.delete("/")
def delete_all_runs(scene_id: int | None = None, confirm: bool = False, db: Session = Depends(get_db)):
    """
    删除运行记录。可选按 scene_id 过滤，或删除全部（需 confirm=true）。
    """
    if scene_id is None and not confirm:
        raise HTTPException(
            status_code=400,
            detail="删除全部运行记录需要 ?confirm=true 参数，或指定 ?scene_id=X 删除特定场景的记录"
        )
    
    # 构建查询
    if scene_id is not None:
        run_query = db.query(RunModel).filter(RunModel.scene_id == scene_id)
        run_ids = [r.id for r in run_query.all()]
    else:
        run_ids = [r.id for r in db.query(RunModel.id).all()]
    
    # 删除关联的指标
    deleted_metrics = 0
    if run_ids:
        deleted_metrics = db.query(MetricModel).filter(MetricModel.run_id.in_(run_ids)).delete(synchronize_session=False)
    
    # 删除运行记录
    if scene_id is not None:
        deleted_runs = db.query(RunModel).filter(RunModel.scene_id == scene_id).delete(synchronize_session=False)
    else:
        deleted_runs = db.query(RunModel).delete(synchronize_session=False)
    
    db.commit()
    
    if scene_id is not None:
        logger.info(f"Deleted {deleted_runs} runs for scene {scene_id}")
    else:
        logger.warning(f"All runs deleted: {deleted_runs} runs, {deleted_metrics} metrics")
    
    return {
        "message": f"Deleted {deleted_runs} runs",
        "deleted_runs": deleted_runs,
        "deleted_metrics": deleted_metrics,
    }
