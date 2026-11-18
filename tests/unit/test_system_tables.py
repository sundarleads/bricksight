"""Unit tests for the Zero Trust and Cost sections (system tables, read as the user). No network."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from databricks.sdk.service import sql as dbsql

from bricksight import config, system_sql, uc_sql
from bricksight.readers import cost, system_common, zero_trust
from bricksight.safe import SqlReadError, reason_for

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def ctx():
    from bricksight.progress import ReadContext, RefreshRun

    run = RefreshRun(user_key="t", force=True, plan_hint={})
    return lambda section: ReadContext(run, section, lambda fn, items: [fn(i) for i in items])


@pytest.fixture()
def app_client(monkeypatch):
    """The app service principal client, with the workspace ID 42 and no alerts."""
    w = MagicMock()
    w.get_workspace_id.return_value = 42
    w.alerts_v2.list_alerts.return_value = []
    w.notification_destinations.list.return_value = []
    monkeypatch.setattr(system_common, "get_client", lambda: w)
    monkeypatch.setattr(zero_trust, "get_client", lambda: w)
    monkeypatch.setattr(uc_sql, "warehouse_id", lambda: "wh-1")
    return w


def fake_query(answers: dict[str, list[dict] | Exception]):
    """uc_sql.query stand-in: the answer depends on a word in the statement. Records the calls."""
    calls = []

    def run(u, statement, section="unity_catalog", **params):
        calls.append({"statement": statement, "section": section, "params": params})
        for word, answer in answers.items():
            if word in statement:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return []

    run.calls = calls  # type: ignore[attr-defined]
    return run


# SQL text


@pytest.mark.parametrize("statement", [system_sql.ZERO_TRUST_EVENTS, system_sql.ZERO_TRUST_LOGINS, system_sql.COST_ROWS])
def test_system_sql_reads_only_and_uses_parameters(statement):
    text = statement.upper()
    for word in ("INSERT ", "UPDATE ", "DELETE ", "MERGE ", "GRANT ", "DROP ", "CREATE "):
        assert word not in text
    assert ":ws" in statement


def test_cost_sql_uses_the_documented_price_join():
    assert "pricing.effective_list.default" in system_sql.COST_ROWS
    assert "p.sku_name = k.sku_name" in system_sql.COST_ROWS
    for slot in (":k0", ":k1", ":k2"):
        assert f"custom_tags[{slot}]" in system_sql.COST_ROWS


def test_query_tags_name_the_section():
    u = MagicMock()
    u.statement_execution.execute_statement.return_value = dbsql.StatementResponse(
        statement_id="s",
        status=dbsql.StatementStatus(state=dbsql.StatementState.SUCCEEDED),
        manifest=dbsql.ResultManifest(schema=dbsql.ResultSchema(columns=[]), total_chunk_count=1),
        result=dbsql.ResultData(data_array=[]),
    )
    uc_sql.query(u, "SELECT 1", section="zero_trust", ws="42")
    kwargs = u.statement_execution.execute_statement.call_args.kwargs
    assert {(t.key, t.value) for t in kwargs["query_tags"]} == {("app", "bricksight"), ("section", "zero_trust")}
    assert [(p.name, p.value) for p in kwargs["parameters"]] == [("ws", "42")]


# Zero Trust


def test_zero_trust_rows_and_alerts(monkeypatch, ctx, app_client):
    now = int(time.time() * 1000)
    q = fake_query(
        {
            "row_number": [
                {
                    "rule": "ZT01",
                    "event_time": str(now),
                    "who": "a@agency-a.example",
                    "ip": "203.0.113.1",
                    "action": "login",
                    "detail": "401",
                },
                {
                    "rule": "ZT03",
                    "event_time": str(now),
                    "who": "b@agency-a.example",
                    "ip": None,
                    "action": "generateDbToken",
                    "detail": "0",
                },
            ],
            "GROUP BY 1": [{"who": "a@agency-a.example", "last_login": str(now)}],
        }
    )
    monkeypatch.setattr(uc_sql, "query", q)
    sub = SimpleNamespace(user_email=None, destination_id="d1")
    app_client.notification_destinations.list.return_value = [SimpleNamespace(id="d1", display_name="Security operations")]
    app_client.alerts_v2.list_alerts.return_value = [
        SimpleNamespace(
            display_name="ZT01 Failed logins",
            lifecycle_state=dbsql.AlertLifecycleState.ACTIVE,
            evaluation=SimpleNamespace(
                state=dbsql.AlertEvaluationState.TRIGGERED, notification=SimpleNamespace(subscriptions=[sub])
            ),
            schedule=SimpleNamespace(pause_status=dbsql.SchedulePauseStatus.UNPAUSED, quartz_cron_schedule="0 0 * * * ?"),
            effective_run_as=SimpleNamespace(user_name="alex.t@agency-a.example", service_principal_name=None),
            run_as=None,
            run_as_user_name=None,
            owner_user_name="alex.t@agency-a.example",
        ),
        SimpleNamespace(display_name="Daily sales", lifecycle_state=None, evaluation=None, schedule=None),
        SimpleNamespace(
            display_name="ZT04 Old", lifecycle_state=dbsql.AlertLifecycleState.DELETED, evaluation=None, schedule=None
        ),
    ]
    out = zero_trust.read_zerotrust(ctx("zerotrust"), None)
    assert out["workspace_id"] == "42"
    assert [r["id"] for r in out["rules"]] == [f"ZT0{i}" for i in range(1, 10)]
    assert out["events"][0]["detail"] == "Status 401" and out["events"][0]["event_time"] == now
    assert out["events"][1]["detail"] == "No expiry"
    assert out["logins"] == [{"user": "a@agency-a.example", "last_login_time": now}]
    assert len(out["alerts"]) == 1
    alert = out["alerts"][0]
    assert alert["rule"] == "ZT01" and alert["state"] == "TRIGGERED" and alert["paused"] is False
    assert alert["sends_to"] == ["Security operations"] and alert["run_as"] == "alex.t@agency-a.example"
    # Every read is a parameter, in the zero_trust query tag.
    assert all(c["params"] == {"ws": "42"} and c["section"] == "zero_trust" for c in q.calls)


def test_zero_trust_names_the_grant_when_access_is_missing(monkeypatch, ctx, app_client):
    monkeypatch.setattr(
        uc_sql, "query", fake_query({"row_number": SqlReadError("SQL read failed: [INSUFFICIENT_PERMISSIONS] no USE SCHEMA")})
    )
    with pytest.raises(PermissionError) as err:
        zero_trust.read_zerotrust(ctx("zerotrust"), None)
    text = reason_for(err.value)
    assert "system.access.audit" in text and "USE CATALOG on system" in text and "SELECT on system.access" in text


def test_zero_trust_keeps_the_events_when_logins_and_alerts_fail(monkeypatch, ctx, app_client):
    monkeypatch.setattr(uc_sql, "query", fake_query({"GROUP BY 1": SqlReadError("SQL read failed: timeout"), "row_number": []}))
    app_client.alerts_v2.list_alerts.side_effect = RuntimeError("boom")
    out = zero_trust.read_zerotrust(ctx("zerotrust"), None)
    assert out["events"] == [] and out["logins"] is None and out["alerts"] is None
    assert set(out["notes"]) == {"logins", "alerts"}


def test_no_warehouse_means_a_plain_reason(monkeypatch, ctx):
    monkeypatch.setattr(uc_sql, "warehouse_id", lambda: "")
    with pytest.raises(PermissionError) as err:
        cost.read_cost(ctx("cost"), None)
    assert "UC_SQL_WAREHOUSE_ID" in str(err.value)


def test_user_token_is_needed_in_the_app(ctx):
    with pytest.raises(PermissionError):
        system_common.reader_client(ctx("cost"), "alex.t@agency-a.example")


@pytest.mark.parametrize(
    ("value", "text"),
    [(None, "No expiry"), ("0", "No expiry"), ("-1", "No expiry"), ("1798761600000", "Expires 2027-01-01"), ("x", "No expiry")],
)
def test_token_expiry(value, text):
    assert zero_trust.token_expiry(value) == text


def test_alert_files_match_the_rules():
    files = sorted(p.stem for p in (ROOT / "app" / "alerts" / "zero-trust").glob("*.sql"))
    assert files == [r["id"] for r in zero_trust.RULES if r["id"] != "ZT09"]
    for name in files:
        text = (ROOT / "app" / "alerts" / "zero-trust" / f"{name}.sql").read_text(encoding="utf-8")
        assert f"Rule ID:  {name}" in text and "Severity:" in text and "Fix:" in text
        assert "<workspace_id>" in text and "SELECT count(*) AS hits" in text


# Cost


def test_cost_rows_use_the_tag_keys(monkeypatch, ctx, app_client):
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(cost_tag_keys=("agency", "project")))
    monkeypatch.setattr(cost, "get_settings", lambda: SimpleNamespace(cost_tag_keys=("agency", "project")))
    q = fake_query(
        {
            "billing.usage": [
                {
                    "month": "2026-10",
                    "product": "JOBS",
                    "tag_0": "Agency A",
                    "tag_1": "permits",
                    "tag_2": None,
                    "kind": "Job",
                    "item": "load",
                    "owner": "etl-sp",
                    "cost": "12.345",
                    "currency": "USD",
                },
                {
                    "month": "2026-10",
                    "product": None,
                    "tag_0": None,
                    "tag_1": None,
                    "tag_2": None,
                    "kind": None,
                    "item": None,
                    "owner": None,
                    "cost": None,
                    "currency": "USD",
                },
            ]
        }
    )
    monkeypatch.setattr(uc_sql, "query", q)
    out = cost.read_cost(ctx("cost"), None)
    assert out["tag_keys"] == ["agency", "project"] and out["currency"] == "USD"
    assert out["rows"][0]["tags"] == {"agency": "Agency A", "project": "permits"} and out["rows"][0]["cost"] == 12.35
    assert out["rows"][1] == {
        "month": "2026-10",
        "product": "Other",
        "tags": {"agency": None, "project": None},
        "kind": "Other",
        "item": None,
        "owner": None,
        "cost": 0.0,
    }
    assert q.calls[0]["params"] == {"ws": "42", "k0": "agency", "k1": "project", "k2": ""}
    assert q.calls[0]["section"] == "cost"


def test_months():
    assert cost.months(datetime(2026, 10, 25, tzinfo=UTC)) == ["2026-10", "2026-09"]
    assert cost.months(datetime(2027, 1, 3, tzinfo=UTC)) == ["2027-01", "2026-12"]


@pytest.mark.parametrize(
    ("raw", "keys"),
    [
        ("", ("agency", "project", "cost_centre")),
        ("agency", ("agency",)),
        ("team, agency ,team", ("team", "agency")),
        ("a,b,c,d", ("a", "b", "c")),
        ("bad'key,ok", ("ok",)),
    ],
)
def test_cost_tag_keys(raw, keys):
    assert config._tag_keys(raw) == keys


# Mock mode


def test_mock_sections(client):
    run = client.post("/api/refresh", params={"force": "true"}).json()
    for _ in range(200):
        if client.get(f"/api/refresh/{run['refresh_id']}").json()["state"] == "done":
            break
        time.sleep(0.02)
    zt = client.get("/api/data/zerotrust").json()["data"]
    assert len(zt["rules"]) == 9 and zt["events"] and zt["logins"]
    assert all(re.fullmatch(r"ZT0[1-8]", e["rule"]) for e in zt["events"])
    data = client.get("/api/data/cost").json()["data"]
    october = [r for r in data["rows"] if r["month"] == "2026-10"]
    assert round(sum(r["cost"] for r in october)) == 1240
    assert round(sum(r["cost"] for r in october if not r["tags"]["agency"])) == 223
