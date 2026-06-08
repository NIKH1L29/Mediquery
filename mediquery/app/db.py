import json
from typing import Any, Dict, List, Optional, Sequence

from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row

from .config import get_settings
from .logger import get_logger


logger = get_logger()
settings = get_settings()

conninfo = (
    f"host={settings.DB_HOST} "
    f"port={settings.DB_PORT} "
    f"dbname={settings.DB_NAME} "
    f"user={settings.DB_USER} "
    f"password={settings.DB_PASSWORD}"
)

pool = ConnectionPool(conninfo, min_size=1, max_size=20, timeout=30)


def query(sql: str, params: Optional[Sequence[Any]] = None) -> List[Dict[str, Any]]:
    """
    Simple sync query helper returning a list of dict rows.
    """
    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params or [])
            if cur.description is None:
                return []
            rows = cur.fetchall()
            return rows


def execute(sql: str, params: Optional[Sequence[Any]] = None) -> int:
    """
    Execute a statement and return affected row count.
    """
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or [])
            return cur.rowcount


def jsonb(value: Any) -> Any:
    """
    Explicit JSONB helper if you need to serialize complex structures.
    """
    return json.dumps(value)

