from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.state import DataAgentState
from app.core.log import logger
from app.repositories.mysql.dw_mysql_repository import _serialize_db_value

# 问数 API 单次最多返回行数，避免 SSE / 日志刷屏
MAX_RESULT_ROWS = 100


def _serialize_row(row: dict) -> dict:
    return {k: _serialize_db_value(v) for k, v in row.items()}


async def execute_sql(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"stage": "执行sql语句"})
    try:
        dw_mysql_repository = runtime.context["dw_mysql_repository"]
        sql = state["sql"]
        raw_result = await dw_mysql_repository.execute_sql(sql)
        serialized = [_serialize_row(row) for row in raw_result]
        total_rows = len(serialized)

        if total_rows > MAX_RESULT_ROWS:
            payload = {
                "result": serialized[:MAX_RESULT_ROWS],
                "result_total_rows": total_rows,
                "result_truncated": True,
            }
        else:
            payload = {"result": serialized}

        writer(payload)
        preview = serialized[:3]
        logger.info(
            "执行sql成功，共 {total} 行（返回 {returned} 行），预览: {preview}",
            total=total_rows,
            returned=min(total_rows, MAX_RESULT_ROWS),
            preview=preview,
        )

    except Exception as e:
        logger.error(f"执行sql异常：{str(e)}")
        raise
