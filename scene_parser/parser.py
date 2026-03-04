"""
LLM Scene Parser: natural language → JSON DSL.
支持多后端：OpenAI、Qwen、Doubao、DeepSeek、智谱等（OpenAI 兼容 API）；Schema 校验与重试。
"""
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from scene_parser.schema import validate_dsl
from scene_parser.llm_backends import call_chat_completion

logger = logging.getLogger("driveforge.parser")

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MAX_RETRIES = 3


def _load_prompt(version: str) -> str:
    path = PROMPTS_DIR / f"{version}_scene_to_dsl.txt"
    if not path.exists():
        return "Output a JSON object with keys: map (string), junction (boolean), weather (object), ego (object with speed), actors (array of {type, relative_position, behavior, trigger_distance}), risk_category (string). No code, only JSON."
    return path.read_text(encoding="utf-8")


def _call_llm(
    user_message: str,
    api_key: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    prompt_version: str = "v1",
) -> dict[str, Any] | None:
    """调用配置的 LLM 后端（OpenAI/Qwen/Doubao/DeepSeek 等），返回解析后的 JSON 或 None。"""
    system_prompt = _load_prompt(prompt_version)
    return call_chat_completion(
        user_message,
        system_prompt,
        provider=provider or os.getenv("LLM_PROVIDER"),
        api_key=api_key,
        base_url=base_url or os.getenv("LLM_BASE_URL") or None,
        model=model or os.getenv("LLM_MODEL") or None,
        json_mode=True,
    )


def _extract_json(text: str) -> dict | None:
    """Extract JSON object from possible markdown or extra text."""
    text = text.strip()
    # Remove markdown code block if present
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", text)
    if m:
        text = m.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try finding first { ... }
        start = text.find("{")
        if start >= 0:
            depth = 0
            for i in range(start, len(text)):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(text[start : i + 1])
                        except json.JSONDecodeError:
                            break
    return None


def parse_natural_language(
    natural_text: str,
    api_key: str | None = None,
    prompt_version: str = "v1",
    provider: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """
    Parse natural language into Scene DSL JSON.
    支持多 LLM 后端：provider 可选 openai / qwen / doubao / deepseek / zhipu / volcengine / custom。
    Returns: { "success": bool, "dsl_json": dict | None, "error": str | None, "prompt_version": str }
    """
    logger.info(f"parse_natural_language called: text='{natural_text[:50]}...', provider={provider}, prompt_version={prompt_version}")
    
    has_any_key = (
        api_key
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("LLM_API_KEY")
        or os.getenv("DASHSCOPE_API_KEY")
        or os.getenv("DEEPSEEK_API_KEY")
        or os.getenv("DOUBAO_API_KEY")
        or os.getenv("ZHIPU_API_KEY")
    )
    
    if not has_any_key:
        logger.warning("No API key found anywhere, will return default DSL for testing")
    
    for attempt in range(MAX_RETRIES):
        logger.info(f"Attempt {attempt + 1}/{MAX_RETRIES} to parse natural language")
        
        out = _call_llm(
            natural_text,
            api_key=api_key,
            provider=provider,
            base_url=base_url,
            model=model,
            prompt_version=prompt_version,
        )
        
        if out is None:
            logger.warning(f"Attempt {attempt + 1}: LLM returned None")
            # Fallback: no API key 时返回默认 DSL 便于联调
            if not has_any_key:
                logger.info("No API key configured - returning default DSL for testing")
                default = {
                    "map": "Town05",
                    "junction": True,
                    "weather": {"rain": 0.5},
                    "ego": {"speed": 40},
                    "actors": [
                        {
                            "type": "vehicle",
                            "relative_position": "left",
                            "behavior": "sudden_right_turn",
                            "trigger_distance": 15,
                        }
                    ],
                    "risk_category": "cut_in_conflict",
                }
                return {"success": True, "dsl_json": default, "error": None, "prompt_version": prompt_version}
            if attempt == MAX_RETRIES - 1:
                error_msg = "LLM call failed after retries (check API key and LLM_PROVIDER)"
                logger.error(error_msg)
                return {
                    "success": False,
                    "dsl_json": None,
                    "error": error_msg,
                    "prompt_version": prompt_version,
                }
            continue
        
        logger.debug(f"LLM output: {out}")
        ok, err = validate_dsl(out)
        if ok:
            logger.info(f"DSL validation passed - map={out.get('map')}, actors={len(out.get('actors', []))}")
            return {"success": True, "dsl_json": out, "error": None, "prompt_version": prompt_version}
        
        logger.warning(f"Attempt {attempt + 1}: DSL validation failed: {err}")
        if attempt == MAX_RETRIES - 1:
            error_msg = f"Validation failed: {err}"
            logger.error(error_msg)
            return {"success": False, "dsl_json": None, "error": error_msg, "prompt_version": prompt_version}
    
    logger.error("Parse failed after all retries")
    return {"success": False, "dsl_json": None, "error": "Parse failed", "prompt_version": prompt_version}
