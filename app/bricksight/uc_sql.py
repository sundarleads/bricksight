"""Unity Catalog metadata from system.information_schema on UC_SQL_WAREHOUSE_ID, as the user (spec 5.2).

Apps cannot get the "unity-catalog" or "sharing" API scope. SELECT only, named columns, values as parameters.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, QueryTag, StatementParameterListItem, StatementState

from .config import get_settings
from .safe import SqlReadError

# Query tags for cost attribution in system.query.history. Keys must not contain , : - / = or .
QUERY_TAGS = [QueryTag(key="app", value="bricksight"), QueryTag(key="section", value="unity_catalog")]


def _tags(section: str) -> list[QueryTag]:
    return [QueryTag(key="app", value="bricksight"), QueryTag(key="section", value=section)]


# Gives a stopped serverless warehouse time to start. After this, the read stops.
WAIT_SECONDS = 120
_DONE = {StatementState.SUCCEEDED, StatementState.FAILED, StatementState.CANCELED, StatementState.CLOSED}


def warehouse_id() -> str:
    return get_settings().uc_sql_warehouse_id


def enabled() -> bool:
    return bool(warehouse_id())


def query(u: WorkspaceClient, statement: str, section: str = "unity_catalog", **params: str) -> list[dict[str, str | None]]:
    """Run one SELECT as the user. Return the rows as dicts. Raise SqlReadError with the reason.

    `section` is the query tag value, so system.query.history shows which part of the app ran the query.
    """
    resp = u.statement_execution.execute_statement(
        statement=statement,
        warehouse_id=warehouse_id(),
        wait_timeout="30s",
        disposition=Disposition.INLINE,
        format=Format.JSON_ARRAY,
        query_tags=QUERY_TAGS if section == "unity_catalog" else _tags(section),
        parameters=[StatementParameterListItem(name=k, value=v) for k, v in params.items()] or None,
    )
    start = time.monotonic()
    while resp.status and resp.status.state not in _DONE:
        if time.monotonic() - start > WAIT_SECONDS:
            u.statement_execution.cancel_execution(resp.statement_id)
            raise SqlReadError("The SQL warehouse did not answer in time. Try Refresh again in a minute")
        time.sleep(1)
        resp = u.statement_execution.get_statement(resp.statement_id)
    if not resp.status or resp.status.state != StatementState.SUCCEEDED:
        error = (resp.status.error.message if resp.status and resp.status.error else None) or "the statement did not finish"
        raise SqlReadError(f"SQL read failed: {(error.splitlines() or [error])[0][:200]}")
    columns = resp.manifest.schema.columns if resp.manifest and resp.manifest.schema else None
    names = [(c.name or "").lower() for c in columns or []]
    data = list(resp.result.data_array or []) if resp.result else []
    chunks = resp.manifest.total_chunk_count if resp.manifest and resp.manifest.total_chunk_count else 1
    for n in range(1, chunks):
        part = u.statement_execution.get_statement_result_chunk_n(resp.statement_id, n)
        data += part.data_array or []
    return [dict(zip(names, row, strict=False)) for row in data]


def flag(value: str | None) -> bool:
    return str(value).strip().lower() in {"true", "yes"}


def ms(value: str | None) -> int | None:
    """TIMESTAMP text to epoch milliseconds, like the API values. None when it is not a time."""
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def privilege(value: str | None) -> str:
    """ "USE CATALOG" or "USE_CATALOG" to USE_CATALOG, the API form."""
    return (value or "").strip().upper().replace(" ", "_")


# Refresh reads


def catalog_grants(u: WorkspaceClient) -> dict[str, list[dict[str, Any]]]:
    """Catalog name to its grants, in the form of the grants API."""
    rows = query(u, "SELECT grantee, catalog_name, privilege_type FROM system.information_schema.catalog_privileges")
    found: dict[str, dict[str, set[str]]] = {}
    for r in rows:
        if r["catalog_name"] and r["grantee"]:
            found.setdefault(r["catalog_name"], {}).setdefault(r["grantee"], set()).add(privilege(r["privilege_type"]))
    return {
        cat: [{"principal": p, "privileges": sorted(privs)} for p, privs in sorted(people.items())]
        for cat, people in found.items()
    }


def external_locations(u: WorkspaceClient) -> list[dict[str, Any]]:
    rows = query(
        u,
        "SELECT external_location_name, url, storage_credential_name, read_only, external_location_owner, comment "
        "FROM system.information_schema.external_locations",
    )
    return [
        {
            "name": r["external_location_name"],
            "url": r["url"],
            "credential": r["storage_credential_name"],
            "isolation": None,  # Not in the view.
            "read_only": flag(r["read_only"]),
            "owner": r["external_location_owner"],
            "comment": r["comment"],
        }
        for r in rows
    ]


def credentials(u: WorkspaceClient, purpose: str) -> list[dict[str, Any]]:
    """Storage or service credentials. "credential" is the cloud identity (for example a role ARN), not a secret."""
    rows = query(
        u,
        "SELECT credential_name, credential, credential_owner, comment "
        "FROM system.information_schema.credentials WHERE credential_purpose = :purpose",
        purpose=purpose,
    )
    out = []
    for r in rows:
        row = {
            "name": r["credential_name"],
            "identity": (r["credential"] or "")[:200] or None,
            "isolation": None,  # Not in the view.
            "owner": r["credential_owner"],
            "comment": r["comment"],
        }
        if purpose == "STORAGE":
            row["read_only"] = None  # Not in the view.
        out.append(row)
    return out


def shares(u: WorkspaceClient) -> list[dict[str, Any]]:
    rows = query(u, "SELECT share_name, share_owner, comment FROM system.information_schema.shares")
    return [{"name": r["share_name"], "objects": None, "owner": r["share_owner"], "comment": r["comment"]} for r in rows]


def recipients(u: WorkspaceClient) -> list[dict[str, Any]]:
    # No token, no activation link: the view has none, and recipient_tokens is never read.
    rows = query(
        u,
        "SELECT recipient_name, authentication_type, recipient_owner, comment FROM system.information_schema.recipients",
    )
    return [
        {
            "name": r["recipient_name"],
            "type": (r["authentication_type"] or "").upper() or None,
            "ip_access_list": None,  # Not in the view.
            "owner": r["recipient_owner"],
            "comment": r["comment"],
        }
        for r in rows
    ]


# Reads on select


def catalog_parts(u: WorkspaceClient, catalog: str) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Volumes and functions of one catalog, as assets. information_schema is not shown."""
    from .safe import try_part

    notes: dict[str, str] = {}
    vols, reason = try_part(
        lambda: query(
            u,
            "SELECT volume_schema, volume_name, volume_type FROM system.information_schema.volumes "
            "WHERE volume_catalog = :catalog AND volume_schema NOT IN ('information_schema', 'default')",
            catalog=catalog,
        ),
        [],
    )
    if reason:
        notes["volumes"] = reason
    funcs, reason = try_part(
        lambda: query(
            u,
            "SELECT routine_schema, routine_name, routine_body, external_language FROM system.information_schema.routines "
            "WHERE routine_catalog = :catalog AND routine_schema NOT IN ('information_schema', 'default')",
            catalog=catalog,
        ),
        [],
    )
    if reason:
        notes["functions"] = reason
    assets = [
        {"schema": v["volume_schema"], "name": v["volume_name"], "kind": "volume", "sub": (v["volume_type"] or "").lower()}
        for v in vols
    ]
    assets += [{"schema": f["routine_schema"], "name": f["routine_name"], "kind": "function", "sub": language(f)} for f in funcs]
    return assets, notes


