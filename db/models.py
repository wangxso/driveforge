"""
SQLAlchemy / Pydantic models for DriveForge.
PostgreSQL: scenes, runs, metrics.
"""
from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field
from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


# --- SQLAlchemy ORM ---


class SceneModel(Base):
    __tablename__ = "scenes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    natural_text = Column(Text, nullable=False)
    dsl_json = Column(JSON, nullable=False)  # JSONB in PostgreSQL
    prompt_version = Column(String(32), nullable=True)
    category = Column(String(64), nullable=True)   # 场景库分类，如 "cut_in", "intersection"
    tags = Column(JSON, nullable=True)             # 标签列表 ["雨天", "城市"]
    created_at = Column(DateTime, default=datetime.utcnow)

    runs = relationship("RunModel", back_populates="scene")


class RunModel(Base):
    __tablename__ = "runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scene_id = Column(Integer, ForeignKey("scenes.id"), nullable=False)
    seed = Column(Integer, nullable=True)
    risk_score = Column(Float, nullable=True)
    collision = Column(Boolean, default=False)
    duration = Column(Float, nullable=True)  # seconds
    status = Column(String(32), nullable=False)  # pending, running, success, failed, timeout
    generated_scenario_path = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    scene = relationship("SceneModel", back_populates="runs")
    metrics = relationship("MetricModel", back_populates="run", uselist=False)


class MetricModel(Base):
    __tablename__ = "metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, ForeignKey("runs.id"), nullable=False)
    min_ttc = Column(Float, nullable=True)
    min_distance = Column(Float, nullable=True)
    lane_departure = Column(Float, nullable=True)
    control_instability = Column(Float, nullable=True)
    extra = Column(JSON, nullable=True)  # key-value for extension
    created_at = Column(DateTime, default=datetime.utcnow)

    run = relationship("RunModel", back_populates="metrics")


# --- Pydantic schemas (API / services) ---


class SceneCreate(BaseModel):
    natural_text: str
    dsl_json: dict
    prompt_version: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None


class SceneUpdate(BaseModel):
    category: Optional[str] = None
    tags: Optional[List[str]] = None


class SceneRead(BaseModel):
    id: int
    natural_text: str
    dsl_json: dict
    prompt_version: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RunCreate(BaseModel):
    scene_id: int
    seed: Optional[int] = None
    generated_scenario_path: Optional[str] = None


class RunUpdate(BaseModel):
    risk_score: Optional[float] = None
    collision: Optional[bool] = None
    duration: Optional[float] = None
    status: Optional[str] = None


class RunRead(BaseModel):
    id: int
    scene_id: int
    seed: Optional[int] = None
    risk_score: Optional[float] = None
    collision: bool = False
    duration: Optional[float] = None
    status: str
    generated_scenario_path: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RunReadWithMetrics(BaseModel):
    id: int
    scene_id: int
    seed: Optional[int] = None
    risk_score: Optional[float] = None
    collision: bool = False
    duration: Optional[float] = None
    status: str
    generated_scenario_path: Optional[str] = None
    created_at: datetime
    # Metrics fields
    min_ttc: Optional[float] = None
    min_distance: Optional[float] = None
    lane_departure: Optional[float] = None
    control_instability: Optional[float] = None

    class Config:
        from_attributes = True


class MetricCreate(BaseModel):
    run_id: int
    min_ttc: Optional[float] = None
    min_distance: Optional[float] = None
    lane_departure: Optional[float] = None
    control_instability: Optional[float] = None
    extra: Optional[dict] = None


class MetricRead(BaseModel):
    id: int
    run_id: int
    min_ttc: Optional[float] = None
    min_distance: Optional[float] = None
    lane_departure: Optional[float] = None
    control_instability: Optional[float] = None
    extra: Optional[dict] = None
    created_at: datetime

    class Config:
        from_attributes = True
