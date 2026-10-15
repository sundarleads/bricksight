"""Unit tests for the SQL warehouse reads of the Unity Catalog tab (no network)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from databricks.sdk.errors import PermissionDenied
from databricks.sdk.service import catalog
from databricks.sdk.service import sql as dbsql

from bricksight import uc_sql
from bricksight.safe import SqlReadError, reason_for


def answer(columns: list[str], rows: list[list[str | None]], state=dbsql.StatementState.SUCCEEDED, error: str = ""):
    return dbsql.StatementResponse(
        statement_id="st-1",
        status=dbsql.StatementStatus(state=state, error=dbsql.ServiceError(message=error) if error else None),
        manifest=dbsql.ResultManifest(
            schema=dbsql.ResultSchema(columns=[dbsql.ColumnInfo(name=c) for c in columns]), total_chunk_count=1
        ),
        result=dbsql.ResultData(data_array=rows),
    )


@pytest.fixture()
def ctx():
    from bricksight.progress import ReadContext, RefreshRun

    run = RefreshRun(user_key="t", force=True, plan_hint={})
    return lambda section: ReadContext(run, section, lambda fn, items: [fn(i) for i in items])


@pytest.fixture
def warehouse(monkeypatch):
    monkeypatch.setattr(uc_sql, "warehouse_id", lambda: "wh-1")


def test_query_returns_rows_and_passes_values_as_parameters(warehouse):
    u = MagicMock()
    u.statement_execution.execute_statement.return_value = answer(["VOLUME_NAME", "VOLUME_TYPE"], [["raw", "MANAGED"]])
    rows = uc_sql.query(u, "SELECT volume_name, volume_type FROM x WHERE volume_catalog = :catalog", catalog="prod")
    assert rows == [{"volume_name": "raw", "volume_type": "MANAGED"}]
    kwargs = u.statement_execution.execute_statement.call_args.kwargs
    assert kwargs["warehouse_id"] == "wh-1"
    assert kwargs["parameters"][0].name == "catalog" and kwargs["parameters"][0].value == "prod"
    assert "prod" not in kwargs["statement"]  # the value is a parameter, not SQL text
    assert {(t.key, t.value) for t in kwargs["query_tags"]} == {("app", "bricksight"), ("section", "unity_catalog")}


def test_query_failure_gives_a_plain_reason(warehouse):
    u = MagicMock()
    u.statement_execution.execute_statement.return_value = answer(
        [], [], state=dbsql.StatementState.FAILED, error="[INSUFFICIENT_PERMISSIONS] no USE CATALOG"
    )
    with pytest.raises(SqlReadError) as err:
        uc_sql.query(u, "SELECT 1")
    assert reason_for(err.value).startswith("SQL read failed: [INSUFFICIENT_PERMISSIONS]")


def test_grants_use_the_api_privilege_names(warehouse):
    u = MagicMock()
    u.statement_execution.execute_statement.return_value = answer(
        ["grantee", "catalog_name", "privilege_type"],
        [["analysts", "prod", "USE CATALOG"], ["analysts", "prod", "SELECT"], ["data-eng", "dev", "ALL PRIVILEGES"]],
    )
    out = uc_sql.catalog_grants(u)
    assert out["prod"] == [{"principal": "analysts", "privileges": ["SELECT", "USE_CATALOG"]}]
    assert out["dev"] == [{"principal": "data-eng", "privileges": ["ALL_PRIVILEGES"]}]


def test_function_detail_never_reads_the_body(warehouse):
    u = MagicMock()
    u.statement_execution.execute_statement.side_effect = [
        answer(
            [
                "routine_body",
                "external_language",
                "data_type",
                "full_data_type",
                "is_deterministic",
                "security_type",
                "sql_data_access",
                "comment",
                "created",
                "created_by",
                "last_altered",
            ],
            [
                [
                    "SQL",
                    None,
                    "STRING",
                    "STRING",
                    "YES",
                    "DEFINER",
                    "CONTAINS SQL",
                    None,
                    "2026-07-17T09:12:00.000Z",
                    "a@agency-a.example",
                    None,
                ]
            ],
        ),
        answer(["parameter_name", "full_data_type", "ordinal_position"], [["x", "INT", "1"]]),
    ]
    out = uc_sql.function_detail(u, "prod.gold.mask_email")
    statements = " ".join(c.kwargs["statement"] for c in u.statement_execution.execute_statement.call_args_list)
    assert "routine_definition" not in statements.lower() and "select *" not in statements.lower()
    assert out["parameters"] == [{"name": "x", "type": "INT"}] and out["sub"] == "SQL"
    assert out["created_time"] == 1784279520000


def test_read_uc_uses_sql_for_grants_and_metastore(monkeypatch, ctx, warehouse):
    from bricksight.readers import uc

    u = MagicMock()
    u.current_user.me.return_value = MagicMock(user_name="a@agency-a.example")
    u.catalogs.list.side_effect = lambda **_: iter(
        [catalog.CatalogInfo(name="prod", owner="data-platform", isolation_mode=catalog.CatalogIsolationMode.ISOLATED)]
    )
    u.schemas.list.side_effect = lambda *a, **k: iter([catalog.SchemaInfo(name="gold")])
    scope = PermissionDenied("Provided OAuth token does not have required scopes: unity-catalog")
    u.workspace_bindings.get_bindings.side_effect = scope
    u.secrets_uc.list_secrets.side_effect = scope
    u.registered_models.list.side_effect = scope
    u.connections.list.side_effect = lambda **_: iter([])
    for name in ("list_model_provider_services", "list_model_services", "list_mcp_services"):
        getattr(u.ai_gateway, name).side_effect = scope

    def run_sql(statement, **_):
        if "catalog_privileges" in statement:
            return answer(["grantee", "catalog_name", "privilege_type"], [["analysts", "prod", "SELECT"]])
        return answer(["x"], [])

    u.statement_execution.execute_statement.side_effect = run_sql
    monkeypatch.setattr(uc, "get_client", MagicMock)
    monkeypatch.setattr(uc, "user_client", lambda token: u)
    c = ctx("uc")
    c.run.user_token = "user-token"
    out = uc.read_uc(c, "a@agency-a.example")
    assert out["sql"] is True
    assert out["catalogs"][0]["grants"] == [{"principal": "analysts", "privileges": ["SELECT"]}]
    u.grants.get.assert_not_called()
    assert out["metastore"]["external_locations"] == [] and out["metastore"]["shares"] == []
    assert "unity-catalog" in out["notes"]["models"] and "grants" not in out["notes"]


def test_a_scope_block_stops_after_the_first_call(ctx):
    from bricksight.readers import uc

    calls = []

    def blocked(item):
        calls.append(item)
        return "No permission for this read: does not have required scopes: unity-catalog"

    out = uc.map_or_stop(ctx("uc"), blocked, ["a", "b", "c"])
    assert calls == ["a"] and len(out) == 3


def test_the_default_schema_is_not_shown(warehouse):
    from bricksight import uc_detail

    u = MagicMock()
    u.schemas.list.return_value = iter([catalog.SchemaInfo(name="default"), catalog.SchemaInfo(name="gold")])
    u.tables.list_summaries.return_value = iter(
        [
            catalog.TableSummary(full_name="prod.default.t1", table_type=catalog.TableType.MANAGED),
            catalog.TableSummary(full_name="prod.gold.t2", table_type=catalog.TableType.MANAGED),
        ]
    )
    u.statement_execution.execute_statement.return_value = answer(["x"], [])
    out = uc_detail.catalog_assets(u, "prod")
    assert [s["name"] for s in out["schemas"]] == ["gold"]
    assert [a["name"] for a in out["assets"]] == ["t2"]
    statements = " ".join(c.kwargs["statement"] for c in u.statement_execution.execute_statement.call_args_list)
    assert statements.count("NOT IN ('information_schema', 'default')") == 2
