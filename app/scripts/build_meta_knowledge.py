"""离线构建元数据知识库：meta 库 + Qdrant 向量 + ES 全文索引（C5）。"""

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import text

from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.conf.app_config import app_config
from app.core.log import logger
from app.repositories.es.values_es_repository import ValueEsRepository
from app.repositories.mysql.dw_mysql_repository import DwMysqlRepository
from app.repositories.mysql.meta_mysql_repository import MetaMysqlRepository
from app.repositories.qdrant.column_qdrant_respository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.services.meta_knowledge_service import MetaKnowledgeService

COLUMN_COLLECTION = ColumnQdrantRepository.collection_name
METRIC_COLLECTION = MetricQdrantRepository.collection_name
ES_INDEX = app_config.es.index_name


async def clear_previous_build(
    meta_session,
    qdrant_client,
    es_client,
) -> None:
    """完全重建：清空 meta 表、Qdrant collection、ES index。"""
    logger.info("清空 meta 库历史元数据...")
    await meta_session.execute(text("DELETE FROM column_metric"))
    await meta_session.execute(text("DELETE FROM column_info"))
    await meta_session.execute(text("DELETE FROM metric_info"))
    await meta_session.execute(text("DELETE FROM table_info"))
    await meta_session.commit()

    if await qdrant_client.collection_exists(COLUMN_COLLECTION):
        logger.info("删除 Qdrant collection: {}", COLUMN_COLLECTION)
        await qdrant_client.delete_collection(COLUMN_COLLECTION)
    if await qdrant_client.collection_exists(METRIC_COLLECTION):
        logger.info("删除 Qdrant collection: {}", METRIC_COLLECTION)
        await qdrant_client.delete_collection(METRIC_COLLECTION)

    if await es_client.indices.exists(index=ES_INDEX):
        logger.info("删除 ES index: {}", ES_INDEX)
        await es_client.indices.delete(index=ES_INDEX)


async def build(config_path: Path, rebuild: bool = True):
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()
    qdrant_client_manager.init()
    embedding_client_manager.init()
    es_client_manager.init()

    async with (
        meta_mysql_client_manager.session_factory() as meta_session,
        dw_mysql_client_manager.session_factory() as dw_session,
    ):
        if rebuild:
            await clear_previous_build(
                meta_session,
                qdrant_client_manager.client,
                es_client_manager.client,
            )

        meta_mysql_repository = MetaMysqlRepository(meta_session)
        dw_mysql_repository = DwMysqlRepository(dw_session)
        column_qdrant_repository = ColumnQdrantRepository(qdrant_client_manager.client)
        column_es_repository = ValueEsRepository(es_client_manager.client)
        metric_qdrant_repository = MetricQdrantRepository(qdrant_client_manager.client)

        meta_knowledge_service = MetaKnowledgeService(
            meta_mysql_repository=meta_mysql_repository,
            dw_mysql_repository=dw_mysql_repository,
            column_qdrant_repository=column_qdrant_repository,
            embeddings=embedding_client_manager.embeddings,
            column_es_repository=column_es_repository,
            metric_qdrant_repository=metric_qdrant_repository,
        )
        await meta_knowledge_service.build(config_path)
        await meta_session.commit()

    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()
    await qdrant_client_manager.close()
    await es_client_manager.close()
    logger.info("build_meta_knowledge 完成")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="构建金融问数元数据知识库")
    parser.add_argument("-c", "--conf", required=True, help="meta_config.yaml 路径")
    parser.add_argument(
        "--no-rebuild",
        action="store_true",
        help="不清空已有 meta/Qdrant/ES，仅追加（默认完全重建）",
    )
    args = parser.parse_args()
    asyncio.run(build(Path(args.conf), rebuild=not args.no_rebuild))