def language(row: dict[str, str | None]) -> str:
    if (row.get("routine_body") or "").upper() == "SQL":
        return "SQL"
    return (row.get("external_language") or "External").capitalize()


def _parts(full_name: str) -> tuple[str, str, str]:
    cat, sch, name = full_name.split(".", 2)
    return cat, sch, name


def volume_detail(u: WorkspaceClient, full_name: str) -> dict[str, Any]:
    cat, sch, name = _parts(full_name)
    rows = query(
        u,
        "SELECT volume_type, storage_location, volume_owner, comment, created, created_by, last_altered "
        "FROM system.information_schema.volumes WHERE volume_catalog = :c AND volume_schema = :s AND volume_name = :n",
        c=cat,
        s=sch,
        n=name,
    )
    if not rows:
        raise SqlReadError("Not found, or you cannot access it")
    r = rows[0]
    return {
        "kind": "volume",
        "sub": (r["volume_type"] or "").lower(),
        "full_name": full_name,
        "storage": r["storage_location"],
        "owner": r["volume_owner"],
        "comment": r["comment"],
        "created_by": r["created_by"],
        "created_time": ms(r["created"]),
        "updated_time": ms(r["last_altered"]),
    }


def function_detail(u: WorkspaceClient, full_name: str) -> dict[str, Any]:
    cat, sch, name = _parts(full_name)
    keys = {"c": cat, "s": sch, "n": name}
    # Named columns only: routine_definition (the function body) is never read.
    rows = query(
        u,
        "SELECT routine_body, external_language, data_type, full_data_type, is_deterministic, security_type, "
        "sql_data_access, comment, created, created_by, last_altered "
        "FROM system.information_schema.routines WHERE routine_catalog = :c AND routine_schema = :s AND routine_name = :n",
        **keys,
    )
    if not rows:
        raise SqlReadError("Not found, or you cannot access it")
    r = rows[0]
    params = query(
        u,
        "SELECT parameter_name, full_data_type, ordinal_position FROM system.information_schema.parameters "
        "WHERE specific_catalog = :c AND specific_schema = :s AND specific_name = :n "
        "AND (is_result IS NULL OR is_result <> 'YES') ORDER BY ordinal_position",
        **keys,
    )
    return {
        "kind": "function",
        "sub": language(r),
        "full_name": full_name,
        "parameters": [{"name": p["parameter_name"], "type": p["full_data_type"]} for p in params],
        "returns": r["full_data_type"] or r["data_type"],
        "deterministic": flag(r["is_deterministic"]) if r["is_deterministic"] is not None else None,
        "security": r["security_type"],
        "data_access": r["sql_data_access"],
        "owner": None,  # The routines view has no owner column.
        "comment": r["comment"],
        "created_by": r["created_by"],
        "created_time": ms(r["created"]),
        "updated_time": ms(r["last_altered"]),
    }
