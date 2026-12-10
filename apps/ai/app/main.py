import anyio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing
from datetime import date
from typing import Any
from uuid import uuid4
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from fastapi import Depends, FastAPI, HTTPException, status, Request
from fastapi.responses import StreamingResponse

from app.auth import Principal, get_public_key, require_scope
from app.chat.answer import ChatAnswer, ChatError, ChatUnavailable, answer_question, stream_answer
from app.chat.schemas import ChatRequest, ChatResponse
from app.retrieval.search import search_chunks
from app.db import fetch_stock_levels, pool
from app.agent.api_client import ApiAuthError, ApiConflict, ApiResponseError, ApiUnavailable
from app.agent.graph import ApprovalDecision, OrderAgentState, build_graph, resume_command
from app.agent.schemas import DecisionRequest, OrderRunResponse, StartOrderRunRequest
from app.config import get_settings

agent_pool = ConnectionPool(
    conninfo=get_settings().agent_database_url,
    open=False,
    kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_public_key()
    pool.open(wait=True, timeout=5)
    agent_pool.open(wait=True, timeout=5)
    checkpointer = PostgresSaver(agent_pool)
    checkpointer.setup()
    app.state.order_graph = build_graph(checkpointer)
    try:
        yield
    finally:
        pool.close()
        agent_pool.close()


app = FastAPI(title="KitchenOps AI", lifespan=lifespan)

def _sse(events: Iterator[dict]) -> Iterator[str]:
    with closing(events):
        for event in events:
            yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"

@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/stock")
def get_stock(principal: Principal = Depends(require_scope("stock:read"))) -> list[dict[str, Any]]:
    return fetch_stock_levels(principal.tenant_id)


@app.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    principal: Principal = Depends(require_scope("documents:read")),
) -> ChatAnswer:
    try:
        return answer_question(principal.tenant_id, request.question)
    except ChatUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat is temporarily unavailable. Please try again later.",
        ) from exc
    except ChatError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Chat could not provide a reliable answer.",
        ) from exc

async def _close_on_disconnect(chunks: Iterator[str], request: Request) -> AsyncIterator[str]:
    sent = 0
    try:
        while not await request.is_disconnected():
            chunk = await anyio.to_thread.run_sync(next, chunks, None)
            if chunk is None:
                break
            sent += 1
            yield chunk
    finally:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(chunks.close)

@app.post("/chat/stream", response_class=StreamingResponse)
def chat_stream(
    request: ChatRequest,
    http_request: Request,
    principal: Principal = Depends(require_scope("documents:read")),
) -> StreamingResponse:
    chunks = search_chunks(principal.tenant_id, request.question)

    events = stream_answer(request.question, chunks)
    return StreamingResponse(
        _close_on_disconnect(_sse(events), http_request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def get_order_graph(request: Request):
    return request.app.state.order_graph


def _run_response(thread_id: str, result: dict) -> OrderRunResponse:
    if interrupts := result.get("__interrupt__"):
        return OrderRunResponse(thread_id=thread_id, status="awaiting_approval", **interrupts[0].value)

    outcomes = result["outcomes"]
    proposal = result.get("proposal")
    return OrderRunResponse(
        thread_id=thread_id,
        status=result["result"],
        drafts=[o for o in outcomes if o["status"] in ("created", "existing")],
        rejected=[o for o in outcomes if o["status"] == "rejected"],
        unorderable=proposal["unorderable"] if proposal else [],
    )


def _invoke_run(thread_id, graph, config, graph_input) -> OrderRunResponse:
    try:
        result = graph.invoke(graph_input, config)
    except ApiUnavailable as exc:
        raise HTTPException(503, detail={
            "thread_id": thread_id, "message": "Purchase order API is temporarily unavailable.",
        }) from exc
    except (ApiConflict, ApiAuthError, ApiResponseError) as exc:
        raise HTTPException(502, detail="Unexpected response from the purchase order API.") from exc
    return _run_response(thread_id, result)


def _tenant_snapshot(graph, config, principal: Principal):
    snapshot = graph.get_state(config)
    if not snapshot.values or snapshot.values.get("tenant_id") != str(principal.tenant_id):
        raise HTTPException(404, detail="Order run not found.")
    return snapshot


@app.post("/agent/order-runs")
def start_order_run(
    body: StartOrderRunRequest, principal: Principal = Depends(require_scope("orders:propose")), graph=Depends(get_order_graph),
) -> OrderRunResponse:
    thread_id = str(uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    initial_state: OrderAgentState = {
        "tenant_id": str(principal.tenant_id),
        "restaurant_id": str(body.restaurant_id),
        "currency": body.currency,
        "as_of": (body.as_of or date.today()).isoformat(),
        "coverage_days": body.coverage_days,
        "window_days": body.window_days,
        "proposal": None,
        "outcomes": [],
        "decision": None,
        "result": None,
    }
    return _invoke_run(thread_id, graph, config, initial_state)


@app.post("/agent/order-runs/{thread_id}/decision")
def decide_order_run(
    thread_id: str, body: DecisionRequest, principal: Principal = Depends(require_scope("orders:approve")),
    graph=Depends(get_order_graph),
) -> OrderRunResponse:
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = _tenant_snapshot(graph, config, principal)
    if not snapshot.next:
        raise HTTPException(409, detail={
            "code": "run_finished",
            "message": "Order run has finished.",
            "result": snapshot.values.get("result"),
        })
    if snapshot.next != ("approval",) or not snapshot.interrupts:
        raise HTTPException(409, detail={"code": "not_awaiting_approval", "message": "Order run is not awaiting approval."})
    decision = ApprovalDecision(approved=body.approved, decided_by=principal.user_id)
    return _invoke_run(thread_id, graph, config, resume_command(decision))


@app.post("/agent/order-runs/{thread_id}/retry")
def retry_order_run(
    thread_id: str, principal: Principal = Depends(require_scope("orders:propose")), graph=Depends(get_order_graph),
) -> OrderRunResponse:
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = _tenant_snapshot(graph, config, principal)
    if not snapshot.next or snapshot.interrupts:
        raise HTTPException(409, detail="Order run cannot be retried in its current state.")
    return _invoke_run(thread_id, graph, config, None)
