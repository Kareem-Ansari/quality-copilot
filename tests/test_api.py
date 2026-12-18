from fastapi.testclient import TestClient

from app import agent, api, tools


def test_health():
    assert TestClient(api.app).get("/health").json() == {"status": "ok"}


def test_ask_returns_the_agent_result(monkeypatch):
    monkeypatch.setattr(agent, "answer", lambda question: {"question": question, "answer": "ok", "citations": []})
    r = TestClient(api.app).post("/ask", json={"question": "When is a scratch major?"})
    assert r.status_code == 200 and r.json()["answer"] == "ok"


def test_ask_rejects_an_empty_question():
    assert TestClient(api.app).post("/ask", json={"question": ""}).status_code == 422


def test_confirm_saves_a_draft_and_rejects_unknown_ids():
    draft = tools.open_ticket(title="L2, inclusion, three critical", severity="critical", defect_ids=[1])
    client = TestClient(api.app)
    assert client.post("/tickets/confirm", json={"preview_id": draft["preview_id"]}).json()["status"] == "saved"
    assert client.post("/tickets/confirm", json={"preview_id": "T-nope"}).status_code == 404
