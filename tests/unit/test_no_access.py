"""Negative paths: each kind of missing access gives a plain reason that names the access to ask for."""

from __future__ import annotations

import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied, Unauthenticated

from bricksight import config, runner
from bricksight.readers import system_common
from bricksight.safe import NO_CONSENT, SqlReadError, reason_for, scope_hint

# Reason texts


def test_scope_error_names_the_scope_and_who_adds_it():
    text = reason_for(PermissionDenied("Provided OAuth token does not have required scopes: sql, catalog.tables"))
    assert text.startswith("Your user token has no sql, catalog.tables scope. Ask a workspace admin")
    assert "give consent" in text
    assert scope_hint("User does not have USE CATALOG on catalog system") is None


def test_other_reasons():
    assert reason_for(PermissionDenied("User does not have USE CATALOG on catalog x")).startswith(
        "No permission for this read: User does not have USE CATALOG"
    )
    assert "Open the app again" in reason_for(Unauthenticated("Invalid access token"))
    assert reason_for(NotFound("nope")) == "Not found on this workspace"
    assert reason_for(PermissionError(NO_CONSENT)) == NO_CONSENT


def test_read_table_maps_each_failure(monkeypatch):
    ctx = SimpleNamespace(call=lambda fn, *a, **k: fn(*a, **k))

    def fail(err):
        def query(*a, **k):
            raise err

        monkeypatch.setattr(system_common.uc_sql, "query", query)
        with pytest.raises(PermissionError) as got:
            system_common.read_table(ctx, MagicMock(), "SELECT 1", "system.access.audit", "system.access", "zero_trust")
        return str(got.value)

    grant = fail(SqlReadError("SQL read failed: [INSUFFICIENT_PERMISSIONS] User does not have USE SCHEMA"))
    assert grant.startswith("No access to system.access.audit. Ask a metastore admin for USE CATALOG on system")
    assert fail(PermissionDenied("You do not have permission to use the SQL warehouse")) == system_common.NO_WAREHOUSE_ACCESS
    assert "no sql scope" in fail(PermissionDenied("Provided OAuth token does not have required scopes: sql"))
    assert "warehouse of Bricksight is not found" in fail(NotFound("warehouse x"))
    # A failure that is not about access keeps its own text.
    monkeypatch.setattr(system_common.uc_sql, "query", lambda *a, **k: (_ for _ in ()).throw(SqlReadError("timeout")))
    with pytest.raises(SqlReadError):
        system_common.read_table(ctx, MagicMock(), "SELECT 1", "t", "s", "zero_trust")


def test_no_warehouse_and_no_token(monkeypatch):
    monkeypatch.setattr(system_common.uc_sql, "enabled", lambda: False)
    with pytest.raises(PermissionError, match="Ask a workspace admin to run the deploy script"):
        system_common.need_warehouse()
    ctx = SimpleNamespace(run=SimpleNamespace(user_token=None))
    with pytest.raises(PermissionError) as got:
        system_common.reader_client(ctx, "a@agency-a.example")
    assert str(got.value) == NO_CONSENT


def test_mock_fail_is_read_only_in_sample_mode(monkeypatch):
    monkeypatch.setenv("MOCK_FAIL", "cost:grant, identity:admin,bad")
    monkeypatch.setenv("USE_MOCK_DATA", "false")
    config.get_settings.cache_clear()
    assert config.get_settings().mock_fail == ()
    monkeypatch.setenv("USE_MOCK_DATA", "true")
    config.get_settings.cache_clear()
    assert config.get_settings().mock_fail == (("cost", "grant"), ("identity", "admin"))
    config.get_settings.cache_clear()


# The whole app in sample data mode, with failures on request


@pytest.fixture()
def failing(monkeypatch):
    """A test client where some sections and the alert calls fail as on a workspace with no access."""

    def make(spec: str):
        monkeypatch.setenv("MOCK_FAIL", spec)
        monkeypatch.setenv("USE_MOCK_DATA", "true")
        monkeypatch.setenv("MOCK_DELAY_SECONDS", "0")
        monkeypatch.setenv("DEV_USER_EMAIL", "alex.t@agency-a.example")
        config.get_settings.cache_clear()
        runner._manager = None
        from fastapi.testclient import TestClient

        from bricksight.api import create_app

        return TestClient(create_app())

    yield make
    config.get_settings.cache_clear()
    runner._manager = None


