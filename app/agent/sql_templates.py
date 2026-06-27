"""business_stat_daily 单指标问数的确定性 SQL 模板（降低 LLM 幻觉）。"""

from __future__ import annotations

import re

from app.agent.state import MetricInfoState, TableInfoState

STAT_DAILY_TABLE = "business_stat_daily"

# 全行×全渠道合计 rollup 行（dim_branch / dim_channel 中 id=0, code=ALL）
_STAT_DAILY_ROLLUP_WHERE = "AND branch_id = 0 AND channel_id = 0"

# 19 个配置指标均可走统计日表模板
STAT_DAILY_METRIC_CODES = frozenset(
    {
        "CUSTOMER_NEW_COUNT",
        "CUSTOMER_ACTIVE_COUNT",
        "ACCOUNT_ACTIVE_COUNT",
        "TRANSACTION_AMOUNT",
        "TRANSACTION_COUNT",
        "WEALTH_AUM",
        "WEALTH_ORDER_AMOUNT",
        "LOAN_APPLICATION_COUNT",
        "LOAN_DISBURSE_AMOUNT",
        "LOAN_OUTSTANDING_AMOUNT",
        "LOAN_CONTRACT_ACTIVE_COUNT",
        "REPAYMENT_AMOUNT",
        "OVERDUE_AMOUNT",
        "OVERDUE_CONTRACT_COUNT",
        "RISK_EVENT_COUNT",
        "RISK_MANUAL_REVIEW_COUNT",
        "COLLECTION_CASE_COUNT",
        "COLLECTION_RECOVERED_AMOUNT",
        "COLLECTION_RECOVERY_RATE",
    }
)

_COMPLEX_QUERY_KEYWORDS = (
    "排名",
    "哪个",
    "对比",
    "分别",
    "变化",
    "趋势",
    "各",
    "分布",
    "最高",
    "最低",
    "最多",
    "最少",
)

_LATEST_KEYWORDS = ("当前", "最新", "今天", "截至")
_MONTH_KEYWORDS = ("本月", "这个月")
_WEEK_7_PATTERN = re.compile(r"最近\s*7\s*天|近\s*7\s*天|最近七天|近七天")


def _metric_alias(metric: MetricInfoState) -> str:
    aliases = metric.get("alias") or []
    if aliases:
        return aliases[0]
    return metric["name"]


def _detect_time_scope(query: str) -> str | None:
    if any(word in query for word in _COMPLEX_QUERY_KEYWORDS):
        return None
    if _WEEK_7_PATTERN.search(query):
        return "7d"
    if any(word in query for word in _LATEST_KEYWORDS):
        return "latest"
    if any(word in query for word in _MONTH_KEYWORDS):
        return "month"
    return "month"


def _build_stat_daily_sql(metric_code: str, scope: str, alias: str) -> str:
    rollup = _STAT_DAILY_ROLLUP_WHERE
    if scope == "latest":
        return (
            f"SELECT SUM(metric_value) AS {alias} FROM {STAT_DAILY_TABLE} "
            f"WHERE metric_code = '{metric_code}' "
            f"AND stat_date = ("
            f"SELECT MAX(stat_date) FROM {STAT_DAILY_TABLE} "
            f"WHERE metric_code = '{metric_code}'"
            f") {rollup}"
        )
    if scope == "7d":
        return (
            f"SELECT SUM(metric_value) AS {alias} FROM {STAT_DAILY_TABLE} "
            f"WHERE metric_code = '{metric_code}' "
            f"AND stat_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY) {rollup}"
        )
    return (
        f"SELECT SUM(metric_value) AS {alias} FROM {STAT_DAILY_TABLE} "
        f"WHERE metric_code = '{metric_code}' "
        f"AND stat_date >= DATE_FORMAT(CURDATE(), '%Y-%m-01') {rollup}"
    )


def try_stat_daily_metric_sql(
    query: str,
    table_infos: list[TableInfoState],
    metric_infos: list[MetricInfoState],
) -> str | None:
    """单指标 + 仅统计日表 + 简单汇总问法时返回模板 SQL，否则交给 LLM。"""
    if len(metric_infos) != 1:
        return None
    if not table_infos or any(t["name"] != STAT_DAILY_TABLE for t in table_infos):
        return None

    metric = metric_infos[0]
    metric_code = metric["name"]
    if metric_code not in STAT_DAILY_METRIC_CODES:
        return None

    scope = _detect_time_scope(query)
    if scope is None:
        return None

    return _build_stat_daily_sql(metric_code, scope, _metric_alias(metric))
