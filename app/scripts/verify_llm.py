"""校验问数层 LLM 配置是否可用（C4 冒烟测试）。"""

import asyncio
import sys

from app.agent.llm import llm, llm_config_status
from app.core.log import logger


async def verify() -> None:
    status = llm_config_status()
    logger.info(
        "LLM 配置: model={model}, base_url={base_url}, api_key_configured={configured}",
        model=status["model"],
        base_url=status["base_url"],
        configured=status["api_key_configured"],
    )
    if not status["api_key_configured"]:
        raise RuntimeError(
            "LLM_API_KEY 未配置。请在项目根目录 .env 中设置，例如：\n"
            "  LLM_API_KEY=sk-xxxxxxxx\n"
            "  LLM_MODEL_NAME=deepseek-v4-flash\n"
            "  LLM_BASE_URL=https://api.deepseek.com"
        )

    response = await llm.ainvoke("请只回复两个字：成功")
    text = getattr(response, "content", str(response))
    logger.info("LLM 调用成功，响应片段: {text}", text=str(text)[:80])
    print("verify-llm-ok")


if __name__ == "__main__":
    try:
        asyncio.run(verify())
    except Exception as exc:
        print(f"verify-llm-failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