def _refresh(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    for _ in range(300):
        state = client.get(f"/api/refresh/{run['refresh_id']}").json()
        if state["state"] == "done":
            return {s["name"]: s for s in state["sections"]}
        time.sleep(0.02)
    raise AssertionError("The refresh did not finish")


EXPECTED = {
    "identity:admin": ("identity", "No permission for this read: Only workspace admins"),
    "uc:token": ("uc", "The app did not get your user token"),
    "uc:scope": ("uc", "Your user token has no sql scope"),
    "zerotrust:grant": ("zerotrust", "No access to system.access.audit. Ask a metastore admin"),
    "cost:grant": ("cost", "USE SCHEMA and SELECT on system.billing"),
    "cost:warehouse": ("cost", "the SQL warehouse of Bricksight is not set"),
    "zerotrust:warehouse_access": ("zerotrust", "CAN USE on the warehouse"),
    "jobs:signin": ("jobs", "The app could not sign in"),
    "compute:timeout": ("compute", "did not answer in time"),
}


@pytest.mark.parametrize("spec", list(EXPECTED))
def test_each_failure_reaches_the_page_with_its_reason(failing, spec):
    section, words = EXPECTED[spec]
    with failing(spec) as client:
        states = _refresh(client)
        assert states[section]["state"] == "failed" and words in states[section]["reason"]
        # The other sections are still read.
        assert all(s["state"] == "done" for name, s in states.items() if name != section)
        body = client.get(f"/api/data/{section}").json()
        assert body["available"] is False and words in body["reason"]
        assert "Traceback" not in body["reason"] and "ReqId" not in body["reason"]


def test_send_alert_negative_paths(failing):
    with failing("identity:admin") as client:
        _refresh(client)
        recipients = client.get("/api/alerts/recipients")
        assert recipients.status_code == 409 and "user list of the Identity tab" in recipients.json()["detail"]
    with failing("destinations:admin") as client:
        _refresh(client)
        body = client.get("/api/alerts/recipients").json()
        assert body["destinations"] == [] and "Only workspace admins" in body["notes"]["destinations"]
        to_dest = client.post("/api/alerts/send", json={"check": "SC-21", "value": "3", "destinations": ["dest-secops"]})
        assert to_dest.status_code == 502 and "notification destinations were not read" in to_dest.json()["detail"]
        # Users only still works.
        ok = client.post("/api/alerts/send", json={"check": "SC-21", "value": "3", "users": ["alex.t@agency-a.example"]})
        assert ok.status_code == 200
    with failing("send:admin") as client:
        _refresh(client)
        denied = client.post("/api/alerts/send", json={"check": "SC-04", "value": "2", "users": ["alex.t@agency-a.example"]})
        assert denied.status_code == 403 and "CAN USE on the SQL warehouse" in denied.json()["detail"]
    with failing("send:scope") as client:
        _refresh(client)
        scope = client.post("/api/alerts/send", json={"check": "SC-04", "value": "2", "users": ["alex.t@agency-a.example"]})
        assert scope.status_code == 403 and "no sql scope" in scope.json()["detail"]
    with failing("") as client:
        _refresh(client)
        watch = client.post(
            "/api/alerts/send", json={"check": "SC-01", "mode": "watch", "value": "1", "users": ["alex.t@agency-a.example"]}
        )
        assert watch.status_code == 400 and "Keep watching" in watch.json()["detail"]
        mode = client.post("/api/alerts/send", json={"check": "SC-01", "mode": "daily", "users": ["alex.t@agency-a.example"]})
        assert mode.status_code == 400
        nobody = client.post("/api/alerts/send", json={"check": "SC-01", "value": "1"})
        assert nobody.status_code == 400 and "Pick at least one" in nobody.json()["detail"]
        many = client.post("/api/alerts/send", json={"check": "SC-01", "users": ["alex.t@agency-a.example"] * 22})
        assert many.status_code == 422  # More than the list limit: FastAPI refuses it.


def test_unknown_section_and_bad_names(failing):
    with failing("") as client:
        assert client.get("/api/data/nothing").status_code == 404
        assert client.get("/api/uc/catalog/a%2Fb").status_code in (400, 404)
        assert client.get("/api/uc/asset", params={"kind": "bad", "name": "x"}).status_code == 404
        assert client.get("/api/nothing").status_code == 404
