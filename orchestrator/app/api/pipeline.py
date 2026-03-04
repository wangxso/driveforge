"""
Single-scene pipeline: natural language → DSL → generate → run → evaluate → store.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import SceneModel, RunModel, MetricModel, MetricCreate
from orchestrator.app.config import settings
from orchestrator.app.services.pipeline_service import run_pipeline, rerun_from_scene

logger = logging.getLogger("driveforge.api.pipeline")

router = APIRouter()


class PipelineRequest(BaseModel):
    natural_text: str
    map: str | None = None  # 可选：指定 CARLA 地图（如 Town01），不传则用 DSL/随机
    llm_provider: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None
    # AD system configuration
    ad_system: str | None = None  # "autopilot", "apollo", "autoware"
    ad_config: dict | None = None  # System-specific configuration
    # Scenario generation mode
    scenario_mode: str | None = None  # "simple" 或 "minitsc"（智能场景类型，不依赖外部目录）


class PipelineResponse(BaseModel):
    scene_id: int
    run_id: int
    status: str
    risk_score: float | None = None
    collision: bool = False


@router.post("/", response_model=PipelineResponse)
def run_single_pipeline(payload: PipelineRequest, db: Session = Depends(get_db)):
    """One-shot: natural language → scene → run → (async run + evaluate) → return ids + status. 支持前端传入 llm_provider/model/base_url 覆盖."""
    # 日志记录请求详情（隐藏敏感信息）
    key_preview = f"****{payload.llm_api_key[-4:]}" if payload.llm_api_key and len(payload.llm_api_key) > 4 else "(not set)"
    logger.info(f"Pipeline request received:")
    logger.info(f"  Text: '{payload.natural_text[:60]}{'...' if len(payload.natural_text) > 60 else ''}'")
    logger.info(f"  Map: {payload.map or '(auto)'}")
    logger.info(f"  LLM config: provider={payload.llm_provider or settings.llm_provider or 'default'}, model={payload.llm_model or settings.llm_model or 'default'}, key={key_preview}")
    
    result = run_pipeline(
        natural_text=payload.natural_text,
        db=db,
        openai_api_key=settings.openai_api_key,
        prompt_version=settings.scene_parser_prompt_version,
        carla_host=settings.carla_host,
        carla_port=settings.carla_port,
        timeout_seconds=settings.runner_timeout_seconds,
        llm_provider=payload.llm_provider or settings.llm_provider,
        llm_api_key=payload.llm_api_key or settings.llm_api_key,
        llm_base_url=payload.llm_base_url or settings.llm_base_url,
        llm_model=payload.llm_model or settings.llm_model,
        ad_system=payload.ad_system or settings.ad_system,
        ad_config=payload.ad_config,
        map_override=payload.map,
        scenario_mode=payload.scenario_mode,
    )
    
    if result.get("error"):
        logger.error(f"Pipeline failed: {result['error']}")
        raise HTTPException(status_code=500, detail=result["error"])
    
    logger.info(f"Pipeline success: scene_id={result['scene_id']}, run_id={result['run_id']}, status={result['status']}")
    return PipelineResponse(
        scene_id=result["scene_id"],
        run_id=result["run_id"],
        status=result["status"],
        risk_score=result.get("risk_score"),
        collision=result.get("collision", False),
    )


class RerunRequest(BaseModel):
    scene_id: int
    ad_system: str | None = None
    ad_config: dict | None = None


@router.post("/rerun", response_model=PipelineResponse)
def rerun_scene(payload: RerunRequest, db: Session = Depends(get_db)):
    """Re-run an existing scene: skip LLM, reuse stored DSL → generate → run → evaluate."""
    logger.info(f"Rerun request: scene_id={payload.scene_id}")

    result = rerun_from_scene(
        scene_id=payload.scene_id,
        db=db,
        carla_host=settings.carla_host,
        carla_port=settings.carla_port,
        timeout_seconds=settings.runner_timeout_seconds,
        ad_system=payload.ad_system or settings.ad_system,
        ad_config=payload.ad_config,
    )

    if result.get("error"):
        logger.error(f"Rerun failed: {result['error']}")
        raise HTTPException(status_code=500, detail=result["error"])

    return PipelineResponse(
        scene_id=result["scene_id"],
        run_id=result["run_id"],
        status=result["status"],
        risk_score=result.get("risk_score"),
        collision=result.get("collision", False),
    )
