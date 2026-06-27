import yaml
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.llm import get_llm
from app.agent.state import DataAgentState, MetricInfoState, TableInfoState
from app.core.log import logger
from app.prompt.prompt_loader import loader_prompt

STAT_DAILY_TABLE = "business_stat_daily"
DIM_CHANNEL_TABLE = "dim_channel"
DIM_BRANCH_TABLE = "dim_branch"
LOAN_APPLICATION_TABLE = "loan_application"
LOAN_PRODUCT_TABLE = "loan_product"
LOAN_CONTRACT_TABLE = "loan_contract"

_STAT_DAILY_DIM_QUERY_KEYWORDS = (
    "渠道",
    "分行",
    "机构",
    "排名",
    "对比",
    "哪个",
    "各",
    "最高",
)


def _needs_stat_daily_dimension_rollup_exclusion(query: str) -> bool:
    """按机构/渠道拆分统计日指标时需排除 ALL rollup 行。"""
    if not any(word in query for word in _STAT_DAILY_DIM_QUERY_KEYWORDS):
        return False
    return any(
        word in query for word in ("渠道", "分行", "机构", "排名", "对比", "哪个", "各")
    )


def _needs_loan_product_application_tables(query: str) -> bool:
    """按贷款产品统计申请笔数时需 loan_application + loan_product。"""
    return "贷款产品" in query and "申请" in query


def _append_minimal_table(
    table_infos: list[TableInfoState],
    table_name: str,
    role: str,
    description: str,
    column_names: set[str],
) -> None:
    if any(t["name"] == table_name for t in table_infos):
        return
    table_infos.append(
        {
            "name": table_name,
            "role": role,
            "description": description,
            "columns": [
                {"name": name, "role": "dimension", "description": name, "alias": []}
                for name in sorted(column_names)
            ],
        }
    )


def _ensure_loan_product_application_tables(
    query: str,
    table_infos: list[TableInfoState],
    original_table_infos: list[TableInfoState],
) -> None:
    if not _needs_loan_product_application_tables(query):
        return
    app_cols = {"id", "product_id", "submitted_at"}
    product_cols = {"id", "product_name", "product_code"}
    if not any(t["name"] == LOAN_APPLICATION_TABLE for t in original_table_infos):
        _append_minimal_table(
            table_infos,
            LOAN_APPLICATION_TABLE,
            "fact",
            "贷款申请事实表",
            app_cols,
        )
    else:
        _merge_table_columns(
            table_infos, original_table_infos, LOAN_APPLICATION_TABLE, app_cols
        )
    if not any(t["name"] == LOAN_PRODUCT_TABLE for t in original_table_infos):
        _append_minimal_table(
            table_infos,
            LOAN_PRODUCT_TABLE,
            "dim",
            "贷款产品维表",
            product_cols,
        )
    else:
        _merge_table_columns(
            table_infos, original_table_infos, LOAN_PRODUCT_TABLE, product_cols
        )


def _drop_loan_contract_for_loan_product_application(
    query: str,
    table_infos: list[TableInfoState],
) -> None:
    if not _needs_loan_product_application_tables(query):
        return
    for table_info in table_infos[:]:
        if table_info["name"] == LOAN_CONTRACT_TABLE:
            table_infos.remove(table_info)


def _merge_table_columns(
    table_infos: list[TableInfoState],
    original_table_infos: list[TableInfoState],
    table_name: str,
    column_names: set[str],
) -> None:
    original = next((t for t in original_table_infos if t["name"] == table_name), None)
    if original is None:
        return
    selected = [c for c in original["columns"] if c["name"] in column_names]
    if not selected:
        return
    current = next((t for t in table_infos if t["name"] == table_name), None)
    if current is None:
        table_infos.append(
            {
                "name": original["name"],
                "role": original["role"],
                "description": original["description"],
                "columns": list(selected),
            }
        )
        return
    existing_names = {c["name"] for c in current["columns"]}
    for col in selected:
        if col["name"] not in existing_names:
            current["columns"].append(col)


def _ensure_stat_daily_dimension_tables(
    query: str,
    table_infos: list[TableInfoState],
    original_table_infos: list[TableInfoState],
) -> None:
    if not _needs_stat_daily_dimension_rollup_exclusion(query):
        return
    if not any(t["name"] == STAT_DAILY_TABLE for t in table_infos):
        return

    stat_cols = {"metric_code", "metric_value", "stat_date", "branch_id", "channel_id"}
    _merge_table_columns(table_infos, original_table_infos, STAT_DAILY_TABLE, stat_cols)
    _merge_table_columns(
        table_infos,
        original_table_infos,
        DIM_CHANNEL_TABLE,
        {"id", "channel_name", "channel_code"},
    )
    _merge_table_columns(
        table_infos,
        original_table_infos,
        DIM_BRANCH_TABLE,
        {"id", "branch_name", "branch_code"},
    )


