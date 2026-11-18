"""Run the system table SQL of the Zero Trust and Cost tabs, and the alert files, on local Spark.

The tables have the documented columns and test rows for each rule. This test needs PySpark and Java.
It is not in scripts/check.sh. Run it with:
    .venv/bin/python -m pip install pyspark==4.0.1
    .venv/bin/python -m pytest tests/sql -q
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

pyspark = pytest.importorskip("pyspark")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

from bricksight import system_sql  # noqa: E402

AUDIT = (
    "account_id STRING, workspace_id STRING, event_time TIMESTAMP, event_date DATE, source_ip_address STRING, "
    "user_identity STRUCT<email: STRING, subject_name: STRING>, service_name STRING, action_name STRING, "
    "request_params MAP<STRING, STRING>, response STRUCT<status_code: INT, error_message: STRING, result: STRING>"
)
USAGE = (
    "workspace_id STRING, usage_date DATE, sku_name STRING, usage_quantity DECIMAL(38,18), usage_end_time TIMESTAMP, "
    "billing_origin_product STRING, custom_tags MAP<STRING, STRING>, "
    "usage_metadata STRUCT<job_id: STRING, job_name: STRING, cluster_id: STRING, warehouse_id: STRING, "
    "endpoint_name: STRING, dlt_pipeline_id: STRING, app_name: STRING, notebook_path: STRING, run_count: BIGINT>, "
    "identity_metadata STRUCT<run_as: STRING, owned_by: STRING, created_by: STRING>"
)
PRICES = (
    "sku_name STRING, price_start_time TIMESTAMP, price_end_time TIMESTAMP, currency_code STRING, "
    "pricing STRUCT<default: DECIMAL(30,18), effective_list: STRUCT<default: DECIMAL(30,18)>>"
)
# Times with a time zone, so Spark does not read them as local time.
NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    from pyspark.sql import SparkSession

    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    warehouse = tmp_path_factory.mktemp("warehouse")
    s = (
        SparkSession.builder.master("local[1]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.warehouse.dir", str(warehouse))
        .getOrCreate()
    )
    s.sparkContext.setLogLevel("ERROR")
    for db in ("access", "billing"):
        s.sql(f"CREATE DATABASE IF NOT EXISTS {db}")
    s.createDataFrame(audit_rows(), AUDIT).write.mode("overwrite").saveAsTable("access.audit")
    s.createDataFrame(usage_rows(), USAGE).write.mode("overwrite").saveAsTable("billing.usage")
    s.createDataFrame(price_rows(), PRICES).write.mode("overwrite").saveAsTable("billing.list_prices")
    yield s
    s.stop()


def run(spark, sql: str, **args: str) -> list[dict]:
    """Run the SQL on the local tables: "system." is left out, values are parameters."""
    return [r.asDict() for r in spark.sql(sql.replace("system.", "").strip().rstrip(";"), args=args).collect()]


def audit_rows() -> list[tuple]:
    rows = []

    def ev(hours_ago, action, who, ip="203.0.113.1", status=200, ws="42", params=None, service="accounts"):
        t = NOW - timedelta(hours=hours_ago)
        identity = {"email": who, "subject_name": None}
        response = {"status_code": status, "error_message": None, "result": None}
        rows.append((None, ws, t, t.date(), ip, identity, service, action, params or {}, response))

    for i in range(3):
        ev(0.2 + i * 0.01, "login", "a@x", status=401)  # ZT01
    ev(0.3, "login", "a@x", status=401, ws="99")  # other workspace
    ev(0.3, "login", "System-User", status=403)  # Databricks itself
    ev(24 * 60, "samlLogin", "b@x", ip="198.51.100.1")
    ev(24 * 60 - 1, "tokenLogin", "b@x", ip="198.51.100.1")
    ev(0.5, "samlLogin", "b@x", ip="198.51.100.1")  # known IP address
    ev(0.5, "samlLogin", "b@x", ip="198.51.100.9")  # ZT02
    ev(0.6, "tokenLogin", "c@x", ip="192.0.2.50")  # ZT07
    ev(24 * 40, "login", "d@x", ip="192.0.2.60")  # first seen 40 days ago
    ev(0.1, "login", "d@x", ip="192.0.2.60")
    ev(0.4, "generateDbToken", "a@x", params={"tokenExpirationTime": "1798761600000"})  # ZT03
    ev(0.4, "generateDbToken", "System-User", params={"tokenExpirationTime": "0"})
    ev(0.2, "addPrincipalToGroup", "a@x", params={"targetGroupName": "admins", "targetUserName": "e@x"})  # ZT04
    ev(0.2, "addPrincipalToGroup", "a@x", params={"targetGroupName": "analysts", "targetUserName": "e@x"})
    grant = {"workspace_id": "42", "securable_full_name": "prod.sales"}
    ev(0.3, "updatePermissions", "a@x", ws="0", params=grant, service="unityCatalog")  # ZT05, account level
    ev(0.3, "downloadQueryResult", "a@x", params={"fileType": "csv"}, service="databrickssql")  # ZT06
    ev(0.3, "downloadQueryResult", "a@x", params={"fileType": "arrows"}, service="databrickssql")
    ev(0.3, "downloadLargeResults", "a@x", service="notebook")  # ZT06
    ev(0.2, "updateIpAccessList", "a@x")  # ZT08
    ev(24 * 45, "login", "f@x", status=401)  # older than 30 days
    return rows


def usage_rows() -> list[tuple]:
    def meta(**kw):
        keys = ["job_id", "job_name", "cluster_id", "warehouse_id", "endpoint_name", "dlt_pipeline_id", "app_name"]
        keys.append("notebook_path")
        return {**dict.fromkeys(keys), "run_count": None, **kw}

    job = meta(job_id="111", job_name="load")
    who = {"run_as": "etl-sp", "owned_by": None, "created_by": "a@x"}
    owner_b = {"run_as": None, "owned_by": "b@x", "created_by": None}
    old = NOW.replace(day=1) - timedelta(days=90)
    return [
        ("42", NOW.date(), "JOBS_SERVERLESS", Decimal(10), NOW, "JOBS", {"agency": "Agency A"}, job, who),
        ("42", NOW.date(), "JOBS_SERVERLESS", Decimal(5), NOW, "JOBS", {"agency": "Agency A"}, job, who),
        ("42", NOW.date(), "SQL_PRO", Decimal(20), NOW, "SQL", {}, meta(warehouse_id="wh9"), owner_b),
        ("99", NOW.date(), "SQL_PRO", Decimal(999), NOW, "SQL", {}, None, None),
        ("42", old.date(), "SQL_PRO", Decimal(999), old, "SQL", {}, None, None),
    ]


def price_rows() -> list[tuple]:
    def price(v):
        return {"default": Decimal(v), "effective_list": {"default": Decimal(v)}}

    old, change = NOW - timedelta(days=400), NOW.replace(day=1) - timedelta(days=60)
    return [
        ("JOBS_SERVERLESS", old, change, "USD", price("0.5")),
        ("JOBS_SERVERLESS", change, None, "USD", price("0.7")),
        ("SQL_PRO", old, None, "USD", price("0.55")),
    ]


EXPECTED = {"ZT01": 3, "ZT02": 1, "ZT03": 1, "ZT04": 1, "ZT05": 1, "ZT06": 2, "ZT07": 1, "ZT08": 1}


def test_zero_trust_events(spark):
    rows = run(spark, system_sql.ZERO_TRUST_EVENTS, ws="42")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["rule"]] = counts.get(r["rule"], 0) + 1
    assert counts == EXPECTED
    by_rule = {r["rule"]: r for r in rows}
    assert by_rule["ZT02"]["ip"] == "198.51.100.9"
    assert by_rule["ZT07"]["who"] == "c@x"
    assert by_rule["ZT03"]["detail"] == "1798761600000"
    assert by_rule["ZT04"]["detail"] == "e@x"
    assert by_rule["ZT05"]["detail"] == "prod.sales"
    assert all(int(r["event_time"]) > 0 for r in rows)


def test_zero_trust_logins(spark):
    rows = run(spark, system_sql.ZERO_TRUST_LOGINS, ws="42")
    assert sorted(r["who"] for r in rows) == ["b@x", "c@x", "d@x"]


@pytest.mark.parametrize("rule", sorted(EXPECTED))
def test_alert_file(spark, rule):
    text = (ROOT / "app" / "alerts" / "zero-trust" / f"{rule}.sql").read_text(encoding="utf-8").replace("<workspace_id>", "42")
    assert run(spark, text)[0]["hits"] == EXPECTED[rule]


def test_cost_rows(spark):
    rows = run(spark, system_sql.COST_ROWS, ws="42", k0="agency", k1="project", k2="")
    by_kind = {r["kind"]: r for r in rows}
    assert len(rows) == 2
    job, sql = by_kind["Job"], by_kind["SQL warehouse"]
    # 15 DBU at the price that was valid at the end of the usage (0.7, not 0.5).
    assert job["cost"] == pytest.approx(10.5) and job["tag_0"] == "Agency A"
    assert job["item"] == "load" and job["owner"] == "etl-sp"
    assert sql["cost"] == pytest.approx(11.0) and sql["tag_0"] is None and sql["item"] == "wh9" and sql["owner"] == "b@x"
    assert job["currency"] == "USD"
