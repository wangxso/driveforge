"""
Scenes CRUD API. 场景库：分类、导出、导入。
"""
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import distinct

from db.database import get_db
from db.models import SceneModel, SceneCreate, SceneRead, SceneUpdate, RunModel, MetricModel

logger = logging.getLogger("driveforge.api.scenes")

router = APIRouter()

# 导出格式版本
EXPORT_VERSION = 1


@router.post("/", response_model=SceneRead)
def create_scene(payload: SceneCreate, db: Session = Depends(get_db)):
    scene = SceneModel(
        natural_text=payload.natural_text,
        dsl_json=payload.dsl_json,
        prompt_version=payload.prompt_version,
        category=payload.category,
        tags=payload.tags,
    )
    db.add(scene)
    db.commit()
    db.refresh(scene)
    return scene


@router.get("/", response_model=list[SceneRead])
def list_scenes(
    skip: int = 0,
    limit: int = 50,
    category: str | None = Query(None, description="按分类筛选"),
    db: Session = Depends(get_db),
):
    q = db.query(SceneModel).order_by(SceneModel.id.desc())
    if category:
        q = q.filter(SceneModel.category == category)
    scenes = q.offset(skip).limit(limit).all()
    return [SceneRead.model_validate(s) for s in scenes]


@router.get("/categories/list", response_model=list)
def list_categories(db: Session = Depends(get_db)):
    """返回所有已使用的场景分类（用于下拉筛选）。"""
    rows = db.query(distinct(SceneModel.category)).filter(SceneModel.category.isnot(None), SceneModel.category != "").all()
    return [r[0] for r in rows if r[0]]


@router.post("/import", response_model=dict)
def import_scenes(body: dict, db: Session = Depends(get_db)):
    """
    从 JSON 导入场景。支持两种格式：
    - { "scene": { natural_text, dsl_json, ... } } 单条
    - { "scenes": [ { natural_text, dsl_json, ... }, ... ] } 多条
    导入后生成新 ID，不保留原 id。
    """
    created = []
    if "scene" in body:
        items = [body["scene"]]
    elif "scenes" in body:
        items = body["scenes"]
    else:
        raise HTTPException(status_code=400, detail="需要 scene 或 scenes 字段")
    for item in items:
        if not isinstance(item, dict) or "natural_text" not in item or "dsl_json" not in item:
            continue
        scene = SceneModel(
            natural_text=item["natural_text"],
            dsl_json=item["dsl_json"],
            prompt_version=item.get("prompt_version"),
            category=item.get("category"),
            tags=item.get("tags"),
        )
        db.add(scene)
        db.commit()
        db.refresh(scene)
        created.append(SceneRead.model_validate(scene))
    return {"imported": len(created), "scenes": [c.model_dump() for c in created]}


@router.get("/{scene_id}", response_model=SceneRead)
def get_scene(scene_id: int, db: Session = Depends(get_db)):
    scene = db.query(SceneModel).filter(SceneModel.id == scene_id).first()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return scene


@router.patch("/{scene_id}", response_model=SceneRead)
def update_scene(scene_id: int, payload: SceneUpdate, db: Session = Depends(get_db)):
    scene = db.query(SceneModel).filter(SceneModel.id == scene_id).first()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    if payload.category is not None:
        scene.category = payload.category
    if payload.tags is not None:
        scene.tags = payload.tags
    db.commit()
    db.refresh(scene)
    return scene


@router.get("/{scene_id}/export")
def export_scene(scene_id: int, db: Session = Depends(get_db)):
    """导出单个场景为 JSON，便于备份或迁移。"""
    scene = db.query(SceneModel).filter(SceneModel.id == scene_id).first()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    data = {
        "version": EXPORT_VERSION,
        "scene": {
            "natural_text": scene.natural_text,
            "dsl_json": scene.dsl_json,
            "prompt_version": scene.prompt_version,
            "category": scene.category,
            "tags": scene.tags,
        },
    }
    return JSONResponse(content=data, media_type="application/json")


@router.delete("/{scene_id}")
def delete_scene(scene_id: int, db: Session = Depends(get_db)):
    """
    删除场景及其关联的所有运行记录和指标。
    """
    scene = db.query(SceneModel).filter(SceneModel.id == scene_id).first()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    
    # 获取关联的运行记录
    runs = db.query(RunModel).filter(RunModel.scene_id == scene_id).all()
    run_ids = [r.id for r in runs]
    
    # 删除关联的指标
    if run_ids:
        deleted_metrics = db.query(MetricModel).filter(MetricModel.run_id.in_(run_ids)).delete(synchronize_session=False)
        logger.info(f"Deleted {deleted_metrics} metrics for scene {scene_id}")
    
    # 删除运行记录
    deleted_runs = db.query(RunModel).filter(RunModel.scene_id == scene_id).delete(synchronize_session=False)
    logger.info(f"Deleted {deleted_runs} runs for scene {scene_id}")
    
    # 删除场景
    db.delete(scene)
    db.commit()
    
    logger.info(f"Scene {scene_id} deleted successfully")
    return {
        "message": f"Scene {scene_id} deleted",
        "deleted_runs": deleted_runs,
        "deleted_metrics": deleted_metrics if run_ids else 0,
    }


@router.delete("/")
def delete_all_scenes(confirm: bool = False, db: Session = Depends(get_db)):
    """
    删除所有场景、运行记录和指标。需要 confirm=true 参数确认。
    """
    if not confirm:
        raise HTTPException(
            status_code=400, 
            detail="请添加 ?confirm=true 参数确认删除所有数据"
        )
    
    # 删除所有指标
    deleted_metrics = db.query(MetricModel).delete(synchronize_session=False)
    
    # 删除所有运行记录
    deleted_runs = db.query(RunModel).delete(synchronize_session=False)
    
    # 删除所有场景
    deleted_scenes = db.query(SceneModel).delete(synchronize_session=False)
    
    db.commit()
    
    logger.warning(f"All data deleted: {deleted_scenes} scenes, {deleted_runs} runs, {deleted_metrics} metrics")
    return {
        "message": "All data deleted",
        "deleted_scenes": deleted_scenes,
        "deleted_runs": deleted_runs,
        "deleted_metrics": deleted_metrics,
    }