def _ensure_stat_daily_columns(
    table_infos: list[TableInfoState],
    metric_infos: list[MetricInfoState],
    original_table_infos: list[TableInfoState],
) -> None:
    """指标口径含 business_stat_daily 时，补回统计日表及必需字段。"""
    needed_columns: set[str] = {
        "metric_code",
        "metric_value",
        "stat_date",
        "branch_id",
        "channel_id",
    }
    for metric in metric_infos:
        for col_ref in metric.get("relevant_columns", []):
            if col_ref.startswith(f"{STAT_DAILY_TABLE}."):
                needed_columns.add(col_ref.split(".", 1)[1])

    original = next(
        (t for t in original_table_infos if t["name"] == STAT_DAILY_TABLE), None
    )
    if original is None:
        return

    selected_columns = [c for c in original["columns"] if c["name"] in needed_columns]
    if not selected_columns:
        return

    current = next((t for t in table_infos if t["name"] == STAT_DAILY_TABLE), None)
    if current is None:
        table_infos.append(
            {
                "name": original["name"],
                "role": original["role"],
                "description": original["description"],
                "columns": list(selected_columns),
            }
        )
        return

    existing_names = {c["name"] for c in current["columns"]}
    for col in selected_columns:
        if col["name"] not in existing_names:
            current["columns"].append(col)


def _drop_detail_columns_when_stat_daily_metric(
    table_infos: list[TableInfoState],
    metric_infos: list[MetricInfoState],
) -> None:
    """指标同时关联明细表与统计日表时，优先统计日表，剔除明细表替代字段。"""
    detail_column_refs: set[str] = set()
    uses_stat_daily = False
    for metric in metric_infos:
        stat_refs = [
            c
            for c in metric.get("relevant_columns", [])
            if c.startswith(f"{STAT_DAILY_TABLE}.")
        ]
        if not stat_refs:
            continue
        uses_stat_daily = True
        for col_ref in metric.get("relevant_columns", []):
            if not col_ref.startswith(f"{STAT_DAILY_TABLE}."):
                detail_column_refs.add(col_ref)

    if not uses_stat_daily:
        return

    for table_info in table_infos[:]:
        table_name = table_info["name"]
        if table_name == STAT_DAILY_TABLE:
            continue
        for column in table_info["columns"][:]:
            if f"{table_name}.{column['name']}" in detail_column_refs:
                table_info["columns"].remove(column)
        if not table_info["columns"]:
            table_infos.remove(table_info)


async def filter_table(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"stage": "过滤表信息"})

    try:
        # 获取用户问题
        query = state["query"]
        # 获取合并的表信息
        table_infos: list[TableInfoState] = state["table_infos"]
        metric_infos: list[MetricInfoState] = state["metric_infos"]
        original_table_infos = [
            {
                "name": t["name"],
                "role": t["role"],
                "description": t["description"],
                "columns": list(t["columns"]),
            }
            for t in table_infos
        ]

        # 1.llm根据合并信息，筛选跟问题相关的内容
        # 加载提示词文本呢
        tml = await loader_prompt("filter_table_info")
        # 1.1 定义提示词模版
        prompt = PromptTemplate(template=tml, input_variables=["query", "table_infos"])
        # 1.2 定义结果转换器
        output_parser = JsonOutputParser()
        # 1.3.定义chain链
        chain = prompt | get_llm() | output_parser
        # 1.4 执行chain链
        result = await chain.ainvoke(
            {
                "query": query,
                "table_infos": yaml.dump(
                    table_infos, allow_unicode=True, sort_keys=False
                ),
            }
        )
        """
        返回的结果：
        {
        "表名1":["字段1", "字段2", "..."],
        "表名2":["字段1", "字段2", "..."]
        }
        """
        logger.info(f"表信息过滤后的结果{result}")

        # 2.根据结果过滤召回的信息

        for table_info in table_infos[:]:
            # 获取辨明
            table_name = table_info["name"]
            # 判断当前表是否存在过滤的结果中
            if table_name not in result:
                table_infos.remove(table_info)
            else:
                # 获取当前表合并后对应的字段列表
                for column in table_info["columns"][:]:
                    # 获取字段名称
                    column_name = column["name"]
                    # 判断
                    if column_name not in result[table_name]:
                        table_info["columns"].remove(column)

        _ensure_stat_daily_columns(table_infos, metric_infos, original_table_infos)
        _ensure_stat_daily_dimension_tables(query, table_infos, original_table_infos)
        _ensure_loan_product_application_tables(
            query, table_infos, original_table_infos
        )
        _drop_loan_contract_for_loan_product_application(query, table_infos)
        _drop_detail_columns_when_stat_daily_metric(table_infos, metric_infos)

        logger.info(
            f"过滤后的表信息{[table_info['name'] for table_info in table_infos]}"
        )

        return {"table_infos": table_infos}
    except Exception as e:
        logger.error(f"过滤表信息异常：{str(e)}")
        raise
