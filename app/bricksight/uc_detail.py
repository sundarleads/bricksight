"""Unity Catalog reads when the admin selects an item, as the logged-in user (spec FR-19, API-05 to API-07).

Never reads a column list, function body, view text, data or secret value. "notes" holds the reason of each failed part.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from databricks.sdk import WorkspaceClient

from . import uc_sql
from .readers.uc import SKIP_SCHEMAS, ms
from .safe import as_text, try_part

WORKERS = 8
MAX_MODELS = 25

TABLE_KIND = {
    "MANAGED": ("table", "managed"),
    "EXTERNAL": ("table", "external"),
    "MANAGED_SHALLOW_CLONE": ("table", "managed"),
    "EXTERNAL_SHALLOW_CLONE": ("table", "external"),
    "FOREIGN": ("table", "foreign"),
    "STREAMING_TABLE": ("table", "streaming"),
    "VIEW": ("view", "standard"),
    "MATERIALIZED_VIEW": ("view", "materialized"),
    "METRIC_VIEW": ("view", "metric"),
}


def _map(fn: Callable[[Any], Any], items: list[Any]) -> list[Any]:
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=min(WORKERS, len(items))) as pool:
        return list(pool.map(fn, items))


def function_language(f: Any) -> str:
    if as_text(f.routine_body) == "SQL":
        return "SQL"
    return (f.external_language or "External").capitalize()


def catalog_assets(u: WorkspaceClient, catalog: str) -> dict[str, Any]:
    """Schemas and assets (name and kind) of one catalog. information_schema is not shown."""
    notes: dict[str, str] = {}
    schemas = [s for s in u.schemas.list(catalog, include_browse=True) if s.name not in SKIP_SCHEMAS]
    out_schemas = [{"name": s.name, "owner": s.owner, "comment": s.comment} for s in schemas]
    assets: list[dict[str, Any]] = []

    tables, reason = try_part(lambda: list(u.tables.list_summaries(catalog)), [])
    if reason:
        notes["tables"] = reason
    for t in tables:
        _, sch, name = (t.full_name or "..").split(".", 2)
        if sch in SKIP_SCHEMAS:
            continue
        kind, sub = TABLE_KIND.get(as_text(t.table_type) or "", ("table", "other"))
        assets.append({"schema": sch, "name": name, "kind": kind, "sub": sub})

    if uc_sql.enabled():
        # Apps cannot list volumes and functions through the API as the user, so use SQL.
        rows, sql_notes = uc_sql.catalog_parts(u, catalog)
        assets += [a for a in rows if a["schema"] not in SKIP_SCHEMAS]
        notes |= sql_notes
        assets.sort(key=lambda a: (a["schema"], a["kind"], a["name"]))
        return {"catalog": catalog, "schemas": out_schemas, "assets": assets, "notes": notes}

    def _schema_parts(s: Any) -> tuple[list[dict[str, Any]], list[str]]:
        rows, why = [], []
        vols, reason = try_part(lambda: list(u.volumes.list(catalog, s.name, include_browse=True)), [])
        if reason:
            why.append(f"volumes: {reason}")
        rows += [
            {"schema": s.name, "name": v.name, "kind": "volume", "sub": (as_text(v.volume_type) or "").lower()} for v in vols
        ]
        funcs, reason = try_part(lambda: list(u.functions.list(catalog, s.name, include_browse=True)), [])
        if reason:
            why.append(f"functions: {reason}")
        rows += [{"schema": s.name, "name": f.name, "kind": "function", "sub": function_language(f)} for f in funcs]
        return rows, why

    for rows, why in _map(_schema_parts, schemas):
        assets += rows
        for text in why:
            kind, reason = text.split(": ", 1)
            notes.setdefault(kind, reason)
    assets.sort(key=lambda a: (a["schema"], a["kind"], a["name"]))
    return {"catalog": catalog, "schemas": out_schemas, "assets": assets, "notes": notes}


def table_detail(u: WorkspaceClient, full_name: str) -> dict[str, Any]:
    t = u.tables.get(full_name, include_browse=True)
    cols = t.columns or []
    kind, sub = TABLE_KIND.get(as_text(t.table_type) or "", ("table", "other"))
    return {
        "kind": kind,
        "sub": sub,
        "full_name": t.full_name,
        "format": as_text(t.data_source_format),
        "owner": t.owner,
        # Counts only. The page does not list columns.
        "columns": len(cols),
        "masked_columns": sum(1 for c in cols if c.mask),
        "row_filter": t.row_filter.function_name if t.row_filter else None,
        "pipeline_id": t.pipeline_id,
        "storage": "managed"
        if as_text(t.table_type) in ("MANAGED", "STREAMING_TABLE", "MATERIALIZED_VIEW")
        else t.storage_location,
        "comment": t.comment,
        "created_by": t.created_by,
        "created_time": t.created_at,
        "updated_by": t.updated_by,
        "updated_time": t.updated_at,
    }


def function_detail(u: WorkspaceClient, full_name: str) -> dict[str, Any]:
    f = u.functions.get(full_name, include_browse=True)
    params = f.input_params.parameters if f.input_params and f.input_params.parameters else []
    return {
        "kind": "function",
        "sub": function_language(f),
        "full_name": f.full_name,
        # Names and types only. The function body is not returned.
        "parameters": [{"name": p.name, "type": p.type_text} for p in params],
        "returns": f.full_data_type or as_text(f.data_type),
        "deterministic": f.is_deterministic,
        "security": as_text(f.security_type),
        "data_access": as_text(f.sql_data_access),
        "owner": f.owner,
        "comment": f.comment,
        "created_by": f.created_by,
        "created_time": f.created_at,
        "updated_time": f.updated_at,
    }


def volume_detail(u: WorkspaceClient, full_name: str) -> dict[str, Any]:
    v = u.volumes.read(full_name, include_browse=True)
    return {
        "kind": "volume",
        "sub": (as_text(v.volume_type) or "").lower(),
        "full_name": v.full_name,
        "storage": v.storage_location,
        "owner": v.owner,
        "comment": v.comment,
        "created_by": v.created_by,
        "created_time": v.created_at,
        "updated_time": v.updated_at,
    }


DETAIL = {"table": table_detail, "view": table_detail, "function": function_detail, "volume": volume_detail}


SQL_DETAIL = {"function": uc_sql.function_detail, "volume": uc_sql.volume_detail}


def asset_detail(u: WorkspaceClient, kind: str, full_name: str) -> dict[str, Any]:
    if uc_sql.enabled() and kind in SQL_DETAIL:
        return SQL_DETAIL[kind](u, full_name)
    return DETAIL[kind](u, full_name)


def model_versions(u: WorkspaceClient, names: list[str]) -> dict[str, Any]:
    """Versions of each model. At most MAX_MODELS models in one call."""

    def _one(name: str) -> tuple[str, list[dict[str, Any]] | None, str | None]:
        rows, reason = try_part(lambda: list(u.model_versions.list(name)), None)
        if rows is None:
            return name, None, reason
        out = [
            {
                "version": v.version,
                "status": as_text(v.status),
                "created_by": v.created_by,
                "created_time": v.created_at,
                "run_id": v.run_id,
                "comment": v.comment,
            }
            for v in rows
        ]
        return name, sorted(out, key=lambda r: -(r["version"] or 0)), None

    result: dict[str, Any] = {"versions": {}, "notes": {}}
    for name, rows, reason in _map(_one, names[:MAX_MODELS]):
        if rows is None:
            result["notes"][name] = reason
        else:
            result["versions"][name] = rows
    return result


def version_text(numbers: list[int]) -> str:
    """[1..7] to "v1 to v7". With gaps: "v2, v4, v5"."""
    nums = sorted(set(numbers))
    if not nums:
        return "None"
    if len(nums) > 2 and nums == list(range(nums[0], nums[-1] + 1)):
        return f"v{nums[0]} to v{nums[-1]}"
    return ", ".join(f"v{n}" for n in nums)


__all__ = ["asset_detail", "catalog_assets", "model_versions", "ms", "version_text"]
