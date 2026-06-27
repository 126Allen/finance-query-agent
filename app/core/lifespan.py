from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.agent.llm import llm_config_status
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.core.log import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    llm_status = llm_config_status()
    if llm_status["api_key_configured"]:
        logger.info(
            "问数 LLM 已配置: model={model}, base_url={base_url}",
            model=llm_status["model"],
            base_url=llm_status["base_url"],
        )
    else:
        logger.warning(
            "LLM_API_KEY 未配置，POST /api/query 问数接口将失败。"
            "请在 .env 设置 LLM_API_KEY 后重启服务。"
        )

    # 初始化客户端对象
    embedding_client_manager.init()
    qdrant_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()
    yield
    # 释放资源
    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()
