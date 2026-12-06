import sys, os
from typing import Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.config import get_settings

THREAD_ID = "order-restart-test"

class State(TypedDict):
    items: list[str]
    approved: bool | None


def propose(state: State) -> dict:
    print("propose: start")
    return {"items": ["tomatoes", "basil", "mozzarella"]}


def approval(state: State) -> dict:
    print("approval: start")
    decision = interrupt(state["items"])
    print("approval: after interrupt, decision =", decision)
    return {"approved": decision}


def route_after_approval(state: State) -> Literal["finalize", "reject"]:
    return "finalize" if state["approved"] else "reject"


def finalize(state: State) -> dict:
    print("Order approved:", state["approved"])
    return {}


def reject(state: State) -> dict:
    print("Order rejected")
    return {}


builder = StateGraph(State)
builder.add_node("propose", propose)
builder.add_node("approval", approval)
builder.add_node("finalize", finalize)
builder.add_node("reject", reject)
builder.add_edge(START, "propose")
builder.add_edge("propose", "approval")
builder.add_conditional_edges("approval", route_after_approval)
builder.add_edge("finalize", END)
builder.add_edge("reject", END)


def invoke_graph(graph_input: State | Command) -> dict:
    config = {"configurable": {"thread_id": THREAD_ID}}
    with PostgresSaver.from_conn_string(get_settings().agent_database_url) as checkpointer:
        checkpointer.setup()
        graph = builder.compile(checkpointer=checkpointer)
        return graph.invoke(graph_input, config)


def start() -> None:
    result = invoke_graph({"items": [], "approved": None})
    print("paused with:", result.get("__interrupt__"))


def resume(decision: bool) -> None:
    result = invoke_graph(Command(resume=decision))
    print("finished with state:", result)


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "start":
        start()
    elif step == "resume":
        resume(True)
    else:
        print("usage: python -m scripts.try_langgraph start|resume")
