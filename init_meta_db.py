"""初始化问数元数据库 meta（执行 sql/meta.sql）。"""

import logging
import os
from pathlib import Path

import pymysql
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).parent
META_SQL = ROOT_DIR / "sql" / "meta.sql"


def exec_sql_file(conn_conf: dict, database: str, sql_file: Path) -> None:
    with open(sql_file, "r", encoding="utf-8") as f:
        sql = f.read()
    conn = pymysql.connect(**conn_conf, database=database)
    try:
        conn.begin()
        with conn.cursor() as cur:
            statements = [stmt.strip() for stmt in sql.split(";") if stmt.strip()]
            for statement in statements:
                if statement.upper().startswith("USE "):
                    continue
                cur.execute(statement)
        conn.commit()
        logger.info("meta 库表结构初始化完成: %s", sql_file)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    load_dotenv(ROOT_DIR / ".env", override=False)
    conn_conf = {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ["DB_PORT"]),
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
    }
    meta_db = os.getenv("META_DB_NAME", "meta")
    if not META_SQL.exists():
        raise RuntimeError(f"未找到元数据 DDL: {META_SQL}")
    exec_sql_file(conn_conf, meta_db, META_SQL)
