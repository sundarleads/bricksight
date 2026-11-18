"""Unit tests for "Send alert": recipients, the alert that Bricksight makes, and the API routes. No network."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from databricks.sdk.service import sql

from bricksight import alerts, uc_sql

ROOT = Path(__file__).resolve().parents[2]
USERS = {"alex.t@agency-a.example", "raj.t@agency-a.example"}
DESTS = {"dest-secops"}


@pytest.fixture()
def warehouse(monkeypatch):
    monkeypatch.setattr(uc_sql, "warehouse_id", lambda: "wh-1")


def test_page_and_back_end_use_the_same_check_ids_and_labels():
    page = (ROOT / "frontend" / "src" / "components" / "SecurityChecks.tsx").read_text(encoding="utf-8")
    pairs = re.findall(r'id: "(SC-\d\d)", label: "([^"]+)"', page)
    assert len(pairs) == 25 == len(alerts.CHECKS)
    assert dict(pairs) == {i: v[0] for i, v in alerts.CHECKS.items()}
    watch = dict(re.findall(r'"(SC-\d\d)": "(ZT\d\d)"', page))
    assert watch == alerts.WATCH


@pytest.mark.parametrize(("check", "rule"), [("SC-99", None), (None, "ZT09"), (None, "ZT10"), (None, None)])
def test_unknown_targets_are_refused(check, rule):
    with pytest.raises(alerts.AlertError):
        alerts.target(check, rule)


def test_targets():
    assert alerts.target("SC-21", None) == {
        "id": "SC-21",
        "label": "Failed logins in the last 7 days",
        "fix": alerts.CHECKS["SC-21"][1],
        "watch": "ZT01",
    }
    assert alerts.target("SC-01", None)["watch"] is None
    assert alerts.target(None, "ZT08")["watch"] == "ZT08"


@pytest.mark.parametrize("value", ["3", "2 of 2", "Off", "$223", "1,240 EUR", "Not known", "82%", ""])
def test_good_values(value):
    assert alerts.clean_value(value) == value


@pytest.mark.parametrize("value", ["3'; DROP TABLE x", "{{x}}", "a\nb", "<b>", "x" * 41, 'say "hi"'])
def test_bad_values_are_refused(value):
    with pytest.raises(alerts.AlertError):
        alerts.clean_value(value)


def test_recipients_only_from_this_workspace():
    alerts.check_recipients(["Alex.T@agency-a.example"], ["dest-secops"], USERS, DESTS)
    with pytest.raises(alerts.AlertError, match="Pick at least one"):
        alerts.check_recipients([], [], USERS, DESTS)
    with pytest.raises(alerts.AlertError, match="Not an active user"):
        alerts.check_recipients(["someone@outside.example"], [], USERS, DESTS)
    with pytest.raises(alerts.AlertError, match="notification destination"):
        alerts.check_recipients([], ["dest-other"], USERS, DESTS)
    with pytest.raises(alerts.AlertError, match="at most"):
        alerts.check_recipients(["alex.t@agency-a.example"] * 21, [], USERS, DESTS)


def test_once_alert(warehouse):
    t = alerts.target("SC-04", None)
    now = datetime(2026, 10, 25, 23, 59, tzinfo=UTC)
    a = alerts.build_alert(
        t,
        "once",
        "2",
        "fail",
        ["alex.t@agency-a.example"],
        ["dest-secops"],
        "agency-a-prod",
        "42",
        "alex.t@agency-a.example",
        now,
    )
    assert a.query_text == "SELECT 1 AS send"  # no value from the browser in the SQL
    assert a.warehouse_id == "wh-1"
    assert a.schedule.quartz_cron_schedule == "0 1 0 26 10 ? 2026" and a.schedule.timezone_id == "UTC"
    assert a.evaluation.source.name == "send" and a.evaluation.comparison_operator == sql.ComparisonOperator.EQUAL
    assert a.evaluation.notification.retrigger_seconds == 0
    subs = a.evaluation.notification.subscriptions
    assert [(s.user_email, s.destination_id) for s in subs] == [("alex.t@agency-a.example", None), (None, "dest-secops")]
    assert a.display_name.startswith("Bricksight SC-04 Tokens with no expiry (once 2026-10-26 00:01 UTC)")
    assert a.custom_summary == "[Bricksight] agency-a-prod: Tokens with no expiry: 2"
    assert "Result: 2, needs action." in a.custom_description and "Fix: Set a maximum token lifetime" in a.custom_description
    assert "{{" not in a.custom_summary + a.custom_description


def test_watch_alert_uses_the_alert_file(warehouse):
    t = alerts.target("SC-21", None)
    a = alerts.build_alert(t, "watch", "3", "fail", [], ["dest-secops"], "agency-a-prod", "42", None)
    assert a.display_name == "ZT01 Failed logins"
    assert "system.access.audit" in a.query_text and "'42'" in a.query_text and "<workspace_id>" not in a.query_text
    assert "Rule ID" not in a.query_text and not a.query_text.endswith(";")
    assert a.schedule.quartz_cron_schedule == "0 0 * * * ?"
    assert a.evaluation.source.name == "hits" and a.evaluation.comparison_operator == sql.ComparisonOperator.GREATER_THAN


def test_watch_needs_a_rule_and_a_warehouse(monkeypatch, warehouse):
    with pytest.raises(alerts.AlertError, match="Keep watching"):
        alerts.build_alert(alerts.target("SC-01", None), "watch", "1", "fail", ["a@x"], [], "w", "42", None)
    with pytest.raises(alerts.AlertError, match="Unknown mode"):
        alerts.build_alert(alerts.target("SC-01", None), "daily", "1", "fail", ["a@x"], [], "w", "42", None)
    monkeypatch.setattr(uc_sql, "warehouse_id", lambda: "")
    with pytest.raises(alerts.AlertError, match="UC_SQL_WAREHOUSE_ID"):
        alerts.build_alert(alerts.target("SC-01", None), "once", "1", "fail", ["a@x"], [], "w", "42", None)


def test_every_rule_with_watch_has_an_alert_file():
    for rule in alerts.RULE_IDS:
        assert alerts.watch_query(rule, "42")


def test_destinations_give_no_address():
    w = MagicMock()
    w.notification_destinations.list.return_value = [
        SimpleNamespace(id="d2", display_name="Security team", destination_type=SimpleNamespace(value="EMAIL")),
        SimpleNamespace(id="d1", display_name="Platform team", destination_type=SimpleNamespace(value="SLACK")),
    ]
    assert alerts.destinations(w) == [
        {"id": "d1", "name": "Platform team", "type": "SLACK"},
        {"id": "d2", "name": "Security team", "type": "EMAIL"},
    ]


def test_existing_watch_alert():
    w = MagicMock()
    w.alerts_v2.list_alerts.return_value = [
        SimpleNamespace(display_name="ZT01 Failed logins", lifecycle_state=sql.AlertLifecycleState.ACTIVE),
        SimpleNamespace(display_name="ZT04 Old", lifecycle_state=sql.AlertLifecycleState.DELETED),
        SimpleNamespace(display_name="ZT010 other", lifecycle_state=None),
    ]
    assert alerts.existing_watch(w, "ZT01") == "ZT01 Failed logins"
    assert alerts.existing_watch(w, "ZT04") is None


# API routes in sample data mode


def _ready(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    for _ in range(200):
        if client.get(f"/api/refresh/{run['refresh_id']}").json()["state"] == "done":
            return
        time.sleep(0.02)


def test_api_recipients(client):
    _ready(client)
    body = client.get("/api/alerts/recipients").json()
    assert "alex.t@agency-a.example" in body["users"]
    assert all("@" in u for u in body["users"])
    assert {d["name"] for d in body["destinations"]} == {"Security operations", "Security team", "Platform team"}


def test_api_send_in_sample_mode(client):
    _ready(client)
    ok = client.post(
        "/api/alerts/send",
        json={"check": "SC-21", "mode": "watch", "value": "3", "result": "fail", "destinations": ["dest-secops"]},
    )
    assert ok.status_code == 200 and ok.json()["sample"] is True
    outside = client.post("/api/alerts/send", json={"check": "SC-21", "value": "3", "users": ["x@outside.example"]})
    assert outside.status_code == 400 and "Not an active user" in outside.json()["detail"]
    bad = client.post("/api/alerts/send", json={"check": "SC-21", "value": "3'; DROP", "users": ["alex.t@agency-a.example"]})
    assert bad.status_code == 400
    unknown = client.post("/api/alerts/send", json={"check": "SC-77", "users": ["alex.t@agency-a.example"]})
    assert unknown.status_code == 400


def test_api_recipients_need_the_identity_read(client):
    assert client.get("/api/alerts/recipients").status_code == 409
