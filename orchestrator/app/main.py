"""
FastAPI application entry. Scenario Orchestrator.
"""
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from db.database import init_db
from orchestrator.app.api import scenes, runs, pipeline, batch, config_api, ad_status, recordings
from orchestrator.app.config import settings
from orchestrator.app.logger import setup_logging, get_logger

# 初始化日志
setup_logging(level=settings.log_level if hasattr(settings, 'log_level') else "INFO")
logger = get_logger("driveforge.main")


def _recover_interrupted_runs():
    """
    On startup, detect runs stuck in 'running' status (from a previous crash)
    and reset them to 'pending' so they can be retried.
    """
    try:
        from db.database import SessionLocal
        from db.models import RunModel

        db = SessionLocal()
        try:
            interrupted = db.query(RunModel).filter(RunModel.status == "running").all()
            if interrupted:
                count = len(interrupted)
                run_ids = [r.id for r in interrupted]
                for run in interrupted:
                    run.status = "interrupted"
                db.commit()
                logger.warning(
                    f"Found {count} interrupted runs (were 'running' when server stopped): {run_ids}"
                )
                logger.info(
                    "  These runs have been marked as 'interrupted'. "
                    "Use POST /api/batch/retry-interrupted to re-execute them, "
                    "or POST /api/batch/reset-status to manually change status."
                )
            else:
                logger.info("No interrupted runs found from previous session")
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"Could not check for interrupted runs: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info("DriveForge Orchestrator STARTING")
    logger.info(f"  Database: {settings.database_url[:50]}...")
    logger.info(f"  CARLA: {settings.carla_host}:{settings.carla_port}")
    logger.info(f"  LLM Provider: {settings.llm_provider or 'openai (default)'}")
    logger.info("=" * 60)
    
    try:
        logger.info("Initializing database...")
        init_db()
        logger.info("Database initialized successfully")
        
        # Check for interrupted runs from previous session
        _recover_interrupted_runs()
    except Exception as e:
        logger.warning(f"Database init failed (will retry on first request): {e}")
    
    yield
    
    logger.info("DriveForge Orchestrator SHUTDOWN")


app = FastAPI(
    title="DriveForge Orchestrator",
    description="自然语言 → 场景 → 执行 → 评估 → 存档",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录所有 HTTP 请求"""
    request_id = str(uuid4())[:8]
    start_time = time.time()
    
    # 记录请求
    logger.info(f"[{request_id}] --> {request.method} {request.url.path}")
    if request.query_params:
        logger.debug(f"[{request_id}]     Query: {dict(request.query_params)}")
    
    # 执行请求
    try:
        response = await call_next(request)
        elapsed = (time.time() - start_time) * 1000
        
        # 记录响应
        status_emoji = "✓" if response.status_code < 400 else "✗"
        logger.info(f"[{request_id}] <-- {status_emoji} {response.status_code} ({elapsed:.1f}ms)")
        
        return response
    except Exception as e:
        elapsed = (time.time() - start_time) * 1000
        logger.error(f"[{request_id}] <-- ✗ ERROR ({elapsed:.1f}ms): {type(e).__name__}: {e}")
        raise


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(scenes.router, prefix="/api/scenes", tags=["scenes"])
app.include_router(runs.router, prefix="/api/runs", tags=["runs"])
app.include_router(pipeline.router, prefix="/api/pipeline", tags=["pipeline"])
app.include_router(batch.router, prefix="/api/batch", tags=["batch"])
app.include_router(config_api.router, prefix="/api/config", tags=["config"])
app.include_router(ad_status.router, prefix="/api/ad", tags=["ad_status"])
app.include_router(recordings.router, prefix="/api/recordings", tags=["recordings"])


@app.get("/health")
def health():
    logger.debug("Health check requested")
    return {"status": "ok"}


# 静态文件服务（前端）
_FRONTEND_DIST = Path(__file__).parent.parent.parent.parent / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIST / "assets")), name="assets")
    logger.info(f"Serving frontend from: {_FRONTEND_DIST}")


@app.get("/")
def root():
    """根路径：如果有前端则返回 index.html，否则返回 API 信息"""
    if _FRONTEND_DIST.exists():
        index_file = _FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
    return {
        "message": "DriveForge API",
        "docs": "/docs",
        "frontend": "npm run dev (开发) 或 npm run build (生产)",
        "version": "0.1.0",
    }


@app.get("/{path:path}")
def catch_all(path: str):
    """捕获所有其他路径，用于 SPA 路由"""
    # 排除 API 路径
    if path.startswith("api/") or path.startswith("docs") or path.startswith("openapi") or path == "health":
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Not found")
    
    # 返回前端 index.html
    if _FRONTEND_DIST.exists():
        index_file = _FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
    
    return {"message": "DriveForge API", "docs": "/docs"}
