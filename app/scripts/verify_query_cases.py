"""问数回归：跑 LangGraph 全链路，对比 expect_sql 真值与 Agent 生成 SQL 的执行结果。"""

import argparse
import asyncio
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

from app.agent.context import DataAgentContext
from app.agent.graph import graph
from app.agent.llm import llm_config_status
from app.agent.state import DataAgentState
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.core.log import logger
from app.repositories.es.values_es_repository import ValueEsRepository
from app.repositories.mysql.dw_mysql_repository import (
    DwMysqlRepository,
    _serialize_db_value,
)
from app.repositories.mysql.meta_mysql_repository import MetaMysqlRepository
from app.repositories.qdrant.column_qdrant_respository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "conf" / "query_regression_cases.yaml"


def _serialize_rows(rows: list[dict]) -> list[dict]:
    return [{k: _serialize_db_value(v) for k, v in row.items()} for row in rows]


def _extract_scalar(rows: list[dict]) -> Decimal | None:
    if not rows:
        return None
    for value in rows[0].values():
        if value is None:
            continue
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            continue
    return None


def _numbers_close(
    expected: Decimal,
    actual: Decimal,
    rel_tolerance: float = 1e-4,
    abs_tolerance: float = 1.0,
) -> bool:
    diff = abs(expected - actual)
    scale = max(abs(expected), abs(actual), Decimal("1"))
    return diff <= max(Decimal(str(abs_tolerance)), Decimal(str(rel_tolerance)) * scale)


def _load_cases(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("cases") or []


def _expect_sqls(case: dict) -> list[str]:
    sqls: list[str] = []
    if case.get("expect_sql"):
        sqls.append(case["expect_sql"].strip())
    for alt in case.get("expect_sql_any") or []:
        sqls.append(alt.strip())
    return sqls


async def _run_sql(dw_repo: DwMysqlRepository, sql: str) -> list[dict]:
    rows = await dw_repo.execute_sql(sql)
    return _serialize_rows(rows)


async def _run_agent_query(
    query: str,
    context: DataAgentContext,
) -> tuple[str | None, list[dict], str | None]:
    """返回 (generated_sql, result_rows, error)。"""
    state: DataAgentState = {"query": query}
    try:
        final = await graph.ainvoke(input=state, context=context)
        sql = final.get("sql")
        if not sql:
            return None, [], "graph 未返回 sql"
        dw_repo = context["dw_mysql_repository"]
        rows = await _run_sql(dw_repo, sql)
        return sql, rows, None
    except Exception as exc:
        return None, [], str(exc)


async def _run_expect_sql(dw_repo: DwMysqlRepository, sql: str) -> list[dict]:
    return await _run_sql(dw_repo, sql)


def _check_sql_must_contain(sql: str, patterns: list[str]) -> list[str]:
    upper = sql.upper()
    missing = []
    for p in patterns:
        if p.upper() not in upper:
            missing.append(p)
    return missing


async def verify_cases(
    cases_path: Path,
    case_ids: list[str] | None = None,
) -> int:
    status = llm_config_status()
    if not status["api_key_configured"]:
        raise RuntimeError(
            "LLM_API_KEY 未配置，无法跑问数回归。请在 .env 中设置后重试。"
        )
    logger.info(
        "问数回归: model={model}, cases={path}",
        model=status["model"],
        path=cases_path,
    )

    cases = _load_cases(cases_path)
    if case_ids:
        cases = [c for c in cases if c.get("id") in case_ids]
    if not cases:
        raise RuntimeError("未找到可执行的回归用例")

    embedding_client_manager.init()
    qdrant_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()

    passed = 0
    failed = 0
    results: list[str] = []

    async with (
        meta_mysql_client_manager.session_factory() as meta_session,
        dw_mysql_client_manager.session_factory() as dw_session,
    ):
        context = DataAgentContext(
            embeddings=embedding_client_manager.embeddings,
            column_qdrant_repository=ColumnQdrantRepository(
                qdrant_client_manager.client
            ),
            metric_qdrant_repository=MetricQdrantRepository(
                qdrant_client_manager.client
            ),
            value_es_repository=ValueEsRepository(es_client_manager.client),
            meta_mysql_repository=MetaMysqlRepository(meta_session),
            dw_mysql_repository=DwMysqlRepository(dw_session),
        )
        dw_repo = context["dw_mysql_repository"]

        for case in cases:
            cid = case.get("id", "?")
            query = case["query"]
            logger.info("运行用例 [{id}] {query}", id=cid, query=query)

            agent_sql, agent_rows, agent_err = await _run_agent_query(query, context)
            if agent_err:
                failed += 1
                results.append(f"FAIL {cid}: agent error: {agent_err}")
                continue

            must = case.get("sql_must_contain") or []
            if agent_sql and must:
                missing = _check_sql_must_contain(agent_sql, must)
                if missing:
                    failed += 1
                    results.append(f"FAIL {cid}: SQL 缺少 {missing}\n  sql={agent_sql}")
                    continue

            min_rows = case.get("min_rows")
            max_rows = case.get("max_rows")
            row_count = len(agent_rows)
            if min_rows is not None and row_count < min_rows:
                failed += 1
                results.append(f"FAIL {cid}: 行数 {row_count} < min_rows {min_rows}")
                continue
            if max_rows is not None and row_count > max_rows:
                failed += 1
                results.append(f"FAIL {cid}: 行数 {row_count} > max_rows {max_rows}")
                continue

            if case.get("skip_value_check"):
                passed += 1
                results.append(f"OK   {cid}: {row_count} 行 (skip_value_check)")
                continue

            actual_val = _extract_scalar(agent_rows)
            if actual_val is None:
                failed += 1
                results.append(f"FAIL {cid}: 无法解析 Agent 结果 {agent_rows}")
                continue

            expect_sql_list = _expect_sqls(case)
            if not expect_sql_list:
                failed += 1
                results.append(f"FAIL {cid}: 未配置 expect_sql / expect_sql_any")
                continue

            matched = False
            expected_val = None
            for expect_sql in expect_sql_list:
                expect_rows = await _run_expect_sql(dw_repo, expect_sql)
                candidate = _extract_scalar(expect_rows)
                if candidate is None:
                    continue
                abs_tol = float(case.get("abs_tolerance", 1.0))
                if _numbers_close(candidate, actual_val, abs_tolerance=abs_tol):
                    matched = True
                    expected_val = candidate
                    break
                if expected_val is None:
                    expected_val = candidate

            if not matched:
                failed += 1
                results.append(
                    f"FAIL {cid}: 数值不符 expected={expected_val} actual={actual_val}\n"
                    f"  agent_sql={agent_sql}"
                )
                continue

            passed += 1
            results.append(f"OK   {cid}: {actual_val} (expected {expected_val})")

    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()

    print("\n=== 问数回归结果 ===")
    for line in results:
        print(line)
    print(f"\n合计: {passed} 通过, {failed} 失败, {len(cases)} 用例")

    if failed == 0:
        print("verify-query-ok")
        return 0
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="问数回归测试")
    parser.add_argument(
        "-c",
        "--cases",
        type=Path,
        default=DEFAULT_CASES,
        help="用例 YAML 路径",
    )
    parser.add_argument(
        "--id",
        action="append",
        dest="ids",
        help="只跑指定用例 id（可多次指定）",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="列出用例 id 与 query",
    )
    args = parser.parse_args()

    if args.list:
        for case in _load_cases(args.cases):
            print(f"{case.get('id')}: {case.get('query')}")
        return

    exit_code = asyncio.run(verify_cases(args.cases, args.ids))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
