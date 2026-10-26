from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI

from app.auth import get_public_key, get_tenant_id
from app.db import fetch_stock_levels, pool


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_public_key()
    pool.open(wait=True, timeout=5)
    try:
        yield
    finally:
        pool.close()


app = FastAPI(title="KitchenOps AI", lifespan=lifespan)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/stock")
def get_stock(tenant_id: UUID = Depends(get_tenant_id)) -> list[dict[str, Any]]:
    return fetch_stock_levels(tenant_id)
