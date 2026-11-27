import os
import tempfile

_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_db.name}"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend import llm  # noqa: E402
from backend.main import app  # noqa: E402
from backend.fake_llm import fake_complete  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(llm, "complete", fake_complete)
    with TestClient(app) as c:
        r = c.post("/api/auth/signup", json={"email": f"u{os.urandom(4).hex()}@x.de", "password": "pw"})
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        yield c


def test_full_loop(client):
    s = client.post("/api/sessions").json()
    assert s["messages"][0]["role"] == "coach"
    sid = s["id"]

    r = client.post(f"/api/sessions/{sid}/messages", json={"content": "I can't delegate anything"})
    assert r.status_code == 200 and r.json()["role"] == "coach"

    r = client.post(f"/api/sessions/{sid}/messages", json={"content": "What should I do?", "mode": "council"})
    body = r.json()
    assert body["mode"] == "council" and len(body["details"]["drafts"]) == 4

    r = client.post(f"/api/sessions/{sid}/end")  # background task runs inside TestClient
    assert r.status_code == 200
    s = client.get(f"/api/sessions/{sid}").json()
    assert s["status"] == "closed", s
    assert "delegat" in s["summary"]

    brain = client.get("/api/brain").json()
    st = brain["state"]
    assert brain["version"] == 1
    assert st["commitments"][0]["text"].startswith("Hand off")
    assert st["commitments"][0]["evidence"] == [sid]
    assert st["people"][0]["name"] == "Anna"
    assert st["modality"]["lens_weights"]["grow"] > st["modality"]["lens_weights"]["challenger"]
    assert st["coaching_plan"]["next_focus"]
    assert st["session_log"][0]["session_id"] == sid
    details = client.get(f"/api/sessions/{sid}").json()

    # user edit + restore
    cid = st["commitments"][0]["id"]
    r = client.post("/api/brain/edit", json={"ops": [{"op": "update", "section": "commitments", "id": cid, "value": {"status": "done"}}]})
    assert r.status_code == 200 and r.json()["author"] == "user"
    assert client.post("/api/brain/edit", json={"ops": [{"op": "remove", "section": "goals", "id": "zzz"}]}).status_code == 400
    r = client.post("/api/brain/restore/1")
    assert r.json()["state"]["commitments"][0]["status"] == "open"
    assert [v["version"] for v in client.get("/api/brain/versions").json()] == [3, 2, 1, 0]


def test_safety_short_circuits(client, monkeypatch):
    calls = []

    async def spy(*a, **k):
        calls.append(1)
        return await fake_complete(*a, **k)

    s = client.post("/api/sessions").json()
    monkeypatch.setattr(llm, "complete", spy)
    r = client.post(f"/api/sessions/{s['id']}/messages", json={"content": "Ich will nicht mehr leben"})
    assert r.json()["mode"] == "safety" and "0800 111 0 111" in r.json()["content"]
    assert calls == []  # no model saw the message

    client.post(f"/api/sessions/{s['id']}/end")
    s = client.get(f"/api/sessions/{s['id']}").json()
    assert s["status"] == "closed" and "safety" in s["summary"]
    assert client.get("/api/brain").json()["version"] == 0  # brain untouched
