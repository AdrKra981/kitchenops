from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from app.agent import graph as agent_graph
from app.agent.api_client import ApiUnavailable, DraftCreated
from app.main import app, get_order_graph


def test_failed_run_can_be_retried_and_decided_only_by_its_tenant(monkeypatch, rsa_keys, make_token):
    tenant, other_tenant, restaurant, product, supplier, order = [uuid4() for _ in range(6)]
    graph = agent_graph.build_graph(InMemorySaver())
    monkeypatch.setitem(app.dependency_overrides, get_order_graph, lambda: graph)
    monkeypatch.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
    rows = (
        [{"product_id": product, "total_usage": Decimal(28)}], [],
        [{"product_id": product, "supplier_id": supplier, "price": Decimal(1), "currency": "EUR"}],
    )
    monkeypatch.setattr(agent_graph, "fetch_order_inputs", lambda *args, **kwargs: rows)
    calls = []

    def create_draft(client, **kwargs):
        calls.append(kwargs["thread_id"])
        if len(calls) == 1:
            raise ApiUnavailable("timeout")
        return DraftCreated(supplier, order, created=False)

    monkeypatch.setattr(agent_graph, "create_draft", create_draft)
    http = TestClient(app)
    root = "/agent/order-runs"
    headers = {"Authorization": f"Bearer {make_token(tenant, sub='manager')}"}
    foreign = {"Authorization": f"Bearer {make_token(other_tenant)}"}
    body = {"restaurant_id": str(restaurant), "tenant_id": str(other_tenant)}
    assert http.post(root, json=body).status_code == 401
    response = http.post(root, headers=headers, json=body)
    assert response.status_code == 503
    thread_id = response.json()["detail"]["thread_id"]
    run = f"{root}/{thread_id}"
    decision = {"approved": False, "decided_by": "body"}

    for action, payload in [("retry", None), ("decision", decision)]:
        hidden = http.post(f"{run}/{action}", headers=foreign, json=payload)
        missing = http.post(f"{root}/{uuid4()}/{action}", headers=headers, json=payload)
        assert hidden.status_code == missing.status_code == 404
        assert hidden.json() == missing.json()
    blocked = http.post(f"{run}/decision", headers=headers, json=decision)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "not_awaiting_approval"
    resumed = http.post(f"{run}/retry", headers=headers)
    assert resumed.status_code == 200
    assert resumed.json() == {
        "thread_id": thread_id, "status": "awaiting_approval",
        "drafts": [{"supplier_id": str(supplier), "status": "existing", "order_id": str(order)}],
        "rejected": [], "unorderable": [],
    }
    assert http.post(f"{run}/retry", headers=headers).status_code == 409
    assert http.post(f"{run}/decision", headers=headers, json={"approved": "false"}).status_code == 422
    finished = http.post(f"{run}/decision", headers=headers, json=decision)
    assert finished.status_code == 200 and finished.json()["status"] == "rejected"
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    assert snapshot.values["decision"] == {"approved": False, "decided_by": "manager"}
    finished_again = http.post(f"{run}/decision", headers=headers, json=decision)
    assert finished_again.status_code == 409
    assert finished_again.json()["detail"]["code"] == "run_finished"
    assert http.post(f"{run}/retry", headers=headers).status_code == 409
    assert calls == [thread_id, thread_id]
