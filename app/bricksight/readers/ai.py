"""AI and apps section: endpoints, apps, Genie spaces, Vector Search, agents, Lakebase (spec FR-20).

Reads as the app service principal, except AI Search indexes (as the user). Never reads a key, token, prompt or answer.
"""

from __future__ import annotations

from typing import Any

from ..client import get_client, user_client
from ..progress import ReadContext
from ..safe import as_text, try_part
from .common import acl_rows


def ms(value: Any) -> int | None:
    """Epoch ms, a protobuf time or RFC 3339 text to epoch milliseconds."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    to_dt = getattr(value, "ToDatetime", None)
    if to_dt:
        return int(to_dt().timestamp() * 1000)
    try:
        from datetime import datetime

        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def key_place(provider_config: Any) -> str | None:
    """Where an external model keeps its key: "plain", "secret" or None. Checks field names only, never values."""
    if provider_config is None:
        return None
    fields = getattr(provider_config, "__dataclass_fields__", {})
    if any(name.endswith("_plaintext") and getattr(provider_config, name) for name in fields):
        return "plain"
    secret_fields = [n for n in fields if n.endswith(("_api_key", "_secret", "_key"))]
    if any(getattr(provider_config, name) for name in secret_fields):
        return "secret"
    return None


def endpoint_row(e: Any, agent_endpoints: set[str]) -> dict[str, Any]:
    entities = (e.config.served_entities or []) if e.config else []
    first = entities[0] if entities else None
    external = first.external_model if first else None
    if external:
        kind, provider = "external", as_text(external.provider)
        serves = external.name
        config = next(
            (getattr(external, f) for f in external.__dataclass_fields__ if f.endswith("_config") and getattr(external, f)),
            None,
        )
        key = key_place(config)
    else:
        provider, key = None, None
        entity = (first.entity_name or "") if first else ""
        if e.name in agent_endpoints or "agent" in (e.task or ""):
            kind = "agent"
        elif (first and first.foundation_model) or entity.startswith("system.ai.") or (e.name or "").startswith("databricks-"):
            kind = "foundation"
        else:
            kind = "custom"
        serves = f"{entity} v{first.entity_version}" if first and first.entity_version else entity or None
    gw = e.ai_gateway
    state = e.state
    return {
        "name": e.name,
        "id": e.id,
        "kind": kind,
        "provider": provider,
        "serves": serves,
        "task": e.task,
        "ready": as_text(state.ready) if state else None,
        "update": as_text(state.config_update) if state else None,
        "key": key,
        "gateway": {
            "usage": bool(gw and gw.usage_tracking_config and gw.usage_tracking_config.enabled),
            "inference": bool(gw and gw.inference_table_config and gw.inference_table_config.enabled),
            "guardrails": bool(gw and gw.guardrails and (gw.guardrails.input or gw.guardrails.output)),
            "rate_limits": len(gw.rate_limits or []) if gw else 0,
        },
        "creator": e.creator,
        "created_time": e.creation_timestamp,
        "permissions": None,
    }


def resource_row(r: Any) -> dict[str, Any]:
    """An app resource: kind, name (no secret value) and permission."""
    kinds = ("sql_warehouse", "serving_endpoint", "secret", "uc_securable", "genie_space", "job", "database", "postgres")
    for kind in (*kinds, "experiment", "app"):
        part = getattr(r, kind, None)
        if part is None:
            continue
        if kind == "secret":
            target = f"{part.scope} / {part.key}"  # Scope and key names only: the app never reads the value.
        else:
            target = getattr(part, "securable_full_name", None) or getattr(part, "name", None) or getattr(part, "id", None)
        return {"kind": kind, "name": r.name, "target": target, "permission": as_text(getattr(part, "permission", None))}
    return {"kind": "other", "name": r.name, "target": None, "permission": None}


def read_ai(ctx: ReadContext, _email: str | None) -> dict[str, Any]:
    w = get_client()
    notes: dict[str, str] = {}
    ctx.plan(9)

    def part(key: str, fn: Any) -> Any:
        rows, reason = try_part(fn, None)
        if reason:
            notes[key] = reason
        return rows

    # Agents first: their endpoint names mark agent endpoints in the endpoint list.
    knowledge = part(
        "knowledge_assistants",
        lambda: [
            {
                "name": a.display_name or a.name,
                "state": as_text(a.state),
                "endpoint": a.endpoint_name,
                "creator": a.creator,
                "created_time": ms(a.create_time),
            }
            for a in ctx.call(w.knowledge_assistants.list_knowledge_assistants)
        ],
    )
    supervisors = part(
        "supervisor_agents",
        lambda: [
            {
                "name": a.display_name or a.name,
                "endpoint": a.endpoint_name,
                "creator": a.creator,
                "created_time": ms(a.create_time),
            }
            for a in ctx.call(w.supervisor_agents.list_supervisor_agents)
        ],
    )
    agent_endpoints = {a["endpoint"] for a in (knowledge or []) + (supervisors or []) if a["endpoint"]}

    # Serving endpoints and who can query each one.
    endpoints = part("endpoints", lambda: [endpoint_row(e, agent_endpoints) for e in ctx.call(w.serving_endpoints.list)])
    if endpoints:
        ctx.plan(len(endpoints))

        def _perms(row: dict[str, Any]) -> None:
            acl, _ = try_part(lambda: ctx.call(w.serving_endpoints.get_permissions, row["id"]).access_control_list, None)
            row["permissions"] = acl_rows(acl) if acl is not None else None

        ctx.map(_perms, endpoints)
        endpoints.sort(key=lambda r: r["name"] or "")

    # The apps list leaves out some fields (user scopes), so read each app.
    names = part("apps", lambda: [a.name for a in ctx.call(w.apps.list)])
    apps: list[dict[str, Any]] | None = None
    if names is not None:
        ctx.plan(2 * len(names))

        def _app(name: str) -> dict[str, Any]:
            a = ctx.call(w.apps.get, name)
            acl, _ = try_part(lambda: ctx.call(w.apps.get_permissions, name).access_control_list, None)
            return {
                "name": a.name,
                "app_state": as_text(a.app_status.state) if a.app_status else None,
                "compute_state": as_text(a.compute_status.state) if a.compute_status else None,
                "size": as_text(a.compute_size),
                "creator": a.creator,
                "service_principal": a.service_principal_name,
                "user_scopes": list(a.effective_user_api_scopes or a.user_api_scopes or []),
                "resources": [resource_row(r) for r in a.resources or []],
                "created_time": ms(a.create_time),
                "updated_time": ms(a.update_time),
                "updater": a.updater,
                "permissions": acl_rows(acl) if acl is not None else None,
            }

        results = ctx.map(lambda n: try_part(lambda: _app(n), None), names)
        apps = sorted((r for r, _ in results if r), key=lambda r: r["name"])
        failed = [why for r, why in results if why]
        if failed:
            notes["apps"] = f"{len(failed)} of {len(names)} apps: {failed[0]}"

    # Genie spaces: title and warehouse only. Never the space content.
    def _genie() -> list[dict[str, Any]]:
        rows, token = [], None
        while True:
            page = ctx.call(w.genie.list_spaces, page_token=token)
            rows += [
                {"id": s.space_id, "title": s.title, "warehouse_id": s.warehouse_id, "updated_time": ms(s.update_time)}
                for s in page.spaces or []
            ]
            token = page.next_page_token
            if not token:
                return sorted(rows, key=lambda r: r["title"] or "")

    genie = part("genie", _genie)

    vs_endpoints = part(
        "vector_endpoints",
        lambda: [
            {
                "name": e.name,
                "type": as_text(e.endpoint_type),
                "state": as_text(e.endpoint_status.state) if e.endpoint_status else None,
                "indexes": e.num_indexes,
                "creator": e.creator,
                "created_time": e.creation_timestamp,
            }
            for e in ctx.call(w.vector_search_endpoints.list_endpoints)
        ],
    )
    # The list shows only indexes the caller can SELECT, and the service principal has no UC rights.
    vs_indexes: list[dict[str, Any]] | None = None
    indexes_as = "user" if ctx.run.user_token else "app"
    reader = user_client(ctx.run.user_token) if ctx.run.user_token else w
    if vs_endpoints is not None:
        ctx.plan(len(vs_endpoints))
        found = ctx.map(
            lambda e: try_part(lambda: list(ctx.call(reader.vector_search_indexes.list_indexes, e["name"])), None),
            vs_endpoints,
        )
        vs_indexes = [
            {
                "name": i.name,
                "endpoint": i.endpoint_name,
                "type": as_text(i.index_type),
                "primary_key": i.primary_key,
                "creator": i.creator,
            }
            for rows, _ in found
            for i in rows or []
        ]
        failed = [why for _, why in found if why]
        if failed:
            notes["vector_indexes"] = failed[0]

    # Lakebase: database instances (provisioned) and Postgres projects (autoscaling).
    instances = part(
        "lakebase_instances",
        lambda: [
            {
                "name": i.name,
                "state": as_text(i.state),
                "capacity": i.effective_capacity or i.capacity,
                "stopped": bool(i.effective_stopped if i.effective_stopped is not None else i.stopped),
                "pg_version": i.pg_version,
                "creator": i.creator,
                "created_time": ms(i.creation_time),
            }
            for i in ctx.call(w.database.list_database_instances)
        ],
    )
    projects = part(
        "lakebase_projects",
        lambda: [
            {
                "name": (p.status.display_name if p.status else None) or p.name,
                "id": p.name,
                "pg_version": p.status.pg_version if p.status else None,
                "owner": p.status.owner if p.status else None,
                "last_active_time": ms(p.status.compute_last_active_time) if p.status else None,
                "created_time": ms(p.create_time),
            }
            for p in ctx.call(w.postgres.list_projects)
        ],
    )

    return {
        "endpoints": endpoints,
        "apps": apps,
        "genie": genie,
        "vector": {"endpoints": vs_endpoints, "indexes": vs_indexes, "indexes_as": indexes_as},
        "agents": {"knowledge": knowledge, "supervisors": supervisors},
        "lakebase": {"instances": instances, "projects": projects},
        "notes": notes,
    }
