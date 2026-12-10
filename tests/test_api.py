"""HTTP API tests. IDs match docs/TEST_CASES.md."""

import pytest
from fastapi.testclient import TestClient

from restaurant_agent.api import create_app


@pytest.fixture
def client_factory(make_service):
    def _client(**kwargs) -> TestClient:
        return TestClient(create_app(make_service(**kwargs)))

    return _client


def test_tc32_get_menu(client_factory):
    with client_factory() as client:
        r = client.get("/menu")
        assert r.status_code == 200
        body = r.json()
        assert body["restaurant"] == "RAAYS FOOD INC."
        assert len(body["items"]) == 12
        assert client.get("/menu/M001").json()["name"] == "Margherita Pizza"
        assert client.get("/menu/NOPE").status_code == 404


def test_tc33_full_session_over_http(client_factory):
    with client_factory() as client:
        r = client.post("/sessions")
        assert r.status_code == 201
        start = r.json()
        assert "OCTIVIA" in start["reply"] and start["awaiting_input"] == "order"
        sid = start["session_id"]

        r = client.post(f"/sessions/{sid}/messages", json={"message": "5 farmhouse pizza"})
        body = r.json()
        assert body["status"] == "ORDER_PARTIALLY_AVAILABLE"
        assert body["awaiting_input"] == "decision"
        assert body["options"][0]["id"] == "accept_partial"

        body = client.post(f"/sessions/{sid}/messages", json={"message": "accept_partial"}).json()
        assert body["status"] == "SERVED"
        assert body["session_ended"] is True and body["awaiting_input"] is None

        view = client.get(f"/sessions/{sid}").json()
        assert [m["role"] for m in view["messages"]][:2] == ["assistant", "user"]
        assert "final_message" not in view


def test_tc34_start_session_with_first_message(client_factory):
    with client_factory() as client:
        body = client.post("/sessions", json={"message": "1 mango lassi"}).json()
        assert body["status"] == "SERVED"
        assert body["replies"][0].startswith("Welcome to RAAYS FOOD INC.")


def test_tc35_error_codes(client_factory):
    with client_factory() as client:
        assert client.post("/sessions/unknown/messages", json={"message": "hi"}).status_code == 404
        sid = client.post("/sessions").json()["session_id"]
        assert client.post(f"/sessions/{sid}/messages", json={"message": ""}).status_code == 422
        client.post(f"/sessions/{sid}/messages", json={"message": "bye"})
        assert client.post(f"/sessions/{sid}/messages", json={"message": "1 dosa"}).status_code == 409
        assert client.delete(f"/sessions/{sid}").status_code == 204
        assert client.get(f"/sessions/{sid}").status_code == 404


def test_tc36_retry_limit_redirect_and_debug(client_factory):
    with client_factory(cook=[False, False]) as client:
        sid = client.post("/sessions").json()["session_id"]
        client.post(f"/sessions/{sid}/messages", json={"message": "1 chicken biryani"})
        body = client.post(f"/sessions/{sid}/messages", json={"message": "1 masala dosa"}).json()
        assert body["status"] == "COOK_RETRY_LIMIT_REACHED"
        assert body["redirect_to_home"] is True
        dbg = client.get(f"/sessions/{sid}/debug").json()
        assert dbg["final_message"].startswith("node=cook | status=COOK_RETRY_LIMIT_REACHED")
        assert dbg["events"][-1]["node"] == "terminate"


def test_tc51_menu_cards_and_quantity_prompt_over_http(client_factory):
    with client_factory() as client:
        sid = client.post("/sessions").json()["session_id"]
        body = client.post(f"/sessions/{sid}/messages", json={"message": "show me your menu"}).json()
        assert len(body["menu_items"]) == 12 and body["quantity_prompt"] is None
        body = client.post(f"/sessions/{sid}/messages", json={"message": "select_dish:M005"}).json()
        assert body["quantity_prompt"]["max_qty"] == 2
        assert body["menu_items"] == []
        body = client.post(f"/sessions/{sid}/messages", json={"message": "2"}).json()
        assert body["status"] == "SERVED"
