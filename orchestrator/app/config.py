"""
Orchestrator configuration.
"""
import os
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://driveforge:driveforge@localhost:5432/driveforge",
    )
    # 多 LLM 后端：openai / qwen / doubao / deepseek / zhipu / volcengine / custom
    llm_provider: Optional[str] = os.getenv("LLM_PROVIDER", "openai")
    llm_api_key: Optional[str] = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    llm_base_url: Optional[str] = os.getenv("LLM_BASE_URL")
    llm_model: Optional[str] = os.getenv("LLM_MODEL")
    # 兼容旧变量
    openai_api_key: Optional[str] = os.getenv("OPENAI_API_KEY")
    carla_host: str = os.getenv("CARLA_HOST", "localhost")
    carla_port: int = int(os.getenv("CARLA_PORT", "2000"))
    # CARLA 模式：real (真实连接) / simulate (模拟，默认)
    carla_mode: str = os.getenv("CARLA_MODE", "simulate")
    scene_parser_prompt_version: str = os.getenv("SCENE_PARSER_PROMPT_VERSION", "v1")
    runner_timeout_seconds: int = int(os.getenv("RUNNER_TIMEOUT_SECONDS", "300"))
    runner_pool_size: int = int(os.getenv("RUNNER_POOL_SIZE", "2"))
    # 日志级别：DEBUG / INFO / WARNING / ERROR
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    
    # AD 系统配置：autopilot / apollo / autoware
    ad_system: str = os.getenv("AD_SYSTEM", "autopilot")
    # Apollo 配置（支持远程 Apollo）
    apollo_root: Optional[str] = os.getenv("APOLLO_ROOT", "/apollo")
    apollo_dreamview_host: str = os.getenv("APOLLO_DREAMVIEW_HOST", "localhost")
    apollo_dreamview_port: int = int(os.getenv("APOLLO_DREAMVIEW_PORT", "8888"))
    apollo_cyber_master_ip: Optional[str] = os.getenv("APOLLO_CYBER_MASTER_IP", "localhost")
    # Autoware 配置
    autoware_root: Optional[str] = os.getenv("AUTOWARE_ROOT", "/autoware")
    autoware_ros_domain_id: int = int(os.getenv("ROS_DOMAIN_ID", "0"))

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
