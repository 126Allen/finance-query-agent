"""校验 C5 元数据构建结果（meta / Qdrant / ES）。"""

import asyncio

from sqlalchemy import text

from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import meta_mysql_client_manager
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.conf.app_config import app_config
from app.core.log import logger
from app.repositories.qdrant.column_qdrant_respository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository


async def verify() -> None:
    meta_mysql_client_manager.init()
    qdrant_client_manager.init()
    es_client_manager.init()

    async with meta_mysql_client_manager.session_factory() as session:
        counts = {}
        for table in ("table_info", "column_info", "metric_info", "column_metric"):
            result = await session.execute(text(f"SELECT COUNT(*) FROM {table}"))
            counts[table] = result.scalar_one()

    qdrant = qdrant_client_manager.client
    col_exists = await qdrant.collection_exists(ColumnQdrantRepository.collection_name)
    met_exists = await qdrant.collection_exists(MetricQdrantRepository.collection_name)
    col_points = 0
    met_points = 0
    if col_exists:
        info = await qdrant.get_collection(ColumnQdrantRepository.collection_name)
        col_points = info.points_count or 0
    if met_exists:
        info = await qdrant.get_collection(MetricQdrantRepository.collection_name)
        met_points = info.points_count or 0

    es = es_client_manager.client
    es_exists = await es.indices.exists(index=app_config.es.index_name)
    es_docs = 0
    if es_exists:
        stats = await es.indices.stats(index=app_config.es.index_name)
        es_docs = stats["_all"]["primaries"]["docs"]["count"]

    logger.info(
        "meta: table={t} column={c} metric={m} column_metric={cm}",
        t=counts["table_info"],
        c=counts["column_info"],
        m=counts["metric_info"],
        cm=counts["column_metric"],
    )
    logger.info(
        "qdrant: {col}={col_n} points, {met}={met_n} points",
        col=ColumnQdrantRepository.collection_name,
        col_n=col_points,
        met=MetricQdrantRepository.collection_name,
        met_n=met_points,
    )
    logger.info(
        "es: index={idx} docs={docs}", idx=app_config.es.index_name, docs=es_docs
    )

    await meta_mysql_client_manager.close()
    await qdrant_client_manager.close()
    await es_client_manager.close()

    ok = (
        counts["table_info"] > 0
        and counts["metric_info"] > 0
        and col_points > 0
        and met_points > 0
        and es_docs > 0
    )
    if not ok:
        raise RuntimeError("元数据构建校验未通过，请检查 build_meta_knowledge 日志")
    print("verify-meta-ok")


if __name__ == "__main__":
    asyncio.run(verify())
