import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

from app.conf.app_config import app_config

_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_ROOT / ".env", override=False)


def resolve_llm_settings() -> dict[str, str]:
    """合并 YAML 默认值与 .env 覆盖项（.env 优先）。"""
    return {
        "model": os.getenv("LLM_MODEL_NAME") or app_config.llm.model_name,
        "api_key": os.getenv("LLM_API_KEY") or app_config.llm.api_key,
        "base_url": os.getenv("LLM_BASE_URL") or app_config.llm.base_url,
    }


def llm_config_status() -> dict[str, str | bool]:
    settings = resolve_llm_settings()
    return {
        "model": settings["model"],
        "base_url": settings["base_url"],
        "api_key_configured": bool(settings["api_key"]),
    }


@lru_cache(maxsize=1)
def get_llm():
    settings = resolve_llm_settings()
    if not settings["api_key"]:
        raise RuntimeError(
            "LLM_API_KEY 未配置。请在 .env 中设置 LLM_API_KEY，"
            "然后执行 uv run python -m app.scripts.verify_llm 验证连接。"
        )
    return init_chat_model(
        model=settings["model"],
        model_provider="openai",
        base_url=settings["base_url"],
        api_key=settings["api_key"],
        temperature=0,
    )


class _LazyLLM:
    """延迟创建 LLM 客户端，避免未配置 API Key 时应用无法启动。"""

    def __getattr__(self, name: str) -> Any:
        return getattr(get_llm(), name)


llm = _LazyLLM()


if __name__ == "__main__":
    status = llm_config_status()
    if not status["api_key_configured"]:
        raise SystemExit(
            "LLM_API_KEY 未配置。请在 .env 中设置 LLM_API_KEY=sk-... 后重试。"
        )
    print(f"model={status['model']} base_url={status['base_url']}")
    for chunk in llm.stream("用一句话回复：连接成功"):
        print(chunk.text, end="", flush=True)
    print()
