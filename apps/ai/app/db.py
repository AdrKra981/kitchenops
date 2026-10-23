from typing import Any
from uuid import UUID

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings

settings = get_settings()

pool = ConnectionPool(
    conninfo=settings.database_url,
    open=False,
    kwargs={"row_factory": dict_row},
)


def fetch_stock_levels(tenant_id: UUID) -> list[dict[str, Any]]:
    """Fetch stock levels for the specified tenant, applying Row Level Security."""
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
            rows = conn.execute("SELECT * FROM v_stock_levels").fetchall()
    return rows
