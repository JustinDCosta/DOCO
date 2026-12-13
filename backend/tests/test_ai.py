import json

import httpx
import pytest

from doco import worker
from doco.ai import providers

PROVIDER = {"name": "Local", "kind": "openai", "base_url": "http://ai.test/v1", "model": "m",
            "api_key": "k", "effort": "high", "is_default": True}


@pytest.fixture
def model(admin, monkeypatch):
    sent = []
    reply = {"text": json.dumps({"title": "Home insurance", "doc_type": "insurance", "tags": ["home"],
                                 "expiry_date": "2027-01-31", "doc_date": "soon", "summary": "A policy."})}

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": reply["text"]}}]})

    monkeypatch.setattr(providers, "transport", httpx.MockTransport(handler))
    admin.post("/api/providers", json=PROVIDER)
    return sent, reply


def add(client, text=b"policy wording for the flat", name="IMG_1.txt"):
    doc_id = client.post("/api/documents", files={"files": (name, text, "text/plain")}).json()[0]["id"]
    while worker.run_once():
        pass
    return client.get(f"/api/documents/{doc_id}").json()


def test_model_improves_sorting_and_bad_values_are_dropped(admin, model):
    doc = add(admin)
    assert (doc["title"], doc["doc_type"], doc["expiry_date"]) == ("Home insurance", "insurance", "2027-01-31")
    assert doc["doc_date"] is None and doc["sorted_by"] == "Local"
    assert model[0][0]["reasoning_effort"] == "high"


def test_opting_out_means_nothing_is_sent(admin, model):
    admin.patch("/api/me", json={"ai_enabled": False})
    assert add(admin)["sorted_by"] == "rules"
    assert model[0] == []
    assert admin.post("/api/ask", json={"question": "what is my policy?"}).status_code == 403


def test_ask_looks_at_one_person_and_skips_private(admin, member, model):
    add(admin, b"salary figures", "salary.txt")
    model[1]["text"] = "Found it [1]."
    model[0].clear()
    # Your own documents unless you pick someone.
    assert member.post("/api/ask", json={"question": "what is the salary?"}).json()["sources"] == []
    assert model[0] == []
    theirs = {"question": "what is the salary?", "owner": 1}
    assert len(member.post("/api/ask", json=theirs).json()["sources"]) == 1
    admin.patch("/api/documents/1", json={"private": True})
    model[0].clear()
    assert member.post("/api/ask", json=theirs).json()["sources"] == []
    assert model[0] == []


def test_saved_key_is_not_sent_to_a_new_address(admin, model):
    moved = {**PROVIDER, "base_url": "http://elsewhere.test/v1", "api_key": None}
    assert admin.put("/api/providers/1", json=moved).json()["has_key"] is False
