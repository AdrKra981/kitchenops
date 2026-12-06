from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal, TypedDict
from uuid import UUID

import httpx
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, StrictBool, StringConstraints

from app.agent.api_client import DraftCreated, create_draft
from app.agent.context import build_product_contexts, fetch_order_inputs
from app.agent.proposal import ProposedLine, SupplierDraft, propose_order
from app.config import get_settings


class OrderAgentState(TypedDict):
    tenant_id: str
    restaurant_id: str
    currency: str
    as_of: str              # ISO date
    coverage_days: int
    window_days: int
    proposal: dict[str, Any] | None   # {"drafts": [...], "unorderable": [...]}
    outcomes: list[dict[str, Any]]    # one per supplier: created / existing / rejected
    decision: dict[str, Any] | None   # {"approved": bool, "decided_by": str}
    result: Literal["nothing_to_order", "needs_attention", "approved", "rejected"] | None


class ApprovalDecision(BaseModel):
    approved: StrictBool
    decided_by: Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)]


def resume_command(decision: ApprovalDecision | dict[str, Any]) -> Command:
    validated = ApprovalDecision.model_validate(decision)
    return Command(resume=validated.model_dump())


def propose(state: OrderAgentState) -> dict:
    rows = fetch_order_inputs(
        UUID(state["tenant_id"]), UUID(state["restaurant_id"]),
        as_of=date.fromisoformat(state["as_of"]), window_days=state["window_days"],
    )
    products = build_product_contexts(*rows, window_days=state["window_days"])
    proposal = propose_order(products, coverage_days=state["coverage_days"], currency=state["currency"])
    drafts = [
        {
            "supplier_id": str(draft.supplier_id),
            "lines": [
                {"product_id": str(line.product_id), "quantity": format(line.quantity, "f")}
                for line in draft.lines
            ],
        }
        for draft in proposal.drafts
    ]
    return {"proposal": {"drafts": drafts, "unorderable": [str(pid) for pid in proposal.unorderable]}}


def _supplier_draft(data: dict) -> SupplierDraft:
    return SupplierDraft(
        supplier_id=UUID(data["supplier_id"]),
        lines=tuple(
            ProposedLine(UUID(line["product_id"]), Decimal(line["quantity"]))
            for line in data["lines"]
        ),
    )


def create_drafts(state: OrderAgentState, config: RunnableConfig) -> dict:
    proposal = state["proposal"]
    if proposal is None:
        raise ValueError("A proposal is required before creating drafts")
    settings = get_settings()
    tenant_id = UUID(state["tenant_id"])
    restaurant_id = UUID(state["restaurant_id"])
    thread_id = config["configurable"]["thread_id"]
    outcomes = []
    timeout = httpx.Timeout(settings.api_timeout_seconds, connect=3.0)
    with httpx.Client(base_url=settings.api_base_url, timeout=timeout) as client:
        for data in proposal["drafts"]:
            outcome = create_draft(
                client, tenant_id=tenant_id, thread_id=thread_id, restaurant_id=restaurant_id,
                currency=state["currency"], draft=_supplier_draft(data), max_attempts=settings.api_max_attempts,
            )
            if isinstance(outcome, DraftCreated):
                outcomes.append({
                    "supplier_id": str(outcome.supplier_id),
                    "status": "created" if outcome.created else "existing",
                    "order_id": str(outcome.order_id),
                })
            else:
                outcomes.append({
                    "supplier_id": str(outcome.supplier_id),
                    "status": "rejected",
                    "detail": outcome.detail,
                })
    return {"outcomes": outcomes}


def route_after_drafts(state: OrderAgentState) -> Literal["approval", "finalize"]:
    if any(outcome["status"] in ("created", "existing") for outcome in state["outcomes"]):
        return "approval"
    return "finalize"


def approval(state: OrderAgentState) -> dict:
    proposal = state["proposal"]
    if proposal is None:
        raise ValueError("A proposal is required for approval")
    decision = interrupt({
        "drafts": [o for o in state["outcomes"] if o["status"] in ("created", "existing")],
        "rejected": [o for o in state["outcomes"] if o["status"] == "rejected"],
        "unorderable": proposal["unorderable"],
    })
    return {"decision": decision}


def finalize(state: OrderAgentState) -> dict:
    decision = state.get("decision")
    if decision is None:
        if route_after_drafts(state) == "approval":
            raise ValueError("An approval decision is required for existing or created drafts")
        proposal = state["proposal"]
        if proposal is None:
            raise ValueError("A proposal is required to finalize the run")
        if proposal["unorderable"] or any(o["status"] == "rejected" for o in state["outcomes"]):
            return {"result": "needs_attention"}
        return {"result": "nothing_to_order"}
    validated = ApprovalDecision.model_validate(decision)
    return {"result": "approved" if validated.approved else "rejected"}


def build_graph(checkpointer: BaseCheckpointSaver):
    builder = StateGraph(OrderAgentState)
    builder.add_node("propose", propose)
    builder.add_node("create_drafts", create_drafts)
    builder.add_node("approval", approval)
    builder.add_node("finalize", finalize)
    builder.add_edge(START, "propose")
    builder.add_edge("propose", "create_drafts")
    builder.add_conditional_edges("create_drafts", route_after_drafts)
    builder.add_edge("approval", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)

