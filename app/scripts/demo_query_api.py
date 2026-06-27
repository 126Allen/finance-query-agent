"""问数 API 端到端演示：POST /api/query SSE 或本地直连 Graph。

用法：
  uv run -m app.main   # 先启动服务
  uv run python -m app.scripts.demo_query_api
  uv run python -m app.scripts.demo_query_api --local "本月放款额是多少"
  uv run python -m app.scripts.demo_query_api --url http://127.0.0.1:8000/api/query
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import httpx

from app.agent.context import DataAgentContext
from app.agent.graph import graph
from app.agent.state import DataAgentState
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.repositories.es.values_es_repository import ValueEsRepository
from app.repositories.mysql.dw_mysql_repository import DwMysqlRepository
from app.repositories.mysql.meta_mysql_repository import MetaMysqlRepository
from app.repositories.qdrant.column_qdrant_respository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository

DEFAULT_QUERY = "本月放款额是多少"
DEFAULT_URL = "http://127.0.0.1:8000/api/query"
OUTPUT = Path(__file__).resolve().parents[2] / "docs" / "问数API演示记录.md"


def _parse_sse_line(line: str) -> dict | None:
    line = line.strip()
    if not line.startswith("data:"):
        return None
    payload = line[5:].strip()
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return {"raw": payload}


async def demo_via_api(url: str, query: str) -> list[dict]:
    events: list[dict] = []
    async with httpx.AsyncClient(timeout=300.0) as client:
        async with client.stream(
            "POST",
            url,
            json={"query": query},
            headers={"Accept": "text/event-stream"},
        ) as response:
            if response.status_code != 200:
                body = await response.aread()
                raise RuntimeError(f"HTTP {response.status_code}: {body.decode()}")
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = _parse_sse_line(line)
                if event:
                    events.append(event)
                    print(json.dumps(event, ensure_ascii=False))
    return events


async def demo_local(query: str) -> list[dict]:
    events: list[dict] = []
    embedding_client_manager.init()
    qdrant_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()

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
        state = DataAgentState(query=query)
        async for chunk in graph.astream(
            input=state, context=context, stream_mode="custom"
        ):
            events.append(chunk)
            print(json.dumps(chunk, ensure_ascii=False, default=str))

    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()
    return events


def _write_report(mode: str, query: str, events: list[dict]) -> None:
    sql = next((e.get("sql") for e in events if e.get("sql")), None)
    result_event = next((e for e in events if "result" in e), None)
    stages = [e.get("stage") for e in events if e.get("stage")]

    lines = [
        "# 问数 API 演示记录",
        "",
        f"- 模式: {mode}",
        f"- 问题: {query}",
        f"- 阶段流: {', '.join(stages)}",
        f"- 生成 SQL: `{sql or '（见阶段事件）'}`",
        "",
        "## SSE 事件摘要",
        "",
        "```json",
        json.dumps(events, ensure_ascii=False, indent=2, default=str),
        "```",
        "",
    ]
    if result_event:
        lines.extend(
            [
                "## 查询结果预览",
                "",
                json.dumps(
                    result_event.get("result", [])[:5], ensure_ascii=False, indent=2
                ),
                "",
            ]
        )
    OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n演示记录已写入: {OUTPUT}")


async def main() -> int:
    parser = argparse.ArgumentParser(description="问数 API 端到端演示")
    parser.add_argument("query", nargs="?", default=DEFAULT_QUERY, help="自然语言问题")
    parser.add_argument(
        "--local", action="store_true", help="不经过 HTTP，直连 LangGraph"
    )
    parser.add_argument("--url", default=DEFAULT_URL, help="问数 API 地址")
    args = parser.parse_args()

    if args.local:
        events = await demo_local(args.query)
        _write_report("local-graph", args.query, events)
    else:
        try:
            events = await demo_via_api(args.url, args.query)
            _write_report("http-sse", args.query, events)
        except httpx.ConnectError:
            print(
                "无法连接问数 API。请先执行: uv run -m app.main\n"
                "或使用: uv run python -m app.scripts.demo_query_api --local"
            )
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
