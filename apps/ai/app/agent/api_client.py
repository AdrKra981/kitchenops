import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

from app.agent.proposal import SupplierDraft
from app.service_auth import sign_service_token

logger = logging.getLogger(__name__)


class ApiUnavailable(Exception):
    """All attempts failed with a transport or server error."""


class ApiConflict(Exception):
    """A different draft already exists for this thread and supplier."""


class ApiAuthError(Exception):
    """The API rejected the service credentials."""


class ApiResponseError(Exception):
    """The API returned an unexpected status or malformed success response."""


@dataclass(frozen=True)
class DraftCreated:
    supplier_id: UUID
    order_id: UUID
    created: bool


@dataclass(frozen=True)
class DraftRejected:
    supplier_id: UUID
    status_code: int
    detail: Any


DraftOutcome = DraftCreated | DraftRejected


def _draft_outcome(response: httpx.Response, supplier_id: UUID) -> DraftOutcome:
    status = response.status_code
    if status in (200, 201):
        try:
            data = response.json()
        except ValueError as exc:
            raise ApiResponseError("Draft response is not valid JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            raise ApiResponseError("Draft response must contain a UUID string in id")
        try:
            order_id = UUID(data["id"])
        except ValueError as exc:
            raise ApiResponseError("Draft response contains an invalid order UUID") from exc
        return DraftCreated(supplier_id, order_id, created=status == 201)

    if status == 422:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text
        logger.warning("Draft rejected for supplier %s (HTTP 422): %s", supplier_id, detail)
        return DraftRejected(supplier_id, status, detail)
    if status == 409:
        raise ApiConflict(f"Draft conflict for supplier {supplier_id} (HTTP 409): {response.text}")
    if status == 401:
        raise ApiAuthError("Draft API rejected the service token (HTTP 401)")
    raise ApiResponseError(f"Unexpected draft API status: HTTP {status}")


def create_draft(
    client: httpx.Client,
    *,
    tenant_id: UUID,
    thread_id: str,
    restaurant_id: UUID,
    currency: str,
    draft: SupplierDraft,
    max_attempts: int,
    sleep: Callable[[float], None] = time.sleep,
) -> DraftOutcome:
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")

    body = {
        "restaurant_id": str(restaurant_id),
        "supplier_id": str(draft.supplier_id),
        "currency": currency,
        "lines": [
            {"product_id": str(line.product_id), "quantity": format(line.quantity, "f")}
            for line in draft.lines
        ],
    }

    for attempt in range(max_attempts):
        token = sign_service_token(tenant_id, thread_id)
        try:
            response = client.post(
                "/api/agent/purchase-orders",
                json=body,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            if response.is_server_error:
                response.raise_for_status()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if attempt + 1 == max_attempts:
                raise ApiUnavailable(f"Draft API unavailable after {max_attempts} attempts") from exc
            sleep(0.5 * 2 ** attempt)
        else:
            return _draft_outcome(response, draft.supplier_id)

    raise AssertionError("unreachable")
