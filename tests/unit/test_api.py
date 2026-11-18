"""Unit tests for the API routes (mock mode, no network)."""

from __future__ import annotations

import json
import time

SECTIONS = ["me", "identity", "compute", "jobs", "secrets", "ai", "settings", "uc", "zerotrust", "cost"]


def _wait(client, refresh_id: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    last_percent = 0
    while time.time() < deadline:
        status = client.get(f"/api/refresh/{refresh_id}").json()
        assert status["percent"] >= last_percent, "The percentage must never go down"
        last_percent = status["percent"]
        if status["state"] == "done":
            return status
        time.sleep(0.02)
    raise AssertionError("Refresh did not finish")


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["mock"] is True
    assert body["sdk_version"] == "0.152.0"
    assert body["workspace_name"] == "agency-a-prod"
    assert body["sections"] == SECTIONS
    assert body["display_time_zone"] == "UTC"
    assert [w["name"] for w in body["workspace_links"]] == ["agency-a-dev", "agency-b-prod"]


def test_workspace_links_need_https(monkeypatch):
    monkeypatch.setenv("WORKSPACE_LINKS", '[{"name": "b", "url": "https://b.example"}, {"name": "c", "url": "http://c.example"}]')
    from bricksight import config

    config.get_settings.cache_clear()
    assert config.get_settings().workspace_links == ({"name": "b", "url": "https://b.example"},)
    monkeypatch.setenv("WORKSPACE_LINKS", "not json")
    config.get_settings.cache_clear()
    assert config.get_settings().workspace_links == ()
    config.get_settings.cache_clear()


def test_refresh_reads_all_sections(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    status = _wait(client, run["refresh_id"])
    assert status["percent"] == 100
    assert [s["name"] for s in status["sections"]] == SECTIONS
    assert all(s["state"] == "done" for s in status["sections"])
    assert status["calls_done"] == status["calls_planned"] == 201


def test_cache_is_used_without_force(client):
    first = client.post("/api/refresh", params={"force": "true"}).json()
    _wait(client, first["refresh_id"])
    second = client.post("/api/refresh").json()
    assert second["state"] == "done"
    assert second["from_cache"] is True


def test_refresh_one_section(client):
    first = client.post("/api/refresh", params={"force": "true"}).json()
    _wait(client, first["refresh_id"])
    before = {s: client.get(f"/api/data/{s}").json()["read_at"] for s in SECTIONS}
    time.sleep(0.05)
    run = client.post("/api/refresh", params={"force": "true", "section": "jobs"}).json()
    status = _wait(client, run["refresh_id"])
    assert status["percent"] == 100 and all(s["state"] == "done" for s in status["sections"])
    after = {s: client.get(f"/api/data/{s}").json()["read_at"] for s in SECTIONS}
    assert after["jobs"] > before["jobs"]
    assert all(after[s] == before[s] for s in SECTIONS if s != "jobs")
    assert client.post("/api/refresh", params={"section": "nope"}).status_code == 404


def test_section_data(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    _wait(client, run["refresh_id"])
    me = client.get("/api/data/me").json()
    assert me["available"] is True
    assert me["data"]["first_name"] == "Alex"
    identity = client.get("/api/data/identity").json()["data"]
    assert len(identity["users"]) == 42
    assert client.get("/api/data/unknown").status_code == 404


def test_no_secret_values_in_responses(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    _wait(client, run["refresh_id"])
    text = json.dumps([client.get(f"/api/data/{s}").json() for s in SECTIONS]).lower()
    for word in ("secret_hash", "token_value", "password", '"value": "dapi'):
        assert word not in text


def test_mock_times_are_current(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    _wait(client, run["refresh_id"])
    tokens = client.get("/api/data/secrets").json()["data"]["tokens"]
    now_ms = time.time() * 1000
    newest = max(t["creation_time"] for t in tokens)
    assert now_ms - 30 * 86_400_000 < newest < now_ms


def test_unknown_refresh(client):
    assert client.get("/api/refresh/nope").status_code == 404


def test_workspace_label(monkeypatch):
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    monkeypatch.setenv("WORKSPACE_LABEL", "Agency A dev")
    from bricksight import api, config

    config.get_settings.cache_clear()
    assert api._workspace_name() == "Agency A dev"
    config.get_settings.cache_clear()


def test_none_means_not_set(monkeypatch):
    monkeypatch.setenv("SERVERLESS_INTERACTIVE_ID", "none")
    monkeypatch.setenv("SERVERLESS_AUTOMATED_ID", "d488e5ba-053d-3b5b-b7ab-17190c5af56a")
    from bricksight import config

    config.get_settings.cache_clear()
    settings = config.get_settings()
    config.get_settings.cache_clear()
    assert settings.serverless_interactive_id == ""
    assert settings.serverless_automated_id == "d488e5ba-053d-3b5b-b7ab-17190c5af56a"


def test_uc_reads_on_select(client):
    body = client.get("/api/uc/catalog/agency_a_prod").json()
    schemas = [s["name"] for s in body["schemas"]]
    assert "information_schema" not in schemas and "02_silver" in schemas
    kinds = {a["kind"] for a in body["assets"]}
    assert kinds == {"table", "view", "volume", "function"}

    table = client.get("/api/uc/asset", params={"kind": "table", "name": "agency_a_prod.02_silver.case_events"}).json()
    assert table["columns"] == 23 and "column_names" not in table
    assert client.get("/api/uc/asset", params={"kind": "secret", "name": "a.b.c"}).status_code == 404
    assert client.get("/api/uc/catalog/a%2Fb").status_code in (400, 404)

    versions = client.get("/api/uc/versions", params={"names": "agency_a_prod.ml.case_classifier"}).json()
    assert [v["version"] for v in versions["versions"]["agency_a_prod.ml.case_classifier"]] == [7, 6, 5, 4, 3, 2, 1]


def test_uc_section_has_no_secret_values(client):
    run = client.post("/api/refresh?section=uc").json()
    _wait(client, run["refresh_id"])
    data = client.get("/api/data/uc").json()["data"]
    assert len(data["catalogs"]) == 46 and all(c["name"] != "system" for c in data["catalogs"])
    for s in data["secrets"]:
        assert set(s) == {
            "full_name",
            "catalog",
            "schema",
            "name",
            "owner",
            "comment",
            "expire_time",
            "created_by",
            "created_time",
            "updated_time",
        }
    assert client.get("/api/health").json()["workspace_names"]["3141592653589793"] == "agency-a-prod"


def test_workspace_names_need_ids(monkeypatch):
    monkeypatch.setenv("WORKSPACE_NAMES", '{"123": "Agency A prod", "abc": "bad", "456": ""}')
    from bricksight import config

    config.get_settings.cache_clear()
    assert config.get_settings().workspace_names == (("123", "Agency A prod"),)
    config.get_settings.cache_clear()


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cache-Control"] == "no-store"
    assert '"openapi"' not in client.get("/openapi.json").text
