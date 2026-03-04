"""
配置 API：返回可用 LLM 后端列表与当前配置（不包含 API Key），供前端展示与选择。
"""
from fastapi import APIRouter

from orchestrator.app.config import settings

router = APIRouter()

# 后端展示名（与 scene_parser/llm_backends.BACKENDS 一致）
PROVIDER_NAMES = {
    "openai": "OpenAI",
    "qwen": "通义千问 (Qwen)",
    "doubao": "豆包 (Doubao)",
    "volcengine": "火山引擎",
    "deepseek": "DeepSeek",
    "zhipu": "智谱 (GLM)",
    "custom": "自定义",
}


def _get_providers():
    try:
        from scene_parser.llm_backends import BACKENDS
        return [
            {
                "id": pid,
                "name": PROVIDER_NAMES.get(pid, pid),
                "default_model": BACKENDS[pid][1] if BACKENDS[pid][1] else "",
            }
            for pid in BACKENDS
        ]
    except Exception:
        return [
            {"id": "openai", "name": "OpenAI", "default_model": "gpt-4o-mini"},
            {"id": "deepseek", "name": "DeepSeek", "default_model": "deepseek-chat"},
            {"id": "qwen", "name": "通义千问", "default_model": "qwen-turbo"},
        ]


def _get_scenario_modes():
    """Get available scenario generation modes."""
    modes = [
        {"id": "simple", "name": "简单模式", "description": "使用 Jinja2 模板生成基础 OSC2"},
    ]
    # 智能场景类型模式（自包含，不依赖外部目录）
    try:
        from scenario_builder.minitsc_adapter import list_available_templates
        templates = list_available_templates()
        modes.append({
            "id": "minitsc",
            "name": "智能场景类型",
            "description": f"根据描述自动选择场景类型并补全参数 ({len(templates)} 种类型)",
            "templates": templates,
        })
    except ImportError:
        pass
    return modes


@router.get("/")
def get_config():
    """
    返回前端可用的配置项（不含密钥）。
    - providers: 可选 LLM 后端列表
    - current: 当前服务端默认（来自环境变量）
    - carla: CARLA 连接信息
    - scenario_modes: 可用的场景生成模式
    """
    import os
    return {
        "providers": _get_providers(),
        "current": {
            "llm_provider": settings.llm_provider or "openai",
            "llm_model": settings.llm_model or "",
            "llm_base_url": settings.llm_base_url or "",
        },
        "carla": {
            "host": settings.carla_host,
            "port": settings.carla_port,
        },
        "runner_timeout_seconds": settings.runner_timeout_seconds,
        "scenario_modes": _get_scenario_modes(),
        "current_scenario_mode": os.getenv("DRIVEFORGE_SCENARIO_MODE", "simple"),
    }


@router.get("/minitsc-templates")
def get_minitsc_templates():
    """List available scenario types (for rich/minitsc mode)."""
    try:
        from scenario_builder.minitsc_adapter import list_available_templates
        return {"templates": list_available_templates()}
    except ImportError:
        return {"error": "Scenario selector not available", "templates": []}
