"""
多 LLM 后端：Qwen、Doubao、DeepSeek、OpenAI 等，统一走 OpenAI 兼容 API。
"""
import logging
import os
import time
from typing import Any

logger = logging.getLogger("driveforge.llm_backends")

# provider -> (default_base_url, default_model, env_var_for_api_key)
BACKENDS = {
    "openai": (
        None,  # 使用 openai 默认
        "gpt-4o-mini",
        "OPENAI_API_KEY",
    ),
    "qwen": (
        "https://dashscope.aliyuncs.com/compatible-mode/v1",  # 阿里云百炼 OpenAI 兼容
        "qwen-turbo",
        "DASHSCOPE_API_KEY",
    ),
    "doubao": (
        "https://ark.cn-beijing.volces.com/api/v3",  # 字节豆包 OpenAI 兼容（需替换为实际 endpoint）
        "doubao-pro-32k",
        "DOUBAO_API_KEY",
    ),
    "volcengine": (
        "https://open.volcengineapi.com/v1",
        "doubao-pro-32k",
        "VOLC_ACCESS_KEY",  # 或 VOLC_API_KEY，视控制台而定
    ),
    "deepseek": (
        "https://api.deepseek.com/v1",
        "deepseek-chat",
        "DEEPSEEK_API_KEY",
    ),
    "zhipu": (
        "https://open.bigmodel.cn/api/paas/v4",
        "glm-4-flash",
        "ZHIPU_API_KEY",
    ),
    "custom": (
        None,  # 由 LLM_BASE_URL 提供
        None,  # 由 LLM_MODEL 提供
        "LLM_API_KEY",
    ),
}


def get_llm_client(
    provider: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
):
    """
    返回 OpenAI 兼容的 client（openai 库），用于 chat.completions.create。
    provider 可为: openai, qwen, doubao, volcengine, deepseek, zhipu, custom
    """
    provider = (provider or os.getenv("LLM_PROVIDER", "openai")).strip().lower()
    base_url = base_url or os.getenv("LLM_BASE_URL")
    model = model or os.getenv("LLM_MODEL")

    logger.debug(f"get_llm_client called: provider={provider}, base_url={base_url}, model={model}")

    if provider not in BACKENDS and not base_url:
        logger.warning(f"Unknown provider '{provider}', falling back to openai")
        provider = "openai"
    default_base, default_model, key_env = BACKENDS.get(
        provider, (None, "gpt-4o-mini", "OPENAI_API_KEY")
    )
    base_url = base_url or default_base
    model = model or default_model
    
    # 尝试多种 API Key 来源
    resolved_key = api_key or os.getenv(key_env) or os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    key_source = "param" if api_key else (key_env if os.getenv(key_env) else ("LLM_API_KEY" if os.getenv("LLM_API_KEY") else "OPENAI_API_KEY"))

    if not resolved_key:
        logger.error(f"No API key found for provider={provider}. Checked: param, {key_env}, LLM_API_KEY, OPENAI_API_KEY")
        return None, None, None

    key_preview = f"{resolved_key[:8]}...{resolved_key[-4:]}" if len(resolved_key) > 12 else "***"
    logger.info(f"LLM client init: provider={provider}, model={model}, base_url={base_url or 'default'}, key_source={key_source}, key={key_preview}")

    try:
        from openai import OpenAI
        kwargs = {"api_key": resolved_key}
        if base_url:
            kwargs["base_url"] = base_url
        client = OpenAI(**kwargs)
        logger.debug(f"OpenAI client created successfully")
        return client, model, resolved_key
    except Exception as e:
        logger.exception(f"Failed to create OpenAI client: {e}")
        return None, None, None


def call_chat_completion(
    user_message: str,
    system_prompt: str,
    *,
    provider: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    json_mode: bool = True,
) -> dict[str, Any] | None:
    """
    调用任意后端的 chat completion，返回解析后的 JSON 或 None。
    """
    logger.info(f"call_chat_completion: provider={provider}, model={model}, json_mode={json_mode}")
    logger.debug(f"User message (first 100 chars): {user_message[:100]}...")
    
    client, resolved_model, _ = get_llm_client(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
    )
    if not client or not resolved_model:
        logger.error("Failed to get LLM client - check API key configuration")
        return None
    
    start_time = time.time()
    try:
        kwargs = {
            "model": resolved_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "temperature": 0.2,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        
        logger.debug(f"Calling LLM API with model={resolved_model}...")
        response = client.chat.completions.create(**kwargs)
        elapsed = time.time() - start_time
        
        text = response.choices[0].message.content
        usage = getattr(response, 'usage', None)
        if usage:
            logger.info(f"LLM response received in {elapsed:.2f}s - tokens: prompt={usage.prompt_tokens}, completion={usage.completion_tokens}, total={usage.total_tokens}")
        else:
            logger.info(f"LLM response received in {elapsed:.2f}s")
        
        if not text:
            logger.warning("LLM returned empty content")
            return None
        
        logger.debug(f"LLM response (first 200 chars): {text[:200]}...")
        
        import json
        try:
            result = json.loads(text)
            logger.debug(f"JSON parsed successfully, keys: {list(result.keys()) if isinstance(result, dict) else 'not a dict'}")
            return result
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}. Raw text: {text[:500]}")
            return None
    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(f"LLM API call failed after {elapsed:.2f}s: {type(e).__name__}: {e}")
        return None
