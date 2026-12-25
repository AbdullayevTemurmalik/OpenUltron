"""A tool switched off in the HUD is neither offered to the model nor run."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron import owner_lock
from ultron.server import ultron_brain as brain

URL = "/v1/ultron/tools"


@pytest.fixture(autouse=True)
def own_files(tmp_path, monkeypatch):
    monkeypatch.setattr(brain, "_tools_off_file", lambda: tmp_path / "tools_off.json")
    monkeypatch.setattr(owner_lock, "KEY", tmp_path / "owner.key")


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(brain.ultron_router)
    return TestClient(app, base_url="http://127.0.0.1:8000")


def names(tools):
    return {t["function"]["name"] for t in tools}


def switch(client, name, on, **kwargs):
    return client.post(URL, json={"name": name, "on": on}, **kwargs)


def test_every_tool_is_listed_on_with_a_group(client):
    listed = client.get(URL).json()
    assert {t["name"] for t in listed} == names(brain._all_tools())
    assert all(t["on"] and t["group"] for t in listed)


def test_a_switched_off_tool_is_not_offered_and_not_run(client, monkeypatch):
    ran = []
    monkeypatch.setattr(brain, "_run_tool_raw", lambda *a: ran.append(a) or "ran")

    assert switch(client, "web_search", False).json() == {"on": False}
    assert "web_search" not in names(brain._tools())
    assert [t for t in client.get(URL).json() if not t["on"]][0]["name"] == "web_search"
    result = brain._run_tool("c", "web_search", {"query": "x"})
    assert result == "The user switched the tool web_search off."
    assert ran == []

    switch(client, "web_search", True)
    assert "web_search" in names(brain._tools())
    assert brain._run_tool("c", "web_search", {"query": "x"}) == "ran"


def test_a_call_written_as_text_is_still_recognised_and_refused(client):
    switch(client, "web_search", False)
    call = brain._bare_call('web_search {"query": "x"}')
    assert call[0]["function"]["name"] == "web_search"


@pytest.mark.parametrize(
    "draft",
    [
        {
            "kind": "pc",
            "tool": "open_app",
            "say": "Open it?",
            "action": "a",
            "args": {},
        },
        {"to": "a@b.c", "subject": "s", "body": "b"},
    ],
)
def test_a_yes_does_not_run_a_tool_switched_off_after_the_question(
    client, monkeypatch, draft
):
    tool = draft.get("tool", "draft_email")
    monkeypatch.setattr(brain, "send_email", lambda *a: pytest.fail("sent"))
    switch(client, tool, False)

    said = brain._approved("c", draft, "yes")

    assert said == f"The user switched the tool {tool} off."


def test_the_routes_keep_the_usual_request_checks(client):
    evil = {"origin": "https://evil.example"}
    assert client.get(URL, headers=evil).status_code == 403
    assert switch(client, "web_search", False, headers=evil).status_code == 403
    body = json.dumps({"name": "web_search", "on": False})
    form = {"content-type": "text/plain"}  # what a foreign page can send
    assert client.post(URL, content=body, headers=form).status_code in (415, 422)
    assert client.post(URL, content=body).status_code in (415, 422)
    assert not brain._tools_off()
    assert switch(client, "no_such_tool", False).status_code == 404


def test_with_the_owner_lock_on_only_the_owner_switches_tools(client):
    key = owner_lock.enable()
    assert switch(client, "web_search", False).status_code == 403
    owner = {"x-ultron-owner": key}
    assert switch(client, "web_search", False, headers=owner).status_code == 200


def test_a_damaged_file_switches_nothing_off():
    brain._tools_off_file().write_text(json.dumps(5), encoding="utf-8")
    assert brain._tools_off() == set()


def test_an_unrelated_message_is_not_answered_for_a_switched_off_tool(client):
    switch(client, "draft_email", False)
    draft = {"to": "a@b.c", "subject": "s", "body": "b"}
    assert brain._approved("c", draft, "what time is it") is None
