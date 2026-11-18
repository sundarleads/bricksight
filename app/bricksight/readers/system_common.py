"""Shared parts of the readers that read system tables as the logged-in user (Zero Trust and Cost)."""

from __future__ import annotations

import re
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound, PermissionDenied

from .. import uc_sql
from ..client import get_client, user_client
from ..progress import ReadContext
from ..safe import NO_CONSENT, SqlReadError, scope_hint

# Error text of a SQL read that the user has no grant for.
_NO_ACCESS = re.compile(
    r"INSUFFICIENT_PERMISSIONS|PERMISSION_DENIED|TABLE_OR_VIEW_NOT_FOUND|SCHEMA_NOT_FOUND|does not have", re.I
)


def reader_client(ctx: ReadContext, email: str | None) -> WorkspaceClient:
    """The client of the logged-in user. On a laptop with no user token: the CLI profile."""
    token = ctx.run.user_token
    if token:
        return user_client(token)
    if not email:
        return get_client()
    raise PermissionError(NO_CONSENT)


NO_WAREHOUSE = (
    "Not read: the SQL warehouse of Bricksight is not set (UC_SQL_WAREHOUSE_ID). "
    "Ask a workspace admin to run the deploy script again with a SQL warehouse ID"
)


def need_warehouse() -> None:
    if not uc_sql.enabled():
        raise PermissionError(NO_WAREHOUSE)


def workspace_id(ctx: ReadContext) -> str:
    return str(ctx.call(get_client().get_workspace_id))


def read_table(
    ctx: ReadContext, u: WorkspaceClient, statement: str, tables: str, schemas: str, section: str, **params: str
) -> list[dict[str, Any]]:
    """Run one system table query. A missing grant gives a plain reason that names the grant to ask for."""
    try:
        return ctx.call(uc_sql.query, u, statement, section=section, **params)
    except SqlReadError as err:
        if _NO_ACCESS.search(str(err)):
            raise PermissionError(no_grant(tables, schemas)) from err
        raise
    except PermissionDenied as err:
        # The statement API refused the request: a missing scope, or no CAN USE on the warehouse.
        raise PermissionError(scope_hint(str(err)) or NO_WAREHOUSE_ACCESS) from err
    except NotFound as err:
        raise PermissionError(
            "The SQL warehouse of Bricksight is not found. Ask a workspace admin to run the deploy script with a warehouse ID"
        ) from err


NO_WAREHOUSE_ACCESS = "No access to the SQL warehouse of Bricksight. Ask a workspace admin for CAN USE on the warehouse"


def no_grant(tables: str, schemas: str) -> str:
    return f"No access to {tables}. Ask a metastore admin for USE CATALOG on system, and USE SCHEMA and SELECT on {schemas}"


def number(value: Any) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None
